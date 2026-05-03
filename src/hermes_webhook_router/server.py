from __future__ import annotations

import json
import os
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .audit import AuditLogger
from .config import RouteConfig, RouterConfig, load_config
from .filters import evaluate_filters, filter_failure_reason
from .forwarder import forward_payload
from .scripts import run_script_filter_async
from .signatures import verify_signature
from .transforms import apply_transform


def _headers(request: Request) -> dict[str, str]:
    return {key: value for key, value in request.headers.items()}


def _event_headers_allowed(route: RouteConfig, headers: dict[str, str]) -> tuple[bool, str | None]:
    allow = (route.event_headers or {}).get("allow") or {}
    for expected_name, allowed_values in allow.items():
        actual = next((value for key, value in headers.items() if key.lower() == expected_name.lower()), None)
        if actual not in {str(v) for v in allowed_values}:
            return False, f"event header {expected_name} not allowed"
    return True, None


def route_by_path(config: RouterConfig, path: str) -> RouteConfig | None:
    return next((route for route in config.routes.values() if route.listen_path == path), None)


def public_response(decision: dict[str, Any]) -> dict[str, Any]:
    allowed = {"status", "route", "reason", "forward_status", "forward_error"}
    return {key: value for key, value in decision.items() if key in allowed and value is not None}


def audit_event(decision: dict[str, Any]) -> dict[str, Any]:
    return {
        key: decision.get(key)
        for key in ("status", "route", "reason", "forward_status", "forward_error")
        if decision.get(key) is not None
    }


async def decide_route(
    route: RouteConfig,
    *,
    body: bytes,
    headers: dict[str, str],
    client: httpx.AsyncClient | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    verified, verify_error = verify_signature(route.verify, headers, body)
    if not verified:
        return {"status": "rejected", "route": route.name, "reason": verify_error or "signature verification failed", "http_status": 401}
    try:
        payload = json.loads(body.decode() or "{}")
    except json.JSONDecodeError as exc:
        return {"status": "rejected", "route": route.name, "reason": f"invalid json: {exc}", "http_status": 400}
    if not isinstance(payload, dict):
        return {"status": "rejected", "route": route.name, "reason": "payload must be a JSON object", "http_status": 400}
    allowed, reason = _event_headers_allowed(route, headers)
    if not allowed:
        return {"status": "ignored", "route": route.name, "reason": reason, "http_status": 200}
    passed, filter_results = evaluate_filters(route.filters, payload)
    if not passed:
        return {
            "status": "ignored",
            "route": route.name,
            "reason": filter_failure_reason(filter_results),
            "filters": [result.__dict__ for result in filter_results],
            "http_status": 200,
        }
    if route.script:
        script_result = await run_script_filter_async(route.script, headers=headers, payload=payload, route=route.name)
        if not script_result.allowed:
            return {"status": "ignored", "route": route.name, "reason": script_result.reason or "script skipped", "http_status": 200}
        if script_result.action == "rewrite" and script_result.payload is not None:
            payload = script_result.payload
    try:
        transformed = apply_transform(route.transform, payload, headers)
    except Exception as exc:
        if route.transform.get("fail_open"):
            transformed = payload
        else:
            return {"status": "ignored", "route": route.name, "reason": f"transform failed: {exc}", "http_status": 200}
    decision = {
        "status": "accepted",
        "route": route.name,
        "forward_url": route.forward_url,
        "payload": transformed,
        "filters": [result.__dict__ for result in filter_results],
        "http_status": 202,
    }
    if dry_run:
        decision["dry_run"] = True
        return decision
    result = await forward_payload(route, transformed, headers, client=client)
    decision["forward_status"] = result.status_code
    if not result.ok:
        decision["status"] = "forward_failed"
        decision["reason"] = result.error or "forward failed"
        decision["forward_error"] = result.error
        decision["http_status"] = 502
    return decision


def create_app(config: RouterConfig, client: httpx.AsyncClient | None = None) -> FastAPI:
    app = FastAPI(title="Hermes Webhook Router")
    audit = AuditLogger(config.server.audit_log, config.server.redact_fields)

    @app.get("/healthz")
    async def healthz() -> dict[str, Any]:
        return {"ok": True, "routes": len(config.routes)}

    @app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH"])
    async def handle(path: str, request: Request) -> JSONResponse:
        route = route_by_path(config, "/" + path)
        if not route:
            return JSONResponse({"status": "not_found", "reason": "unknown route"}, status_code=404)
        if request.method.upper() != route.method:
            return JSONResponse({"status": "rejected", "route": route.name, "reason": "method not allowed"}, status_code=405)
        decision = await decide_route(route, body=await request.body(), headers=_headers(request), client=client)
        audit.log({"route": route.name, "decision": audit_event(decision)})
        status_code = int(decision.pop("http_status", 202 if decision.get("status") == "accepted" else 200))
        return JSONResponse(public_response(decision), status_code=status_code)

    return app


def app_from_config_path(path: str | None = None) -> FastAPI:
    config_path = path or os.environ.get("HERMES_WEBHOOK_ROUTER_CONFIG")
    return create_app(load_config(config_path))
