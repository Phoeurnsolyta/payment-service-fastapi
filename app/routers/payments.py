import uuid
from fastapi import APIRouter, Depends, Header, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthenticatedUser, get_current_user
from app.db.session import get_db
from app.schemas.payment import (
    BatchReconcileResponse,
    CreatePaymentRequest,
    PaymentResponse,
    WebhookAckResponse,
)
from app.services.payment_service import PaymentService

router = APIRouter(prefix="/api/payments", tags=["Payments"])


def get_payment_service(request: Request) -> PaymentService:
    return request.app.state.payment_service


@router.post("", response_model=PaymentResponse, status_code=status.HTTP_201_CREATED)
async def create_payment(
    body: CreatePaymentRequest,
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedUser = Depends(get_current_user),
    service: PaymentService = Depends(get_payment_service),
):
    return await service.create_payment(db, user, body)


@router.get("/{payment_id}", response_model=PaymentResponse)
async def get_payment(
    payment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedUser = Depends(get_current_user),
    service: PaymentService = Depends(get_payment_service),
):
    return await service.get_payment_status(db, user, payment_id)


@router.get("/{payment_id}/qr")
async def get_payment_qr(
    payment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: AuthenticatedUser = Depends(get_current_user),
    service: PaymentService = Depends(get_payment_service),
):
    png_bytes = await service.get_qr_png(db, user, payment_id)
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


# NO JWT here — authenticated strictly by Stripe-Signature verification!
@router.post("/webhooks/stripe", response_model=WebhookAckResponse, status_code=status.HTTP_200_OK)
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    db: AsyncSession = Depends(get_db),
    service: PaymentService = Depends(get_payment_service),
):
    raw_body = await request.body()
    return await service.handle_stripe_webhook(db, raw_body, stripe_signature)


@router.post("/bakong/reconcile", response_model=BatchReconcileResponse)
async def reconcile_pending_bakong(
    db: AsyncSession = Depends(get_db),
    _: AuthenticatedUser = Depends(get_current_user),
    service: PaymentService = Depends(get_payment_service),
):
    """Batch-check up to 50 pending Bakong payments in 1 API call via check_transaction_by_md5_list."""
    return await service.reconcile_pending_bakong_batch(db)