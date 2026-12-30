from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173", "http://localhost:9999"]
    frontend_base_url: str = "http://localhost:9999"

    database_url: str

    # Bakong
    bakong_base_url: str = "https://api-bakong.nbc.gov.kh"
    bakong_api_token: str = ""
    bakong_registered_email: str = ""
    bakong_account_id: str = ""
    bakong_merchant_name: str = "ISTAD Shop"
    bakong_merchant_city: str = "Phnom Penh"
    bakong_qr_expire_seconds: int = 300
    bakong_check_cooldown_seconds: int = 8
    bakong_daily_request_limit: int = 95

    # Stripe
    stripe_secret_key: str = ""
    stripe_publishable_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_api_version: str = "2026-03-25.dahlia"

    # IAM & Order Service
    iam_jwks_url: str | None = "http://localhost:9000/oauth2/jwks"
    iam_jwt_secret: str | None = None
    iam_jwt_algorithms: list[str] = ["RS256"]
    iam_jwt_audience: str | None = None
    order_service_url: str = "http://localhost:6767"
    internal_service_api_key: str = ""

    # Consul
    consul_enabled: bool = True
    consul_url: str = "http://localhost:8500"
    service_name: str = "payment-service"
    service_host: str = "host.docker.internal"
    enforce_order_owner_match: bool = False
    service_port: int = 8000


@lru_cache
def get_settings() -> Settings:
    return Settings()