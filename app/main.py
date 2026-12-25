from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import get_settings
from app.core.consul import deregister_from_consul, register_in_consul
from app.core.security import AuthenticatedUser, get_current_user
from app.db.session import Base, engine
from app.models import payment as _payment_models  # noqa: F401 — ensures table registers on Base


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    # Auto-create tables in PostgreSQL
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    service_id = None
    if settings.consul_enabled:
        service_id = await register_in_consul(
            consul_url=settings.consul_url,
            service_name=settings.service_name,
            service_host=settings.service_host,
            service_port=settings.service_port,
        )

    yield

    if settings.consul_enabled and service_id:
        await deregister_from_consul(consul_url=settings.consul_url, service_id=service_id)
    await engine.dispose()


settings = get_settings()
app = FastAPI(
    title="Payment Service",
    version="1.0.0",
    openapi_url="/v3/api-docs",
    servers=[{"url": "/payment-service", "description": "Via API Gateway"}],
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/actuator/health", tags=["Health"])
async def health():
    return {"status": "UP"}


@app.get("/api/me", tags=["Auth Check"])
async def auth_check(user: AuthenticatedUser = Depends(get_current_user)):
    return {"user_id": user.user_id, "email": user.email, "roles": user.roles}