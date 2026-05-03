from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

import httpx

from .config import RouteConfig

PRESERVED_HEADERS = {"x-github-event", "x-github-delivery", "content-type"}


@dataclass(frozen=True)
class ForwardResult:
    ok: bool
    status_code: int | None = None
    error: str | None = None


def build_forward_headers(headers: Mapping[str, str], route_name: str) -> dict[str, str]:
    out = {key: value for key, value in headers.items() if key.lower() in PRESERVED_HEADERS}
    out["X-Hermes-Webhook-Router"] = "1"
    out["X-Hermes-Webhook-Route"] = route_name
    out["X-Hermes-Webhook-Decision"] = "accepted"
    if "content-type" not in {k.lower() for k in out}:
        out["Content-Type"] = "application/json"
    return out


async def forward_payload(
    route: RouteConfig,
    payload: dict[str, Any],
    headers: Mapping[str, str],
    client: httpx.AsyncClient | None = None,
) -> ForwardResult:
    owns_client = client is None
    async_client = client or httpx.AsyncClient(timeout=route.forward.timeout_seconds)
    request_headers = build_forward_headers(headers, route.name)
    attempts = max(1, route.forward.retries + 1)
    last_status: int | None = None
    last_error: str | None = None
    try:
        for _ in range(attempts):
            try:
                response = await async_client.request(
                    route.method,
                    route.forward_url,
                    json=payload,
                    headers=request_headers,
                    timeout=route.forward.timeout_seconds,
                )
                last_status = response.status_code
                if 200 <= response.status_code < 300:
                    return ForwardResult(ok=True, status_code=response.status_code)
                last_error = f"forward returned HTTP {response.status_code}"
                if response.status_code < 500:
                    break
            except Exception as exc:  # pragma: no cover - specific subclasses not relevant
                last_error = str(exc)
        return ForwardResult(ok=False, status_code=last_status, error=last_error or "forward failed")
    finally:
        if owns_client:
            await async_client.aclose()
