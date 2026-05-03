# Hermes Webhook Router

Filter and transform noisy webhooks before they trigger Hermes Agent LLM runs.

```text
SaaS webhook → router filter/transform → Hermes webhook route → Hermes Agent
```

Hermes Webhook Router is a small external pre-router plus Hermes plugin control surface. It sits in front of Hermes' built-in webhook endpoint, verifies inbound requests, evaluates route filters, optionally rewrites payloads, and forwards only accepted events to Hermes.

## Why use it?

Webhook providers often send broad event streams. If every event reaches Hermes, the agent may spend tokens and compute deciding that an event is irrelevant. This router lets you reject noisy events before Hermes creates a prompt.

Common uses:

- Only run Hermes for Todoist tasks with a `hermes` label.
- Only run Hermes for GitHub issues labeled `needs-ai`.
- Normalize webhook payloads before forwarding them to Hermes prompts.
- Test and explain filters locally before sending live webhook traffic.

## Features

- Standalone FastAPI/ASGI HTTP router.
- Hermes plugin entry point for `hermes webhook-router ...` and `/webhook-router ...` diagnostics.
- YAML route configuration.
- JMESPath filter expressions with AND semantics.
- Optional script filters with JSON stdin/stdout protocol, timeout, `shell=False`, and fail-closed default.
- Transform modes: `pass`, `merge`, and `replace` with `{payload.*}` / `{headers.*}` placeholders.
- Signature verification: GitHub HMAC SHA-256 and generic HMAC SHA-256.
- Safe forwarding semantics: only upstream `2xx` counts as forwarded; non-`2xx` returns `forward_failed`.
- Redacted audit logging without echoing transformed payloads in live responses.
- CLI dry-run, explain, route listing, and doctor checks.

## Install

```bash
pip install hermes-webhook-router
hermes plugins enable webhook-router
```

For local development:

```bash
git clone https://github.com/alias8818/hermes-webhook-router.git
cd hermes-webhook-router
python -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
pytest
ruff check .
mypy src/hermes_webhook_router
```

## Quick start

Create a router config:

```bash
export HERMES_HOME="$HOME/.hermes"
hermes webhook-router init
```

Start Hermes' built-in webhook gateway separately, then start the router:

```bash
hermes-webhook-router serve --config "$HERMES_HOME/webhook-router.yaml"
```

Point your webhook provider at the router path, for example:

```text
https://hooks.example.com/router/todoist-hermes-label
```

The router forwards accepted events to the configured Hermes endpoint, for example:

```text
http://127.0.0.1:8644/webhooks/todoist-hermes-label
```

## CLI reference

All commands accept `--config ~/.hermes/webhook-router.yaml` either before or after the subcommand.

```bash
# Create an example config if one does not already exist
hermes webhook-router init --config ~/.hermes/webhook-router.yaml

# Run the standalone HTTP router
hermes-webhook-router serve --config ~/.hermes/webhook-router.yaml --host 127.0.0.1 --port 8766

# List configured routes
hermes webhook-router routes --config ~/.hermes/webhook-router.yaml

# Explain filters without requiring live signatures or forwarding
hermes webhook-router explain github-issue-triage --payload payload.json --config ~/.hermes/webhook-router.yaml

# Dry-run a route decision and transformed payload preview
hermes webhook-router test github-issue-triage --payload payload.json --headers headers.json --config ~/.hermes/webhook-router.yaml

# Actually forward during a test
hermes webhook-router test github-issue-triage --payload payload.json --headers headers.json --forward --config ~/.hermes/webhook-router.yaml

# Validate config, secrets, scripts, audit path, security posture, and forward URL reachability
hermes webhook-router doctor --config ~/.hermes/webhook-router.yaml
```

## Route configuration

A minimal route:

```yaml
server:
  host: "127.0.0.1"
  port: 8766
  audit_log: "~/.hermes/logs/webhook-router.jsonl"

routes:
  todoist-hermes-label:
    listen_path: "/router/todoist-hermes-label"
    forward_url: "http://127.0.0.1:8644/webhooks/todoist-hermes-label"
    method: "POST"
    verify:
      type: "none"
    filters:
      - expr: "event_name == 'item:updated'"
      - expr: "contains(event_data.labels || `[]`, 'hermes')"
    transform:
      mode: "merge"
      add:
        router:
          matched_route: "todoist-hermes-label"
          reason: "Todoist item updated with hermes label"
    forward:
      timeout_seconds: 10
      retries: 1
```

See [`docs/route-config.md`](docs/route-config.md) for every field.

## Provider examples

### Todoist label filter

```yaml
filters:
  - expr: "event_name == 'item:updated'"
  - expr: "contains(event_data.labels || `[]`, 'hermes')"
```

### GitHub issue label filter

```yaml
verify:
  type: github_hmac_sha256
  secret_env: GITHUB_WEBHOOK_SECRET
event_headers:
  allow:
    X-GitHub-Event: [issues]
filters:
  - expr: "action == 'labeled'"
  - expr: "label.name == 'needs-ai'"
```

More examples live in [`examples/`](examples/) and [`docs/provider-examples.md`](docs/provider-examples.md).

## Hermes webhook platform snippet

The router does not replace Hermes' webhook platform. It forwards accepted payloads into ordinary Hermes webhook routes:

```yaml
platforms:
  webhook:
    enabled: true
    extra:
      port: 8644
      routes:
        todoist-hermes-label:
          events: []
          prompt: |
            A Todoist task event passed the webhook-router filter.
            Task: {event_data.content}
            Labels: {event_data.labels}
            URL: {event_data.url}
          deliver: log
```

## Security model

- Bind to loopback by default and terminate public TLS in a reverse proxy such as Caddy, nginx, or ngrok.
- Use provider signatures where available. `verify.type: none` is for local testing; `doctor` and `serve` warn when unsigned routes look publicly exposed.
- Script filters are privileged automation and should be reviewed like cron jobs.
- The router sends JSON to scripts over stdin and executes with `shell=False` plus a timeout.
- Live webhook responses do not include transformed payloads or filter internals.
- Audit logs redact configured secret-like fields and record decisions without payloads by default.

See [`docs/security.md`](docs/security.md).

## Systemd example

```ini
[Unit]
Description=Hermes Webhook Router
After=network.target

[Service]
Type=simple
Environment=HERMES_HOME=/home/hermes/.hermes
Environment=GITHUB_WEBHOOK_SECRET=change-me
ExecStart=/home/hermes/.local/bin/hermes-webhook-router serve --config /home/hermes/.hermes/webhook-router.yaml
Restart=on-failure
RestartSec=5
User=hermes
WorkingDirectory=/home/hermes

[Install]
WantedBy=multi-user.target
```

## Troubleshooting

- **No forward:** run `explain`; the first false filter is reported.
- **Invalid HMAC:** check the provider secret env var and signature header.
- **Hermes gateway unavailable:** `doctor` warns when forward URLs cannot be reached or return non-`2xx`.
- **Route mismatch:** ensure the provider posts to `listen_path` and the router forwards to Hermes `/webhooks/<route>`.
- **Script skipped:** inspect `doctor` for executable checks and audit logs for timeout/non-JSON/exit-code reasons.

See [`docs/troubleshooting.md`](docs/troubleshooting.md).

## Development and release checks

```bash
python -m pip install -e ".[dev]"
pytest
ruff check .
mypy src/hermes_webhook_router
python -m build
```

## License

MIT. See [`LICENSE`](LICENSE).
