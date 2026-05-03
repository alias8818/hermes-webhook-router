from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def redact(value: Any, fields: list[str]) -> Any:
    field_names = {field.lower() for field in fields}
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for key, item in value.items():
            if key.lower() in field_names or any(marker in key.lower() for marker in field_names):
                redacted[key] = "[REDACTED]"
            else:
                redacted[key] = redact(item, fields)
        return redacted
    if isinstance(value, list):
        return [redact(item, fields) for item in value]
    return value


class AuditLogger:
    def __init__(self, path: str | None, redact_fields: list[str]) -> None:
        self.path = Path(path).expanduser() if path else None
        self.redact_fields = redact_fields

    def log(self, event: dict[str, Any]) -> None:
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        row = {"ts": datetime.now(UTC).isoformat(), **redact(event, self.redact_fields)}
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
