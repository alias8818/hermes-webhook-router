import os
from pathlib import Path

from hermes_webhook_router.config import ScriptConfig
from hermes_webhook_router.scripts import run_script_filter


def _script(tmp_path: Path, body: str) -> str:
    path = tmp_path / "filter.py"
    path.write_text(body)
    os.chmod(path, 0o755)
    return str(path)


def test_script_allow(tmp_path):
    cmd = _script(tmp_path, '#!/usr/bin/env python3\nimport json\nprint(json.dumps({"action":"allow"}))\n')
    result = run_script_filter(ScriptConfig(command=cmd), headers={}, payload={}, route="r")
    assert result.action == "allow"


def test_script_skip(tmp_path):
    cmd = _script(tmp_path, '#!/usr/bin/env python3\nimport json\nprint(json.dumps({"action":"skip","reason":"no"}))\n')
    result = run_script_filter(ScriptConfig(command=cmd), headers={}, payload={}, route="r")
    assert result.action == "skip"
    assert result.reason == "no"


def test_script_timeout_skips(tmp_path):
    cmd = _script(tmp_path, '#!/usr/bin/env python3\nimport time\ntime.sleep(1)\n')
    result = run_script_filter(ScriptConfig(command=cmd, timeout_seconds=0.01), headers={}, payload={}, route="r")
    assert result.action == "skip"
    assert result.error == "timeout"
