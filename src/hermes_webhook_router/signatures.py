from __future__ import annotations

import hmac
import os
from hashlib import sha256
from typing import Mapping

from .config import VerifyConfig


def _header(headers: Mapping[str, str], name: str) -> str | None:
    lname = name.lower()
    for key, value in headers.items():
        if key.lower() == lname:
            return value
    return None


def compute_hmac_sha256(secret: str, body: bytes, prefix: str = "sha256=") -> str:
    digest = hmac.new(secret.encode(), body, sha256).hexdigest()
    return f"{prefix}{digest}"


def verify_signature(config: VerifyConfig, headers: Mapping[str, str], body: bytes) -> tuple[bool, str | None]:
    if config.type == "none":
        return True, None
    if config.type not in {"github_hmac_sha256", "generic_hmac_sha256"}:
        return False, f"unsupported verification type: {config.type}"
    if not config.secret_env:
        return False, "signature secret_env is not configured"
    secret = os.environ.get(config.secret_env)
    if not secret:
        return False, f"signature secret env var is missing: {config.secret_env}"
    header_name = "X-Hub-Signature-256" if config.type == "github_hmac_sha256" else config.header
    supplied = _header(headers, header_name)
    if not supplied:
        return False, f"signature header is missing: {header_name}"
    expected = compute_hmac_sha256(secret, body, config.prefix)
    if not hmac.compare_digest(supplied, expected):
        return False, "signature verification failed"
    return True, None
