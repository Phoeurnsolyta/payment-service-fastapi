from datetime import datetime, timedelta, timezone
from decimal import Decimal
import logging
import uuid
from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
import stripe
from app.clients.bakong_client import BakongClient, BakongClientError, BakongRateLimitError
from app.clients.order_client import OrderClient, OrderClientError
from app.clients.stripe_client import StripeClientError, StripePaymentClient
from app.core.config import Settings
from app.core.security import AuthenticatedUser
from app.core.websocket_manager import PaymentWSManager
from app.khqr.generate import generate_dynamic_khqr, render_qr_png_bytes
from app.models.payment import Payment, PaymentMethod, PaymentStatus
from app.schemas.bakong import BakongTransactionData
from app.schemas.payment import (
    BatchReconcileResponse,
    CreatePaymentRequest,
    PaymentResponse,
    WebhookAckResponse,
)

logger = logging.getLogger(__name__)


def _to_plain_dict(value) -> dict:
    if isinstance(value, dict):
        return value
    if hasattr(value, "to_dict_recursive"):
        return value.to_dict_recursive()
    if hasattr(value, "to_dict"):
        return value.to_dict()
    return dict(value)


class PaymentService:
    def __init__(
        self,
        settings: Settings,
        bakong: BakongClient,
        stripe_client: StripePaymentClient,
        order_client: OrderClient,
        ws_manager: PaymentWSManager | None = None,
    ) -> None:
        self._settings = settings
        self._bakong = bakong
        self._stripe = stripe_client
        self._orders = order_client
        self._ws = ws_manager

    def to_response(self, payment: Payment) -> PaymentResponse:
        resp = PaymentResponse.model_validate(payment)
        if payment.method == PaymentMethod.BAKONG:
            resp.qr_image_url = f"/api/payments/{payment.id}/qr"
        return resp

    async def _notify_ws(self, payment: Payment) -> None:
        if not self._ws:
            return
        await self._ws.broadcast(
            str(payment.id),
            {
                "payment_id": str(payment.id),
                "order_id": payment.order_id,
                "status": payment.status.value,
                "method": payment.method.value,
                "amount": str(payment.amount),
                "currency": payment.currency,
                "transaction_ref": payment.transaction_ref,
                "failure_reason": payment.failure_reason,
            },
        )

    async def create_payment(
        self,
        db: AsyncSession,
        user: AuthenticatedUser,
        req: CreatePaymentRequest,
    ) -> PaymentResponse:
        try:
            order = await self._orders.get_order(req.order_id, user.raw_token)
        except OrderClientError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc

        if (
            self._settings.enforce_order_owner_match
            and order.customer_id
            and order.customer_id != user.user_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot pay for another customer's order",
            )

        if order.status == "PAID":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Order is already paid",
            )

        existing_paid = await db.scalar(
            select(Payment).where(
                Payment.order_id == order.id,
                Payment.status == PaymentStatus.PAID,
            )
        )
        if existing_paid:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Order has already been paid",
            )

        await db.execute(
            update(Payment)
            .where(Payment.order_id == order.id, Payment.status == PaymentStatus.PENDING)
            .values(status=PaymentStatus.EXPIRED, updated_at=datetime.now(timezone.utc))
        )

        payment_id = uuid.uuid4()
        amount = order.total_amount
        currency = order.currency

        if req.method == PaymentMethod.BAKONG:
            if req.khqr_currency == "KHR" and currency == "USD":
                currency = "KHR"
                amount = (amount * Decimal("4100")).quantize(Decimal("1"))

            try:
                khqr = generate_dynamic_khqr(
                    account_id=self._settings.bakong_account_id,
                    amount=amount,
                    currency=currency,
                    bill_number=order.order_number,
                    merchant_name=self._settings.bakong_merchant_name,
                    merchant_city=self._settings.bakong_merchant_city,
                    expire_seconds=self._settings.bakong_qr_expire_seconds,
                )
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
                ) from exc

            payment = Payment(
                id=payment_id,
                order_id=order.id,
                customer_id=user.user_id,
                amount=amount,
                currency=currency,
                method=PaymentMethod.BAKONG,
                status=PaymentStatus.PENDING,
                khqr_string=khqr.qr_string,
                khqr_md5=khqr.md5,
                expires_at=datetime.fromtimestamp(khqr.expires_at_ms / 1000, tz=timezone.utc),
            )
        else:
            try:
                session = self._stripe.create_checkout_session(
                    payment_id=str(payment_id),
                    order_id=order.id,
                    amount=amount,
                    currency=currency,
                    ui_mode=req.stripe_ui_mode,
                    customer_email=user.email,
                    description=f"Order {order.order_number}",
                )
            except StripeClientError as exc:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
                ) from exc

            expires_at = (
                datetime.fromtimestamp(session.expires_at, tz=timezone.utc)
                if session.expires_at
                else datetime.now(timezone.utc) + timedelta(minutes=30)
            )
            payment = Payment(
                id=payment_id,
                order_id=order.id,
                customer_id=user.user_id,
                amount=amount,
                currency=currency,
                method=PaymentMethod.STRIPE,
                stripe_ui_mode=req.stripe_ui_mode,
                status=PaymentStatus.PENDING,
                stripe_session_id=session.session_id,
                stripe_client_secret=session.client_secret,
                stripe_checkout_url=session.checkout_url,
                expires_at=expires_at,
            )

        db.add(payment)
        await db.commit()
        await db.refresh(payment)
        return self.to_response(payment)

    async def get_payment_status(
        self,
        db: AsyncSession,
        user: AuthenticatedUser,
        payment_id: uuid.UUID,
    ) -> PaymentResponse:
        payment = await db.get(Payment, payment_id)
        if not payment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
        if payment.customer_id != user.user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")

        now = datetime.now(timezone.utc)

        if payment.status == PaymentStatus.PENDING and payment.expires_at and now >= payment.expires_at:
            payment.status = PaymentStatus.EXPIRED
            await db.commit()
            await db.refresh(payment)
            await self._notify_ws(payment)
            return self.to_response(payment)

        if (
            payment.status == PaymentStatus.PENDING
            and payment.method == PaymentMethod.BAKONG
            and payment.khqr_md5
        ):
            cooldown = timedelta(seconds=self._settings.bakong_check_cooldown_seconds)
            can_check = payment.last_checked_at is None or (now - payment.last_checked_at) >= cooldown

            if can_check:
                payment.last_checked_at = now
                try:
                    result = await self._bakong.check_transaction_by_md5(payment.khqr_md5)
                except (BakongRateLimitError, BakongClientError) as exc:
                    logger.warning("Bakong check skipped for %s: %s", payment.id, exc)
                    await db.commit()
                    return self.to_response(payment)

                if result.responseCode == 0 and isinstance(result.data, dict):
                    tx = BakongTransactionData.model_validate(result.data)
                    if self._verify_bakong_transaction(payment, tx):
                        await self._mark_paid(db, payment, transaction_ref=tx.hash or payment.khqr_md5)
                    else:
                        payment.status = PaymentStatus.FAILED
                        payment.failure_reason = "Bakong receiver account, currency, or amount mismatch"
                        await db.commit()
                        await db.refresh(payment)
                        await self._notify_ws(payment)
                elif result.errorCode == 3:
                    payment.status = PaymentStatus.FAILED
                    payment.failure_reason = result.responseMessage or "Bakong transaction failed"
                    await db.commit()
                    await db.refresh(payment)
                    await self._notify_ws(payment)
                else:
                    await db.commit()

                await db.refresh(payment)

        return self.to_response(payment)

    async def get_qr_png(
        self, db: AsyncSession, user: AuthenticatedUser, payment_id: uuid.UUID
    ) -> bytes:
        payment = await db.get(Payment, payment_id)
        if not payment:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
        if payment.customer_id != user.user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
        if payment.method != PaymentMethod.BAKONG or not payment.khqr_string:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="QR code is only available for Bakong payments",
            )
        return render_qr_png_bytes(payment.khqr_string)

    async def reconcile_pending_bakong_batch(self, db: AsyncSession) -> BatchReconcileResponse:
        now = datetime.now(timezone.utc)

        await db.execute(
            update(Payment)
            .where(
                Payment.method == PaymentMethod.BAKONG,
                Payment.status == PaymentStatus.PENDING,
                Payment.expires_at <= now,
            )
            .values(status=PaymentStatus.EXPIRED, updated_at=now)
        )

        rows = (
            await db.scalars(
                select(Payment)
                .where(
                    Payment.method == PaymentMethod.BAKONG,
                    Payment.status == PaymentStatus.PENDING,
                    Payment.khqr_md5.is_not(None),
                    Payment.expires_at > now,
                )
                .limit(50)
            )
        ).all()
        if not rows:
            await db.commit()
            return BatchReconcileResponse(checked_count=0, paid_count=0)

        by_md5 = {p.khqr_md5: p for p in rows if p.khqr_md5}
        try:
            result = await self._bakong.check_transaction_by_md5_list(list(by_md5.keys()))
        except BakongRateLimitError as exc:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
        except BakongClientError as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

        paid_count = 0
        if result.responseCode == 0 and isinstance(result.data, list):
            for item in result.data:
                md5 = item.get("md5")
                payment = by_md5.get(md5)
                if not payment:
                    continue
                payment.last_checked_at = now
                if item.get("status") == "SUCCESS" and isinstance(item.get("data"), dict):
                    tx = BakongTransactionData.model_validate(item["data"])
                    if self._verify_bakong_transaction(payment, tx):
                        await self._mark_paid(db, payment, transaction_ref=tx.hash or md5)
                        paid_count += 1
        await db.commit()
        return BatchReconcileResponse(checked_count=len(by_md5), paid_count=paid_count)

    async def handle_stripe_webhook(
        self, db: AsyncSession, payload: bytes, sig_header: str | None
    ) -> WebhookAckResponse:
        if not sig_header:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Missing Stripe-Signature header"
            )
        try:
            event = self._stripe.construct_webhook_event(payload, sig_header)
        except (ValueError, stripe.SignatureVerificationError) as exc:
            logger.warning("Stripe webhook verification failed: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid Stripe webhook: {exc}"
            ) from exc

        event_dict = _to_plain_dict(event)
        event_type = event_dict["type"]
        obj = _to_plain_dict(event_dict["data"]["object"])
        obj_id = obj.get("id")
        metadata = _to_plain_dict(obj["metadata"]) if obj.get("metadata") else {}
        payment_id_str = metadata.get("payment_id")

        logger.info(
            "Stripe webhook received: type=%s obj_id=%s payment_id=%s payment_status=%s",
            event_type,
            obj_id,
            payment_id_str,
            obj.get("payment_status") or obj.get("status"),
        )

        payment: Payment | None = None
        if payment_id_str:
            try:
                payment = await db.get(Payment, uuid.UUID(payment_id_str))
            except ValueError:
                payment = None
        if payment is None and obj_id:
            payment = await db.scalar(select(Payment).where(Payment.stripe_session_id == obj_id))

        if not payment:
            logger.warning(
                "Stripe webhook ignored: no payment found for payment_id=%s obj_id=%s",
                payment_id_str,
                obj_id,
            )
            return WebhookAckResponse(received=True, event_type=event_type, ignored=True)

        if event_type in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
            if obj.get("payment_status") in ("paid", "no_payment_required"):
                tx_ref = str(obj.get("payment_intent") or obj_id)
                await self._mark_paid(db, payment, transaction_ref=tx_ref)
        elif event_type == "payment_intent.succeeded":
            await self._mark_paid(db, payment, transaction_ref=str(obj_id))
        elif event_type == "checkout.session.async_payment_failed":
            if payment.status == PaymentStatus.PENDING:
                payment.status = PaymentStatus.FAILED
                payment.failure_reason = "Stripe async payment failed"
                await db.commit()
                await db.refresh(payment)
                await self._notify_ws(payment)
        elif event_type == "checkout.session.expired":
            if payment.status == PaymentStatus.PENDING:
                payment.status = PaymentStatus.EXPIRED
                await db.commit()
                await db.refresh(payment)
                await self._notify_ws(payment)
        elif event_type == "payment_intent.payment_failed":
            last_err_obj = _to_plain_dict(obj["last_payment_error"]) if obj.get("last_payment_error") else {}
            last_err = last_err_obj.get("message") or "Card declined"
            if payment.status == PaymentStatus.PENDING:
                payment.failure_reason = str(last_err)[:255]
                await db.commit()
                await db.refresh(payment)
                await self._notify_ws(payment)

        return WebhookAckResponse(received=True, event_type=event_type)

    def _verify_bakong_transaction(self, payment: Payment, tx: BakongTransactionData) -> bool:
        if not tx.toAccountId or not tx.currency or tx.amount is None:
            return False
        same_account = (
            tx.toAccountId.strip().lower() == self._settings.bakong_account_id.strip().lower()
        )
        same_currency = tx.currency.strip().upper() == payment.currency.upper()
        same_amount = Decimal(str(tx.amount)) == Decimal(str(payment.amount))
        return same_account and same_currency and same_amount

    async def _mark_paid(self, db: AsyncSession, payment: Payment, transaction_ref: str) -> None:
        if payment.status == PaymentStatus.PAID:
            return

        payment.status = PaymentStatus.PAID
        payment.transaction_ref = transaction_ref
        try:
            await db.commit()
            await db.refresh(payment)
        except IntegrityError:
            await db.rollback()
            logger.warning("Prevented duplicate PAID record for order %s", payment.order_id)
            return

        logger.info(
            "Payment %s marked PAID (order=%s, method=%s, tx=%s)",
            payment.id,
            payment.order_id,
            payment.method.value,
            transaction_ref,
        )

        try:
            await self._orders.mark_order_paid(
                order_id=payment.order_id,
                payment_id=str(payment.id),
                payment_method=payment.method.value,
                transaction_ref=transaction_ref,
            )
        except OrderClientError as exc:
            logger.error("Payment %s marked PAID, but Order Service sync failed: %s", payment.id, exc)
        await self._notify_ws(payment)