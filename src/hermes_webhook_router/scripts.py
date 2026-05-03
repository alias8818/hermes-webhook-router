from __future__ import annotations

import asyncio
import json
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import ScriptConfig


@dataclass(frozen=True)
class ScriptResult:
    action: str
    payload: dict[str, Any] | None = None
    reason: str | None = None
    error: str | None = None

    @property
    def allowed(self) -> bool:
        return self.action in {"allow", "rewrite"}


def _command(config: ScriptConfig) -> list[str]:
    return shlex.split(str(Path(config.command).expanduser()))


def _fallback(config: ScriptConfig, reason: str, error: str | None = None) -> ScriptResult:
    return ScriptResult("allow" if config.fail_open else "skip", reason=reason, error=error)


def _parse_output(config: ScriptConfig, stdout: str) -> ScriptResult:
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError as exc:
        return _fallback(config, "script returned non-json", str(exc))
    action = data.get("action")
    if action == "allow":
        return ScriptResult("allow", reason=data.get("reason"))
    if action == "skip":
        return ScriptResult("skip", reason=data.get("reason") or "script skipped")
    if action == "rewrite":
        rewritten = data.get("payload")
        if not isinstance(rewritten, dict):
            return ScriptResult("skip", reason="script rewrite payload must be object")
        return ScriptResult("rewrite", payload=rewritten, reason=data.get("reason"))
    return ScriptResult("skip", reason=f"unsupported script action: {action}")


async def run_script_filter_async(
    config: ScriptConfig,
    *,
    headers: dict[str, str],
    payload: dict[str, Any],
    route: str,
) -> ScriptResult:
    stdin = json.dumps({"headers": headers, "payload": payload, "route": route}).encode()
    proc: asyncio.subprocess.Process | None = None
    try:
        proc = await asyncio.create_subprocess_exec(
            *_command(config),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(stdin), timeout=config.timeout_seconds)
    except TimeoutError:
        if proc and proc.returncode is None:
            proc.kill()
            await proc.wait()
        return _fallback(config, "script timeout", "timeout")
    except Exception as exc:
        return _fallback(config, "script failed to run", str(exc))
    if proc.returncode != 0:
        return _fallback(config, f"script exited {proc.returncode}", stderr.decode().strip() or None)
    return _parse_output(config, stdout.decode())


def run_script_filter(
    config: ScriptConfig,
    *,
    headers: dict[str, str],
    payload: dict[str, Any],
    route: str,
) -> ScriptResult:
    return asyncio.run(run_script_filter_async(config, headers=headers, payload=payload, route=route))
