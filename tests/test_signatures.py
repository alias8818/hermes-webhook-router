from hermes_webhook_router.config import VerifyConfig
from hermes_webhook_router.signatures import compute_hmac_sha256, verify_signature


def test_github_signature_valid(monkeypatch):
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "secret")
    body = b'{"ok":true}'
    headers = {"X-Hub-Signature-256": compute_hmac_sha256("secret", body)}
    ok, error = verify_signature(VerifyConfig(type="github_hmac_sha256", secret_env="GITHUB_WEBHOOK_SECRET"), headers, body)
    assert ok
    assert error is None


def test_github_signature_invalid(monkeypatch):
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "secret")
    ok, error = verify_signature(
        VerifyConfig(type="github_hmac_sha256", secret_env="GITHUB_WEBHOOK_SECRET"),
        {"X-Hub-Signature-256": "sha256=bad"},
        b"{}",
    )
    assert not ok
    assert "failed" in error
