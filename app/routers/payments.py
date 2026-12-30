import uuid
from fastapi import (
    APIRouter,
    Depends,
    Header,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthenticatedUser, get_current_user
from app.db.session import AsyncSessionLocal, get_db
from app.models.payment import Payment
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
    return await service.reconcile_pending_bakong_batch(db)


@router.websocket("/ws/{payment_id}")
async def payment_status_ws(
    websocket: WebSocket,
    payment_id: uuid.UUID,
):
    ws_manager = websocket.app.state.ws_manager
    pid = str(payment_id)
    await ws_manager.connect(pid, websocket)
    try:
        async with AsyncSessionLocal() as db:
            payment = await db.get(Payment, payment_id)
            if payment:
                await websocket.send_json(
                    {
                        "payment_id": pid,
                        "order_id": payment.order_id,
                        "status": payment.status.value,
                        "method": payment.method.value,
                        "amount": str(payment.amount),
                        "currency": payment.currency,
                        "transaction_ref": payment.transaction_ref,
                        "failure_reason": payment.failure_reason,
                    }
                )
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(pid, websocket)