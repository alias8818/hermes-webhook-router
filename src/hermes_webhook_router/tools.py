from __future__ import annotations

import asyncio
import concurrent.futures
import json
from typing import Any

import httpx

from .config import load_config
from .server import decide_route


def _json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True)


def webhook_router_status(args: dict, **kwargs: Any) -> str:
    try:
        cfg = load_config(args.get("config_path") if isinstance(args, dict) else None)
        return _json({"ok": True, "config_path": str(cfg.path) if cfg.path else None, "routes": [{"name": r.name, "listen_path": r.listen_path, "forward_url": r.forward_url, "verify": r.verify.type, "filters": len(r.filters)} for r in cfg.routes.values()]})
    except Exception as exc:
        return _json({"ok": False, "error": str(exc)})


async def _test_async(args: dict[str, Any]) -> dict[str, Any]:
    cfg = load_config(args.get("config_path"))
    route = cfg.routes[str(args["route"])]
    body = json.dumps(args.get("payload") or {}).encode()
    headers = {str(k): str(v) for k, v in (args.get("headers") or {}).items()}
    client = None
    if not args.get("forward", False):
        client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"dry_run": True})))
    try:
        return await decide_route(route, body=body, headers=headers, client=client, dry_run=not args.get("forward", False))
    finally:
        if client:
            await client.aclose()


def _run_async_safely(args: dict[str, Any]) -> dict[str, Any]:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(_test_async(args))
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(lambda: asyncio.run(_test_async(args))).result()


def webhook_router_test(args: dict, **kwargs: Any) -> str:
    try:
        if not isinstance(args, dict):
            raise ValueError("args must be a dict")
        return _json({"ok": True, "decision": _run_async_safely(args)})
    except Exception as exc:
        return _json({"ok": False, "error": str(exc)})
