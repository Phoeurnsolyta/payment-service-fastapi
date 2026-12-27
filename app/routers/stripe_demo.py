import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.clients.stripe_client import StripeClientError, StripePaymentClient
from app.schemas.stripe import (
    CreateStripeDemoSessionRequest,
    StripePublishableConfigResponse,
    StripeSessionResult,
)

router = APIRouter(prefix="/api/stripe", tags=["Stripe"])


def get_stripe_client(request: Request) -> StripePaymentClient:
    return request.app.state.stripe_client


@router.get("/config", response_model=StripePublishableConfigResponse)
async def get_stripe_config(stripe_client: StripePaymentClient = Depends(get_stripe_client)):
    """Returns ONLY the publishable key (pk_test_...) — never the secret key."""
    return StripePublishableConfigResponse(
        publishable_key=stripe_client.publishable_key,
        api_version=stripe_client.api_version,
    )

@router.post("/demo-session", response_model=StripeSessionResult, status_code=status.HTTP_201_CREATED)
async def create_demo_session(
    body: CreateStripeDemoSessionRequest,
    stripe_client: StripePaymentClient = Depends(get_stripe_client),
):
    """Quick test endpoint to verify all 4 Stripe UI modes (hosted_page, embedded_page, form, elements)."""
    try:
        return stripe_client.create_checkout_session(
            payment_id=str(uuid.uuid4()),
            order_id=body.order_id,
            amount=body.amount,
            currency=body.currency,
            ui_mode=body.ui_mode,
            customer_email=body.customer_email,
            description=body.description,
        )
    except StripeClientError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc