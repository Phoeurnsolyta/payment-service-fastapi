import logging
import httpx

logger = logging.getLogger(__name__)

async def register_in_consul(
    *,
    consul_url: str,
    service_name: str,
    service_host: str,
    service_port: int,
) -> str:
    service_id = f"{service_name}-{service_port}"
    payload = {
        "ID": service_id,
        "Name": service_name,
        "Address": service_host,
        "Port": service_port,
        "Check": {
            "HTTP": f"http://{service_host}:{service_port}/actuator/health",
            "Interval": "10s",
            "Timeout": "3s",
        },
    }
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.put(
                f"{consul_url.rstrip('/')}/v1/agent/service/register",
                json=payload,
            )
            resp.raise_for_status()
            logger.info("Registered %s in Consul", service_id)
    except Exception as exc:
        logger.warning("Consul registration skipped: %s", exc)
    return service_id


async def deregister_from_consul(*, consul_url: str, service_id: str) -> None:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.put(
                f"{consul_url.rstrip('/')}/v1/agent/service/deregister/{service_id}"
            )
    except Exception as exc:
        logger.warning("Consul deregistration failed: %s", exc)