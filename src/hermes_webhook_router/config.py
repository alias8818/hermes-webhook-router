from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

DEFAULT_REDACT_FIELDS = ["token", "authorization", "password", "secret"]


def hermes_home() -> Path:
    return Path(os.environ.get("HERMES_HOME", "~/.hermes")).expanduser()


def default_config_path() -> Path:
    return hermes_home() / "webhook-router.yaml"


@dataclass(frozen=True)
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8766
    public_base_url: str | None = None
    audit_log: str | None = None
    redact_fields: list[str] = field(default_factory=lambda: DEFAULT_REDACT_FIELDS.copy())


@dataclass(frozen=True)
class VerifyConfig:
    type: str = "none"
    secret_env: str | None = None
    header: str = "X-Hub-Signature-256"
    prefix: str = "sha256="


@dataclass(frozen=True)
class ForwardConfig:
    timeout_seconds: float = 10
    retries: int = 1


@dataclass(frozen=True)
class ScriptConfig:
    command: str
    timeout_seconds: float = 5
    fail_open: bool = False


@dataclass(frozen=True)
class RouteConfig:
    name: str
    listen_path: str
    forward_url: str
    method: str = "POST"
    verify: VerifyConfig = field(default_factory=VerifyConfig)
    filters: list[dict[str, Any]] = field(default_factory=list)
    event_headers: dict[str, Any] = field(default_factory=dict)
    transform: dict[str, Any] = field(default_factory=lambda: {"mode": "pass"})
    forward: ForwardConfig = field(default_factory=ForwardConfig)
    script: ScriptConfig | None = None


@dataclass(frozen=True)
class RouterConfig:
    server: ServerConfig
    routes: dict[str, RouteConfig]
    path: Path | None = None


def _as_dict(value: Any, name: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be a mapping")
    return value


def _normalize_path(path: str) -> str:
    if not path.startswith("/"):
        path = f"/{path}"
    return path


def parse_config(data: dict[str, Any], path: Path | None = None) -> RouterConfig:
    server_data = _as_dict(data.get("server"), "server")
    server = ServerConfig(
        host=str(server_data.get("host", "127.0.0.1")),
        port=int(server_data.get("port", 8766)),
        public_base_url=server_data.get("public_base_url"),
        audit_log=server_data.get("audit_log"),
        redact_fields=list(server_data.get("redact_fields") or DEFAULT_REDACT_FIELDS),
    )
    routes_data = _as_dict(data.get("routes"), "routes")
    routes: dict[str, RouteConfig] = {}
    seen_paths: dict[str, str] = {}
    for name, raw in routes_data.items():
        route_data = _as_dict(raw, f"routes.{name}")
        if "listen_path" not in route_data or "forward_url" not in route_data:
            raise ValueError(f"route {name} requires listen_path and forward_url")
        listen_path = _normalize_path(str(route_data["listen_path"]))
        if listen_path in seen_paths:
            raise ValueError(f"duplicate listen_path {listen_path!r}: {seen_paths[listen_path]} and {name}")
        seen_paths[listen_path] = str(name)
        verify_data = _as_dict(route_data.get("verify"), f"routes.{name}.verify")
        forward_data = _as_dict(route_data.get("forward"), f"routes.{name}.forward")
        script_raw = route_data.get("script")
        script = None
        if script_raw:
            script_data = _as_dict(script_raw, f"routes.{name}.script")
            command = script_data.get("command")
            if not command:
                raise ValueError(f"route {name} script requires command")
            script = ScriptConfig(
                command=str(command),
                timeout_seconds=float(script_data.get("timeout_seconds", 5)),
                fail_open=bool(script_data.get("fail_open", False)),
            )
        filters = route_data.get("filters") or []
        if isinstance(filters, dict) and "any" in filters:
            raise ValueError("filters.any groups are not supported in MVP; use a list of AND expressions")
        if not isinstance(filters, list):
            raise ValueError(f"route {name} filters must be a list")
        routes[str(name)] = RouteConfig(
            name=str(name),
            listen_path=listen_path,
            forward_url=str(route_data["forward_url"]),
            method=str(route_data.get("method", "POST")).upper(),
            verify=VerifyConfig(
                type=str(verify_data.get("type", "none")),
                secret_env=verify_data.get("secret_env"),
                header=str(verify_data.get("header", "X-Hub-Signature-256")),
                prefix=str(verify_data.get("prefix", "sha256=")),
            ),
            filters=filters,
            event_headers=_as_dict(route_data.get("event_headers"), f"routes.{name}.event_headers"),
            transform=_as_dict(route_data.get("transform", {"mode": "pass"}), f"routes.{name}.transform") or {"mode": "pass"},
            forward=ForwardConfig(
                timeout_seconds=float(forward_data.get("timeout_seconds", 10)),
                retries=int(forward_data.get("retries", 1)),
            ),
            script=script,
        )
    return RouterConfig(server=server, routes=routes, path=path)


def load_config(path: str | Path | None = None) -> RouterConfig:
    target = Path(path).expanduser() if path else default_config_path()
    data = yaml.safe_load(target.read_text()) or {}
    if not isinstance(data, dict):
        raise ValueError("config root must be a mapping")
    return parse_config(data, target)


def example_config() -> dict[str, Any]:
    return {
        "server": {
            "host": "127.0.0.1",
            "port": 8766,
            "public_base_url": "https://hooks.example.com",
            "audit_log": "~/.hermes/logs/webhook-router.jsonl",
            "redact_fields": DEFAULT_REDACT_FIELDS,
        },
        "routes": {
            "todoist-hermes-label": {
                "listen_path": "/router/todoist-hermes-label",
                "forward_url": "http://127.0.0.1:8644/webhooks/todoist-hermes-label",
                "method": "POST",
                "verify": {"type": "none"},
                "filters": [
                    {"expr": "event_name == 'item:updated'"},
                    {"expr": "contains(event_data.labels || `[]`, 'hermes')"},
                ],
                "transform": {
                    "mode": "merge",
                    "add": {"router": {"matched_route": "todoist-hermes-label", "reason": "Todoist item updated with hermes label"}},
                },
                "forward": {"timeout_seconds": 10, "retries": 1},
            },
            "github-issue-triage": {
                "listen_path": "/router/github-issue-triage",
                "forward_url": "http://127.0.0.1:8644/webhooks/github-issue-triage",
                "method": "POST",
                "verify": {"type": "github_hmac_sha256", "secret_env": "GITHUB_WEBHOOK_SECRET"},
                "event_headers": {"allow": {"X-GitHub-Event": ["issues"]}},
                "filters": [{"expr": "action == 'labeled'"}, {"expr": "label.name == 'needs-ai'"}],
                "transform": {"mode": "merge", "add": {"router": {"matched_route": "github-issue-triage", "original_event": "{headers.X-GitHub-Event}"}}},
                "forward": {"timeout_seconds": 10, "retries": 1},
            },
        },
    }


def write_example_config(path: str | Path | None = None, overwrite: bool = False) -> Path:
    target = Path(path).expanduser() if path else default_config_path()
    if target.exists() and not overwrite:
        raise FileExistsError(f"config already exists: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(yaml.safe_dump(example_config(), sort_keys=False))
    return target
