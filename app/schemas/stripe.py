from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, Field

StripeUIMode = Literal["hosted_page", "embedded_page", "form", "elements"]

class StripePublishableConfigResponse(BaseModel):
    publishable_key: str
    api_version: str


class StripeSessionResult(BaseModel):
    session_id: str
    ui_mode: StripeUIMode
    client_secret: str | None = None
    checkout_url: str | None = None
    expires_at: int | None = None


class CreateStripeDemoSessionRequest(BaseModel):
    order_id: str = Field(default="DEMO-ORDER-001", min_length=1, max_length=100)
    amount: Decimal = Field(..., gt=0)
    currency: Literal["USD", "KHR"] = "USD"
    ui_mode: StripeUIMode = "elements"
    customer_email: str | None = None
    description: str | None = None