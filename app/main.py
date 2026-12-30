from contextlib import asynccontextmanager
import logging

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.clients.bakong_client import BakongClient
from app.clients.order_client import OrderClient
from app.clients.stripe_client import StripePaymentClient
from app.core.config import get_settings
from app.core.consul import deregister_from_consul, register_in_consul
from app.core.security import AuthenticatedUser, get_current_user
from app.core.websocket_manager import PaymentWSManager
from app.db.session import Base, engine
from app.models import payment as _payment_models
from app.routers import bakong as bakong_router
from app.routers import payments as payments_router
from app.routers import stripe_demo as stripe_demo_router
from app.services.payment_service import PaymentService

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setting = get_settings()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    bakong_client = BakongClient(setting)
    stripe_client = StripePaymentClient(setting)
    order_client = OrderClient(setting)
    ws_manager = PaymentWSManager()

    app.state.bakong_client = bakong_client
    app.state.stripe_client = stripe_client
    app.state.order_client = order_client
    app.state.ws_manager = ws_manager
    app.state.payment_service = PaymentService(
        settings=setting,
        bakong=bakong_client,
        stripe_client=stripe_client,
        order_client=order_client,
        ws_manager=ws_manager,
    )

    service_id = None
    if setting.consul_enabled:
        service_id = await register_in_consul(
            consul_url=setting.consul_url,
            service_name=setting.service_name,
            service_host=setting.service_host,
            service_port=setting.service_port,
        )

    yield

    await bakong_client.aclose()
    await order_client.aclose()
    if setting.consul_enabled and service_id:
        await deregister_from_consul(consul_url=setting.consul_url, service_id=service_id)
    await engine.dispose()


setting = get_settings()
app = FastAPI(
    title="Payment Service",
    version="1.0.0",
    openapi_url="/v3/api-docs",
    servers=[
        {"url": "/", "description": "Direct (localhost:8000)"},
        {"url": "/payment-service", "description": "Via API Gateway (localhost:9999)"},
    ],
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=setting.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(payments_router.router)
app.include_router(bakong_router.router)
app.include_router(stripe_demo_router.router)


@app.get("/actuator/health", tags=["Health"])
async def health():
    return {"status": "UP"}


@app.get("/api/me", tags=["Auth Check"])
async def auth_check(user: AuthenticatedUser = Depends(get_current_user)):
    return {"user_id": user.user_id, "email": user.email, "roles": user.roles}