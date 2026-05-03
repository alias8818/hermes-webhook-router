import argparse
import json
from pathlib import Path

import yaml

from hermes_webhook_router.cli import handle_cli, run_doctor, setup_argparse
from hermes_webhook_router.commands import handle_slash_command
from hermes_webhook_router.tools import webhook_router_status, webhook_router_test


def _config(tmp_path: Path) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "routes": {
                    "r": {
                        "listen_path": "/r",
                        "forward_url": "https://example.test/r",
                        "filters": [{"expr": "action == 'ok'"}],
                    }
                }
            }
        )
    )
    return path


def test_cli_explain_outputs_filter_results(tmp_path, capsys):
    cfg = _config(tmp_path)
    payload = tmp_path / "payload.json"
    payload.write_text(json.dumps({"action": "no"}))
    parser = argparse.ArgumentParser()
    setup_argparse(parser)
    args = parser.parse_args(["--config", str(cfg), "explain", "r", "--payload", str(payload)])
    assert handle_cli(args) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["decision"] == "ignored"
    assert out["filters"][0]["passed"] is False


def test_plugin_handlers_return_json_strings(tmp_path):
    cfg = _config(tmp_path)
    status = json.loads(webhook_router_status({"config_path": str(cfg)}))
    assert status["ok"] is True
    decision = json.loads(webhook_router_test({"config_path": str(cfg), "route": "r", "payload": {"action": "ok"}, "headers": {}}))
    assert decision["ok"] is True
    slash = json.loads(handle_slash_command("status", config_path=str(cfg)))
    assert slash["ok"] is True


def test_doctor_warns_for_none_verify_public_posture(tmp_path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(
        yaml.safe_dump(
            {
                "server": {"host": "0.0.0.0"},
                "routes": {"r": {"listen_path": "/r", "forward_url": "https://example.test/r", "verify": {"type": "none"}}},
            }
        )
    )
    report = run_doctor(str(cfg))
    assert report["checks"]["security_posture"]["status"] == "warn"

async def test_plugin_test_handler_is_safe_inside_running_loop(tmp_path):
    cfg = _config(tmp_path)
    result = json.loads(webhook_router_test({"config_path": str(cfg), "route": "r", "payload": {"action": "ok"}, "headers": {}}))
    assert result["ok"] is True


def test_cli_explain_signed_route_bypasses_signature_for_filter_debug(tmp_path, capsys):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(
        yaml.safe_dump(
            {
                "routes": {
                    "signed": {
                        "listen_path": "/signed",
                        "forward_url": "https://example.test/signed",
                        "verify": {"type": "github_hmac_sha256", "secret_env": "MISSING_SECRET"},
                        "filters": [{"expr": "action == 'opened'"}],
                    }
                }
            }
        )
    )
    payload = tmp_path / "payload.json"
    payload.write_text(json.dumps({"action": "opened"}))
    parser = argparse.ArgumentParser()
    setup_argparse(parser)
    args = parser.parse_args(["explain", "signed", "--config", str(cfg), "--payload", str(payload)])
    assert handle_cli(args) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["decision"] == "accepted"
    assert out["filters"][0]["passed"] is True


def test_doctor_includes_forward_url_reachability(tmp_path):
    cfg = _config(tmp_path)
    report = run_doctor(str(cfg))
    assert "forward_urls" in report["checks"]
