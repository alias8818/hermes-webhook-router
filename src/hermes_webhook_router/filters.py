from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import jmespath


@dataclass(frozen=True)
class FilterResult:
    expr: str
    passed: bool
    value: Any = None
    error: str | None = None


def evaluate_expression(expr: str, payload: dict[str, Any]) -> FilterResult:
    try:
        value = jmespath.search(expr, payload)
        return FilterResult(expr=expr, passed=bool(value), value=value)
    except Exception as exc:
        return FilterResult(expr=expr, passed=False, error=str(exc))


def evaluate_filters(filters: list[dict[str, Any]], payload: dict[str, Any]) -> tuple[bool, list[FilterResult]]:
    results: list[FilterResult] = []
    for item in filters:
        expr = str(item.get("expr", "")) if isinstance(item, dict) else str(item)
        result = evaluate_expression(expr, payload)
        results.append(result)
        if not result.passed:
            return False, results
    return True, results


def filter_failure_reason(results: list[FilterResult]) -> str:
    failed = next((item for item in results if not item.passed), None)
    if not failed:
        return "filters passed"
    if failed.error:
        return f"filter error: {failed.expr}: {failed.error}"
    return f"filter failed: {failed.expr}"
