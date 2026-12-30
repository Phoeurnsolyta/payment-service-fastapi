from collections import defaultdict
import logging
from fastapi import WebSocket

logger = logging.getLogger(__name__)


class PaymentWSManager:
    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)

    async def connect(self, payment_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections[payment_id].add(websocket)

    def disconnect(self, payment_id: str, websocket: WebSocket) -> None:
        self._connections[payment_id].discard(websocket)
        if not self._connections[payment_id]:
            self._connections.pop(payment_id, None)

    async def broadcast(self, payment_id: str, payload: dict) -> None:
        sockets = list(self._connections.get(payment_id, ()))
        for ws in sockets:
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(payment_id, ws)