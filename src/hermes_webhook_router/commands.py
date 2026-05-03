from __future__ import annotations

import json
from typing import Any

from .tools import webhook_router_status, webhook_router_test


def handle_slash_command(command: str | dict[str, Any], **kwargs: Any) -> str:
    try:
        text = command.get("text", "") if isinstance(command, dict) else str(command or "")
        parts = text.strip().split(maxsplit=1)
        action = parts[0] if parts else "status"
        rest = parts[1] if len(parts) > 1 else ""
        if action == "status":
            return webhook_router_status({"config_path": kwargs.get("config_path")}, **kwargs)
        if action == "test":
            payload = kwargs.get("payload") or {}
            headers = kwargs.get("headers") or {}
            return webhook_router_test({"config_path": kwargs.get("config_path"), "route": rest, "payload": payload, "headers": headers, "forward": False}, **kwargs)
        return json.dumps({"ok": False, "error": f"Unknown /webhook-router action: {action}"}, sort_keys=True)
    except Exception as exc:
        return json.dumps({"ok": False, "error": str(exc)}, sort_keys=True)
