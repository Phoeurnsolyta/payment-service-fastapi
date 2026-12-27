from decimal import Decimal

import stripe
from stripe import StripeClient

from app.core.config import Settings
from app.schemas.stripe import StripeSessionResult, StripeUIMode

ZERO_DECIMAL_CURRENCIES = {"JPY", "KRW", "VND"}


class StripeClientError(RuntimeError):
    """Raised when a Stripe API call fails."""


def to_stripe_unit_amount(amount: Decimal, currency: str) -> int:
    """Convert major currency amount (e.g. $12.50) to Stripe smallest unit (1250 cents)."""
    if currency.upper() in ZERO_DECIMAL_CURRENCIES:
        return int(amount.quantize(Decimal("1")))
    return int((amount * Decimal("100")).quantize(Decimal("1")))


class StripePaymentClient:
    def __init__(self, settings: Settings) -> None:
        self._api_version = settings.stripe_api_version
        self._publishable_key = settings.stripe_publishable_key
        self._webhook_secret = settings.stripe_webhook_secret
        self._frontend_base_url = settings.frontend_base_url.rstrip("/")

        self._client = StripeClient(
            api_key=settings.stripe_secret_key,
            stripe_version=self._api_version,  # "2026-03-25.dahlia"
        )

    @property
    def publishable_key(self) -> str:
        """Safe to send to the website (pk_test_... only, NEVER sk_test_...)."""
        return self._publishable_key

    @property
    def api_version(self) -> str:
        return self._api_version

    def create_checkout_session(
        self,
        *,
        payment_id: str,
        order_id: str,
        amount: Decimal,
        currency: str,
        ui_mode: StripeUIMode,
        customer_email: str | None = None,
        description: str | None = None,
    ) -> StripeSessionResult:
        params: dict = {
            "ui_mode": ui_mode,
            "mode": "payment",
            "line_items": [
                {
                    "price_data": {
                        "currency": currency.lower(),
                        "unit_amount": to_stripe_unit_amount(amount, currency),
                        "product_data": {
                            "name": description or f"Order #{order_id}",
                        },
                    },
                    "quantity": 1,
                }
            ],
            "metadata": {
                "payment_id": payment_id,
                "order_id": order_id,
            },
            "payment_intent_data": {
                "metadata": {
                    "payment_id": payment_id,
                    "order_id": order_id,
                }
            },
        }

        if customer_email:
            params["customer_email"] = customer_email

        result_url = (
            f"{self._frontend_base_url}/orders/{order_id}/result"
            f"?payment_id={payment_id}&session_id={{CHECKOUT_SESSION_ID}}"
        )

        if ui_mode == "hosted_page":
            params["success_url"] = result_url
            params["cancel_url"] = (
                f"{self._frontend_base_url}/checkout/{order_id}?cancelled=true"
            )
        else:
            # embedded_page, form, and elements all use return_url
            params["return_url"] = result_url

        try:
            session = self._client.v1.checkout.sessions.create(params=params)
        except stripe.StripeError as exc:
            raise StripeClientError(f"Stripe Checkout Session error: {exc.user_message or str(exc)}") from exc

        return StripeSessionResult(
            session_id=session.id,
            ui_mode=ui_mode,
            client_secret=getattr(session, "client_secret", None),
            checkout_url=getattr(session, "url", None),
            expires_at=getattr(session, "expires_at", None),
        )

    def retrieve_checkout_session(self, session_id: str) -> dict:
        try:
            session = self._client.v1.checkout.sessions.retrieve(session_id)
            return {
                "id": session.id,
                "status": getattr(session, "status", None),
                "payment_status": getattr(session, "payment_status", None),
                "payment_intent": getattr(session, "payment_intent", None),
                "amount_total": getattr(session, "amount_total", None),
                "currency": getattr(session, "currency", None),
            }
        except stripe.StripeError as exc:
            raise StripeClientError(f"Failed to retrieve Stripe session: {exc}") from exc

    def construct_webhook_event(self, payload: bytes, sig_header: str) -> stripe.Event:
        """Cryptographically verify Stripe-Signature and return the parsed Stripe Event."""
        return stripe.Webhook.construct_event(
            payload=payload,
            sig_header=sig_header,
            secret=self._webhook_secret,
        )