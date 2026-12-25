from dataclasses import dataclass
from functools import lru_cache

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from jwt import PyJWKClient

from app.core.config import Settings, get_settings

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedUser:
    user_id: str
    email: str | None
    roles: list[str]
    raw_token: str


@lru_cache
def _get_jwk_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url, cache_keys=True)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    try:
        decode_kwargs: dict = {"algorithms": settings.iam_jwt_algorithms}
        if settings.iam_jwt_audience:
            decode_kwargs["audience"] = settings.iam_jwt_audience
        else:
            decode_kwargs["options"] = {"verify_aud": False}

        if settings.iam_jwks_url:
            signing_key = _get_jwk_client(settings.iam_jwks_url).get_signing_key_from_jwt(token)
            payload = jwt.decode(token, signing_key.key, **decode_kwargs)
        elif settings.iam_jwt_secret:
            payload = jwt.decode(token, settings.iam_jwt_secret, **decode_kwargs)
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="JWT verification is not configured",
            )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user_id = str(payload.get("sub") or payload.get("userId") or "")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing subject")

    return AuthenticatedUser(
        user_id=user_id,
        email=payload.get("email"),
        roles=payload.get("roles", []),
        raw_token=token,
    )