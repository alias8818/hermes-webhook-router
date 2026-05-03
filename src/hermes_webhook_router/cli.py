from __future__ import annotations

import argparse
import asyncio
import importlib.metadata
import importlib.util
import json
import ipaddress
import os
import sys
from pathlib import Path
from typing import Any

import httpx
import jmespath
import uvicorn

from .config import RouterConfig, default_config_path, load_config, write_example_config
from .server import decide_route


def _json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True))


def setup_argparse(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", dest="global_config", default=None, help="Path to webhook-router.yaml")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--config", default=None, help="Path to webhook-router.yaml")
    init.add_argument("--force", action="store_true")
    serve = sub.add_parser("serve")
    serve.add_argument("--config", default=None, help="Path to webhook-router.yaml")
    serve.add_argument("--host")
    serve.add_argument("--port", type=int)
    serve.add_argument("--reload", action="store_true")
    serve.add_argument("--log-level", default="info")
    routes = sub.add_parser("routes")
    routes.add_argument("--config", default=None, help="Path to webhook-router.yaml")
    test = sub.add_parser("test")
    test.add_argument("route")
    test.add_argument("--config", default=None, help="Path to webhook-router.yaml")
    test.add_argument("--payload", required=True)
    test.add_argument("--headers")
    test.add_argument("--forward", action="store_true")
    explain = sub.add_parser("explain")
    explain.add_argument("route")
    explain.add_argument("--config", default=None, help="Path to webhook-router.yaml")
    explain.add_argument("--payload", required=True)
    explain.add_argument("--headers")
    doctor = sub.add_parser("doctor")
    doctor.add_argument("--config", default=None, help="Path to webhook-router.yaml")


def _load_json_file(path: str | None, default: Any) -> Any:
    if not path:
        return default
    return json.loads(Path(path).expanduser().read_text())


def _route(cfg: RouterConfig, name: str):
    if name not in cfg.routes:
        raise KeyError(f"unknown route {name}")
    return cfg.routes[name]


def _route_rows(cfg: RouterConfig) -> list[dict[str, Any]]:
    return [
        {
            "name": route.name,
            "listen_path": route.listen_path,
            "forward_url": route.forward_url,
            "verify": route.verify.type,
            "filter_count": len(route.filters),
            "script": bool(route.script),
        }
        for route in cfg.routes.values()
    ]


def explain_filters_only(route, payload: dict[str, Any]) -> dict[str, Any]:
    rows = []
    passed_all = True
    for item in route.filters:
        expr = str(item.get("expr", "")) if isinstance(item, dict) else str(item)
        try:
            value = jmespath.search(expr, payload)
            passed = bool(value)
            rows.append({"expr": expr, "passed": passed, "value": value, "error": None})
        except Exception as exc:
            passed = False
            rows.append({"expr": expr, "passed": False, "value": None, "error": str(exc)})
        passed_all = passed_all and passed
    return {"route": route.name, "decision": "accepted" if passed_all else "ignored", "filters": rows}



def security_posture_warnings(cfg: RouterConfig) -> list[str]:
    warnings: list[str] = []
    try:
        host_is_loopback = ipaddress.ip_address(cfg.server.host).is_loopback
    except ValueError:
        host_is_loopback = cfg.server.host in {"localhost"}
    publicish = bool(cfg.server.public_base_url) or not host_is_loopback
    if publicish:
        for route in cfg.routes.values():
            if route.verify.type == "none":
                warnings.append(
                    f"route {route.name} uses verify.type=none with public/non-loopback posture"
                )
    return warnings

def run_doctor(config_path: str | None = None) -> dict[str, Any]:
    checks: dict[str, dict[str, Any]] = {}
    try:
        cfg = load_config(config_path)
        checks["config"] = {"status": "pass", "message": "config parsed", "routes": len(cfg.routes)}
    except Exception as exc:
        return {"ok": False, "checks": {"config": {"status": "fail", "message": str(exc)}}}
    checks["hermes_importable"] = {
        "status": "pass" if importlib.util.find_spec("hermes_cli") else "warn",
        "message": "Hermes modules importable" if importlib.util.find_spec("hermes_cli") else "Hermes modules were not found in this environment",
    }
    try:
        entry_points = importlib.metadata.entry_points(group="hermes_agent.plugins")
        found = any(ep.name == "webhook-router" for ep in entry_points)
    except Exception:
        found = False
    checks["entry_point"] = {"status": "pass" if found else "warn", "message": "webhook-router entry point installed" if found else "package is not installed with entry point metadata"}
    duplicate_paths = len({route.listen_path for route in cfg.routes.values()}) != len(cfg.routes)
    checks["duplicate_paths"] = {"status": "fail" if duplicate_paths else "pass", "message": "duplicate listen paths found" if duplicate_paths else "listen paths are unique"}
    missing_env = [route.verify.secret_env for route in cfg.routes.values() if route.verify.type != "none" and route.verify.secret_env and not os.environ.get(route.verify.secret_env)]
    checks["signature_secrets"] = {"status": "warn" if missing_env else "pass", "message": "some signature env vars are missing" if missing_env else "signature env vars present or not required", "missing": missing_env}
    posture_warnings = security_posture_warnings(cfg)
    checks["security_posture"] = {"status": "warn" if posture_warnings else "pass", "message": "verify.type=none is exposed outside loopback/local-only posture" if posture_warnings else "verification posture is local-only or signed", "warnings": posture_warnings}
    script_issues = []
    for route in cfg.routes.values():
        if route.script:
            command = Path(route.script.command).expanduser()
            if not command.exists() or not os.access(command, os.X_OK):
                script_issues.append({"route": route.name, "command": str(command)})
    checks["scripts"] = {"status": "warn" if script_issues else "pass", "message": "some scripts are missing or not executable" if script_issues else "script filters executable or absent", "issues": script_issues}
    if cfg.server.audit_log:
        try:
            audit_path = Path(cfg.server.audit_log).expanduser()
            audit_path.parent.mkdir(parents=True, exist_ok=True)
            probe = audit_path.parent / ".webhook-router-write-test"
            probe.write_text("ok")
            probe.unlink()
            checks["audit_log"] = {"status": "pass", "message": "audit log directory writable"}
        except Exception as exc:
            checks["audit_log"] = {"status": "fail", "message": str(exc)}
    else:
        checks["audit_log"] = {"status": "warn", "message": "audit log disabled"}
    reachability = []
    for route in cfg.routes.values():
        try:
            response = httpx.get(route.forward_url, timeout=0.25)
            status = "pass" if 200 <= response.status_code < 300 else "warn"
            item: dict[str, Any] = {"route": route.name, "status": status, "http_status": response.status_code}
            if status == "warn":
                item["error"] = f"forward URL returned HTTP {response.status_code}"
            reachability.append(item)
        except Exception as exc:
            reachability.append({"route": route.name, "status": "warn", "error": str(exc)})
    checks["forward_urls"] = {"status": "warn" if any(item["status"] == "warn" for item in reachability) else "pass", "message": "some forward URLs were not reachable; this is expected if Hermes gateway is not running" if any(item["status"] == "warn" for item in reachability) else "forward URLs responded", "routes": reachability}
    return {"ok": all(check["status"] != "fail" for check in checks.values()), "checks": checks}


async def _test_or_explain(args: argparse.Namespace, explain_only: bool) -> int:
    cfg = load_config(_config_arg(args))
    route = _route(cfg, args.route)
    payload = _load_json_file(args.payload, {})
    headers = _load_json_file(args.headers, {})
    body = json.dumps(payload).encode()
    if explain_only:
        _json(explain_filters_only(route, payload))
    else:
        client = None if args.forward else httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"dry_run": True})))
        try:
            decision = await decide_route(route, body=body, headers=headers, client=client, dry_run=not args.forward)
        finally:
            if client:
                await client.aclose()
        _json(decision)
    return 0


def _config_arg(args: argparse.Namespace) -> str | None:
    return getattr(args, "config", None) or getattr(args, "global_config", None)


def handle_cli(args: argparse.Namespace) -> int:
    config_arg = _config_arg(args)
    if args.command == "init":
        target = Path(config_arg).expanduser() if config_arg else default_config_path()
        path = write_example_config(target, overwrite=args.force)
        print(f"created {path}")
        print("Hermes webhook route forwards should target http://127.0.0.1:8644/webhooks/<route-name>")
        return 0
    if args.command == "serve":
        cfg = load_config(config_arg)
        if config_arg:
            os.environ["HERMES_WEBHOOK_ROUTER_CONFIG"] = str(Path(config_arg).expanduser())
        host = args.host or cfg.server.host
        port = args.port or cfg.server.port
        serve_cfg = cfg if not args.host else RouterConfig(server=type(cfg.server)(host=host, port=port, public_base_url=cfg.server.public_base_url, audit_log=cfg.server.audit_log, redact_fields=cfg.server.redact_fields), routes=cfg.routes, path=cfg.path)
        for warning in security_posture_warnings(serve_cfg):
            print(f"WARNING: {warning}", file=sys.stderr)
        uvicorn.run("hermes_webhook_router.server:app_from_config_path", factory=True, host=host, port=port, reload=args.reload, log_level=args.log_level)
        return 0
    if args.command == "routes":
        _json({"routes": _route_rows(load_config(config_arg))})
        return 0
    if args.command == "test":
        return asyncio.run(_test_or_explain(args, False))
    if args.command == "explain":
        return asyncio.run(_test_or_explain(args, True))
    if args.command == "doctor":
        _json(run_doctor(config_arg))
        return 0
    raise ValueError(f"unknown command {args.command}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hermes webhook-router")
    setup_argparse(parser)
    return handle_cli(parser.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
