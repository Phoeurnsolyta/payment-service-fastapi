from datetime import datetime
from decimal import Decimal
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.models.payment import PaymentMethod, PaymentStatus
from app.schemas.stripe import StripeUIMode


class CreatePaymentRequest(BaseModel):
    order_id: str = Field(..., min_length=1, max_length=100)
    method: PaymentMethod
    stripe_ui_mode: StripeUIMode = "elements"
    khqr_currency: Literal["USD", "KHR"] | None = None


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    order_id: str
    customer_id: str
    amount: Decimal
    currency: str
    method: PaymentMethod
    stripe_ui_mode: str | None = None
    status: PaymentStatus
    transaction_ref: str | None = None
    failure_reason: str | None = None

    # Bakong KHQR
    khqr_md5: str | None = None
    qr_image_url: str | None = None
    expires_at: datetime | None = None

    # Stripe Checkout
    stripe_session_id: str | None = None
    stripe_client_secret: str | None = None
    stripe_checkout_url: str | None = None

    created_at: datetime
    updated_at: datetime


class BatchReconcileResponse(BaseModel):
    checked_count: int
    paid_count: int


class WebhookAckResponse(BaseModel):
    received: bool
    event_type: str | None = None
    ignored: bool = False