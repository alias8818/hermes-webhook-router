# Route configuration

Default config path:

```text
$HERMES_HOME/webhook-router.yaml
```

If `HERMES_HOME` is unset, the router uses `~/.hermes/webhook-router.yaml`.

## Top-level shape

```yaml
server:
  host: "127.0.0.1"
  port: 8766
  public_base_url: "https://hooks.example.com"
  audit_log: "~/.hermes/logs/webhook-router.jsonl"
  redact_fields:
    - token
    - authorization
    - password
    - secret

routes:
  route-name:
    listen_path: "/router/route-name"
    forward_url: "http://127.0.0.1:8644/webhooks/route-name"
```

## `server`

| Field | Default | Description |
| --- | --- | --- |
| `host` | `127.0.0.1` | Bind address for `serve`. Keep loopback unless a reverse proxy is handling TLS and access control. |
| `port` | `8766` | Router port. |
| `public_base_url` | unset | Optional public URL used for operator documentation and security posture checks. |
| `audit_log` | unset | Optional JSONL decision log path. Payloads are not logged by default. |
| `redact_fields` | token-like names | Case-insensitive field names/fragments to redact from audit events. |

## Route fields

| Field | Required | Description |
| --- | ---: | --- |
| `listen_path` | yes | HTTP path the provider calls. A missing leading slash is added automatically. |
| `forward_url` | yes | Hermes built-in webhook endpoint to forward accepted payloads to. |
| `method` | no | HTTP method. Defaults to `POST`. |
| `verify` | no | Signature verification config. Defaults to `type: none`. |
| `event_headers` | no | Header allow-list before filters. Useful for GitHub event classes. |
| `filters` | no | List of ANDed JMESPath expressions. Empty means accept all verified payloads. |
| `script` | no | Optional executable script filter. |
| `transform` | no | Payload transform. Defaults to `mode: pass`. |
| `forward` | no | Forward timeout and retries. |

## Filters

Filters use [JMESPath](https://jmespath.org/) syntax. Every filter in the list must evaluate truthy.

```yaml
filters:
  - expr: "action == 'labeled'"
  - expr: "label.name == 'needs-ai'"
  - expr: "contains(labels[].name, 'triage')"
```

Missing fields evaluate false. Use `explain` to inspect each expression:

```bash
hermes webhook-router explain github-issue-triage --payload payload.json --config ~/.hermes/webhook-router.yaml
```

`explain` is filter-focused and does not require a valid live signature.

## Event header allow-list

```yaml
event_headers:
  allow:
    X-GitHub-Event:
      - issues
```

Header names are matched case-insensitively.

## Verification

### `none`

```yaml
verify:
  type: none
```

Use only for local testing or providers whose signing behavior has not been verified. `serve` and `doctor` warn when unsigned routes appear public.

### GitHub HMAC SHA-256

```yaml
verify:
  type: github_hmac_sha256
  secret_env: GITHUB_WEBHOOK_SECRET
```

Uses `X-Hub-Signature-256` over the raw body in `sha256=<hex>` form with constant-time comparison.

### Generic HMAC SHA-256

```yaml
verify:
  type: generic_hmac_sha256
  secret_env: WEBHOOK_SECRET
  header: X-Hub-Signature-256
  prefix: "sha256="
```

## Script filters

```yaml
script:
  command: "~/.hermes/scripts/filter_custom_webhook.py"
  timeout_seconds: 5
  fail_open: false
```

The router sends JSON to stdin:

```json
{
  "headers": {"X-GitHub-Event": "issues"},
  "payload": {"action": "labeled"},
  "route": "custom"
}
```

Scripts return one of:

```json
{"action": "allow"}
{"action": "skip", "reason": "not relevant"}
{"action": "rewrite", "payload": {"new": "payload"}}
```

Rules:

- Executed with `shell=False`.
- Timeout enforced; timed-out children are killed.
- Non-JSON stdout skips by default.
- Non-zero exit skips by default.
- `fail_open: true` allows on script runtime failures, but should be used sparingly.

## Transforms

### Pass

```yaml
transform:
  mode: pass
```

Forwards the original payload.

### Merge

```yaml
transform:
  mode: merge
  add:
    router:
      matched_route: "github-issue-triage"
      original_event: "{headers.X-GitHub-Event}"
```

Deep-merges `add` into the original payload. Header placeholders are case-insensitive.

### Replace

```yaml
transform:
  mode: replace
  payload:
    source: github
    action: "{payload.action}"
    issue_number: "{payload.issue.number}"
    repo: "{payload.repository.full_name}"
```

If placeholder resolution fails, the route is ignored unless `transform.fail_open: true`.

## Forwarding

```yaml
forward:
  timeout_seconds: 10
  retries: 1
```

The router forwards JSON and preserves useful event headers:

- `X-GitHub-Event`
- `X-GitHub-Delivery`
- `Content-Type`

It adds:

- `X-Hermes-Webhook-Router: 1`
- `X-Hermes-Webhook-Route: <route>`
- `X-Hermes-Webhook-Decision: accepted`

Only upstream `2xx` responses count as successful forwarding. Exceptions and non-`2xx` responses return `forward_failed` to the webhook caller.
