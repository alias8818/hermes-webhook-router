# Security guide

Hermes Webhook Router is designed to reduce unnecessary Hermes Agent runs, not to be an internet edge security appliance by itself. Use it with normal webhook deployment hardening.

## Recommended deployment

```text
Internet → TLS reverse proxy → 127.0.0.1:8766 router → 127.0.0.1:8644 Hermes webhook gateway
```

Recommended controls:

- Terminate TLS in Caddy, nginx, a cloud load balancer, or ngrok.
- Bind the router to loopback unless a trusted network boundary is in place.
- Keep Hermes' webhook gateway on loopback.
- Use provider signature verification whenever available.
- Run `hermes webhook-router doctor` after config changes.

## Signature verification

Use `github_hmac_sha256` for GitHub webhooks. Use `generic_hmac_sha256` only when the provider signs the raw body with HMAC SHA-256 and documents its header/prefix format.

`verify.type: none` is for local testing and explicitly trusted routes. `serve` and `doctor` warn when unsigned routes are combined with public-looking posture.

## Script filters

Script filters are privileged local programs. Treat them like cron jobs or deploy hooks:

- Review scripts before enabling them.
- Keep them in a controlled directory.
- Do not pass extra secrets through the environment unless the script truly needs them.
- Keep timeouts low.
- Prefer `fail_open: false`.

The router executes scripts with `shell=False`, sends request data over stdin, requires JSON stdout, and kills timed-out children.

## Audit logging

Audit logs are optional JSONL decision logs. Live payloads and transformed payloads are not logged by default. Secret-like keys are redacted from logged metadata using `server.redact_fields`.

Example:

```yaml
server:
  audit_log: "~/.hermes/logs/webhook-router.jsonl"
  redact_fields:
    - token
    - authorization
    - password
    - secret
```

## Forwarding failures

Only Hermes upstream `2xx` responses count as successful forwarding. Non-`2xx` responses and network errors produce `forward_failed` with router HTTP `502`, allowing providers that retry failed deliveries to retry.
