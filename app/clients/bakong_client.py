import asyncio
from datetime import date
from typing import Any

import httpx

from app.core.config import Settings
from app.schemas.bakong import BakongAPIResponse

class BakongRateLimitError(RuntimeError):
    pass


class BakongClientError(RuntimeError):
    pass


class BakongClient:

    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.bakong_base_url.rstrip("/")
        self._token = settings.bakong_api_token
        self._email = settings.bakong_registered_email
        self._daily_limit = settings.bakong_daily_request_limit
        self._token_lock = asyncio.Lock()
        self._quota_date = date.today()
        self._daily_requests = 0
        self._http = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(15.0, connect=5.0),
            headers={"Content-Type": "application/json"},
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    def _consume_daily_quota(self) -> None:
        today = date.today()
        if today != self._quota_date:
            self._quota_date = today
            self._daily_requests = 0
        if self._daily_requests >= self._daily_limit:
            raise BakongRateLimitError(
                f"Daily Bakong request safety limit reached ({self._daily_limit}/day)"
            )
        self._daily_requests += 1

    async def _post(
        self,
        endpoint: str,
        payload: Any,
        *,
        authenticated: bool = True,
        retry_on_401: bool = True,
    ) -> BakongAPIResponse:
        self._consume_daily_quota()
        headers = {"Authorization": f"Bearer {self._token}"} if authenticated else {}

        try:
            response = await self._http.post(endpoint, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise BakongClientError(f"Bakong API timed out on {endpoint}") from exc
        except httpx.HTTPError as exc:
            raise BakongClientError(
                f"Bakong API network error on {endpoint}: {exc}"
            ) from exc

        if response.status_code == 401 and authenticated and retry_on_401:
            await self._refresh_token_locked(failed_token=self._token)
            return await self._post(
                endpoint,
                payload,
                authenticated=True,
                retry_on_401=False
            )

        if response.status_code >= 400:
            raise BakongClientError(
                f"Bakong API {endpoint} failed with HTTP {response.status_code}: {response.text}"
            )

        parsed = BakongAPIResponse.model_validate(response.json())

        if parsed.errorCode == 6 and authenticated and retry_on_401:
            await self._refresh_token_locked(failed_token=self._token)
            return await self._post(
                endpoint,
                payload,
                authenticated=True,
                retry_on_401=False
            )

        return parsed

    async def _refresh_token_locked(self, failed_token: str) -> str:
        async with self._token_lock:
            if self._token != failed_token:
                return self._token
            result = await self.renew_token(self._email)
            new_token = (
                result.data.get("token") if isinstance(result.data, dict) else None
            )
            if result.responseCode != 0 or not new_token:
                raise BakongClientError(
                    f"Failed to renew Bakong token: {result.responseMessage}"
                )
            self._token = new_token
            return self._token

    # 1. POST /v1/renew_token
    async def renew_token(self, email: str | None = None) -> BakongAPIResponse:
        return await self._post(
            "/v1/renew_token",
            {"email": email or self._email},
            authenticated=False,
            retry_on_401=False,
        )

    # 2. POST /v1/generate_deeplink_by_qr
    async def generate_deeplink_by_qr(
        self, qr: str, app_icon_url: str, app_name: str, app_callback_url: str
    ) -> BakongAPIResponse:
        return await self._post(
            "/v1/generate_deeplink_by_qr",
            {
                "qr": qr,
                "sourceInfo": {
                    "appIconUrl": app_icon_url,
                    "appName": app_name,
                    "appDeepLinkCallback": app_callback_url,
                },
            },
        )

    # 3. POST /v1/check_transaction_by_md5
    async def check_transaction_by_md5(self, md5: str) -> BakongAPIResponse:
        return await self._post("/v1/check_transaction_by_md5", {"md5": md5})

    # 4. POST /v1/check_transaction_by_hash
    async def check_transaction_by_hash(self, tx_hash: str) -> BakongAPIResponse:
        return await self._post("/v1/check_transaction_by_hash", {"hash": tx_hash})

    # 5. POST /v1/check_transaction_by_short_hash
    async def check_transaction_by_short_hash(
        self, short_hash: str, amount: float, currency: str
    ) -> BakongAPIResponse:
        return await self._post(
            "/v1/check_transaction_by_short_hash",
            {"hash": short_hash, "amount": amount, "currency": currency.upper()},
        )

    # 6. POST /v1/check_bakong_account
    async def check_bakong_account(self, account_id: str) -> BakongAPIResponse:
        return await self._post("/v1/check_bakong_account", {"accountId": account_id})

    # 7. POST /v1/check_transaction_by_instruction_ref
    async def check_transaction_by_instruction_ref(
        self, instruction_ref: str
    ) -> BakongAPIResponse:
        return await self._post(
            "/v1/check_transaction_by_instruction_ref",
            {"instructionRef": instruction_ref},
        )

    # 8. POST /v1/check_transaction_by_external_ref
    async def check_transaction_by_external_ref(
        self, external_ref: str
    ) -> BakongAPIResponse:
        return await self._post(
            "/v1/check_transaction_by_external_ref",
            {"externalRef": external_ref},
        )

    # 9. POST /v1/check_transaction_by_md5_list (up to 50 MD5s in 1 request)
    async def check_transaction_by_md5_list(
        self, md5_list: list[str]
    ) -> BakongAPIResponse:
        if not 1 <= len(md5_list) <= 50:
            raise ValueError("md5_list must contain between 1 and 50 items")
        return await self._post("/v1/check_transaction_by_md5_list", md5_list)

    # 10. POST /v1/check_transaction_by_hash_list (up to 50 hashes in 1 request)
    async def check_transaction_by_hash_list(
        self, hash_list: list[str]
    ) -> BakongAPIResponse:
        if not 1 <= len(hash_list) <= 50:
            raise ValueError("hash_list must contain between 1 and 50 items")
        return await self._post("/v1/check_transaction_by_hash_list", hash_list)