# Provider examples

These examples assume Hermes' built-in webhook gateway listens on `127.0.0.1:8644` and the router listens on `127.0.0.1:8766` behind your public HTTPS reverse proxy.

## Todoist label-trigger filter

Todoist support is intentionally configured with `verify.type: none` until its signing behavior is verified in your deployment. Keep this route behind trusted infrastructure.

```yaml
routes:
  todoist-hermes-label:
    listen_path: "/router/todoist-hermes-label"
    forward_url: "http://127.0.0.1:8644/webhooks/todoist-hermes-label"
    verify:
      type: none
    filters:
      - expr: "event_name == 'item:updated'"
      - expr: "contains(event_data.labels || `[]`, 'hermes')"
    transform:
      mode: merge
      add:
        router:
          matched_route: todoist-hermes-label
          reason: Todoist item updated with hermes label
```

Smoke-test ignored payload:

```bash
curl -s -X POST http://127.0.0.1:8766/router/todoist-hermes-label \
  -H 'Content-Type: application/json' \
  -d '{"event_name":"item:updated","event_data":{"labels":["other"]}}'
```

Expected: `status` is `ignored`.

## GitHub issue label filter

```yaml
routes:
  github-issue-triage:
    listen_path: "/router/github-issue-triage"
    forward_url: "http://127.0.0.1:8644/webhooks/github-issue-triage"
    verify:
      type: github_hmac_sha256
      secret_env: GITHUB_WEBHOOK_SECRET
    event_headers:
      allow:
        X-GitHub-Event: [issues]
    filters:
      - expr: "action == 'labeled'"
      - expr: "label.name == 'needs-ai'"
    transform:
      mode: merge
      add:
        router:
          matched_route: github-issue-triage
          original_event: "{headers.X-GitHub-Event}"
```

Set the secret before starting the router:

```bash
export GITHUB_WEBHOOK_SECRET='change-me'
```

Use `explain` to debug filters without a valid signature:

```bash
hermes webhook-router explain github-issue-triage --payload github_payload.json --config ~/.hermes/webhook-router.yaml
```

## Linear priority filter

If your provider signs with HMAC SHA-256, use `generic_hmac_sha256` and match the provider's header/prefix format.

```yaml
routes:
  linear-priority:
    listen_path: "/router/linear-priority"
    forward_url: "http://127.0.0.1:8644/webhooks/linear-priority"
    verify:
      type: generic_hmac_sha256
      secret_env: LINEAR_WEBHOOK_SECRET
      header: X-Linear-Signature
      prefix: ""
    filters:
      - expr: "data.priority >= `3`"
    transform:
      mode: replace
      payload:
        provider: linear
        title: "{payload.data.title}"
        priority: "{payload.data.priority}"
```

## Hermes webhook config

Router routes forward into standard Hermes webhook routes:

```yaml
platforms:
  webhook:
    enabled: true
    extra:
      port: 8644
      routes:
        github-issue-triage:
          events: []
          prompt: |
            A GitHub issue event passed webhook-router filtering.
            Repository: {repository.full_name}
            Issue: {issue.html_url}
            Label: {label.name}
          deliver: log
```
