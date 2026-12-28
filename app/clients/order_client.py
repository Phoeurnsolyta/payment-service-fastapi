from decimal import Decimal
import httpx
from pydantic import BaseModel

from app.core.config import Settings


class OrderClientError(RuntimeError):
    pass


class OrderSummary(BaseModel):
    id: str
    order_number: str
    customer_id: str
    total_amount: Decimal
    currency: str = "USD"
    status: str


class OrderClient:
    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.order_service_url.rstrip("/")
        self._internal_key = settings.internal_service_api_key
        self._http = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=httpx.Timeout(10.0, connect=5.0),
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def get_order(self, order_id: str, user_bearer_token: str) -> OrderSummary:
        try:
            resp = await self._http.get(
                f"/api/orders/{order_id}",
                headers={"Authorization": f"Bearer {user_bearer_token}"},
            )
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise OrderClientError(
                f"Order Service returned HTTP {exc.response.status_code} for order {order_id}"
            ) from exc
        except httpx.HTTPError as exc:
            raise OrderClientError(f"Failed to reach Order Service: {exc}") from exc

        raw = resp.json()
        data = raw.get("data", raw)
        return OrderSummary(
            id=str(data.get("id", order_id)),
            order_number=str(data.get("orderNumber") or data.get("order_number") or f"ORD-{order_id}"),
            customer_id=str(data.get("customerId") or data.get("customer_id") or ""),
            total_amount=Decimal(str(data.get("totalAmount") or data.get("total_amount"))),
            currency=str(data.get("currency") or "USD").upper(),
            status=str(data.get("status") or "PENDING").upper(),
        )

    async def mark_order_paid(
        self,
        *,
        order_id: str,
        payment_id: str,
        payment_method: str,
        transaction_ref: str,
    ) -> None:
        try:
            resp = await self._http.patch(
                f"/api/orders/{order_id}/payment-status",
                json={
                    "status": "PAID",
                    "paymentId": payment_id,
                    "paymentMethod": payment_method,
                    "transactionRef": transaction_ref,
                },
                headers={"X-Internal-Api-Key": self._internal_key},
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise OrderClientError(
                f"Failed to mark order {order_id} as PAID in Order Service: {exc}"
            ) from exc