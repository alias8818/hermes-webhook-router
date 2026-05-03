from __future__ import annotations

import copy
import re
from typing import Any

PLACEHOLDER = re.compile(r"\{(payload|headers)\.([^{}]+)\}")


def deep_merge(base: dict[str, Any], add: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, value in add.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _lookup(root: Any, dotted: str, *, case_insensitive: bool = False) -> Any:
    current = root
    for part in dotted.split("."):
        if isinstance(current, dict):
            if part in current:
                current = current[part]
                continue
            if case_insensitive:
                lowered = part.lower()
                match = next((key for key in current if str(key).lower() == lowered), None)
                if match is not None:
                    current = current[match]
                    continue
        raise KeyError(dotted)
    return current


def render_placeholders(value: Any, payload: dict[str, Any], headers: dict[str, str]) -> Any:
    if isinstance(value, dict):
        return {k: render_placeholders(v, payload, headers) for k, v in value.items()}
    if isinstance(value, list):
        return [render_placeholders(v, payload, headers) for v in value]
    if not isinstance(value, str):
        return value

    def replace(match: re.Match[str]) -> str:
        source, path = match.groups()
        root = payload if source == "payload" else headers
        return str(_lookup(root, path, case_insensitive=source == "headers"))

    full = PLACEHOLDER.fullmatch(value)
    if full:
        source, path = full.groups()
        return _lookup(payload if source == "payload" else headers, path, case_insensitive=source == "headers")
    return PLACEHOLDER.sub(replace, value)


def apply_transform(config: dict[str, Any], payload: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
    mode = str(config.get("mode", "pass"))
    if mode == "pass":
        return copy.deepcopy(payload)
    if mode == "merge":
        add = render_placeholders(config.get("add") or {}, payload, headers)
        if not isinstance(add, dict):
            raise ValueError("merge transform add must be a mapping")
        return deep_merge(payload, add)
    if mode == "replace":
        replacement = render_placeholders(config.get("payload") or {}, payload, headers)
        if not isinstance(replacement, dict):
            raise ValueError("replace transform payload must be a mapping")
        return replacement
    raise ValueError(f"unsupported transform mode: {mode}")
