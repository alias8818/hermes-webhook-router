# Troubleshooting

## List routes

```bash
hermes webhook-router routes --config ~/.hermes/webhook-router.yaml
```

Confirm the provider URL matches `listen_path` and the Hermes URL matches `forward_url`.

## Explain why a payload was ignored

```bash
hermes webhook-router explain route-name --payload payload.json --config ~/.hermes/webhook-router.yaml
```

`explain` evaluates filters only. It does not require a valid signature and does not forward.

## Preview transform output

```bash
hermes webhook-router test route-name --payload payload.json --headers headers.json --config ~/.hermes/webhook-router.yaml
```

Add `--forward` only when you intentionally want to send to Hermes.

## Invalid HMAC signature

Check:

- The provider secret env var is exported in the router service environment.
- The provider is using the raw request body for HMAC.
- The configured header/prefix matches the provider docs.
- The proxy is not modifying the request body.

## Hermes gateway unavailable

Run:

```bash
hermes webhook-router doctor --config ~/.hermes/webhook-router.yaml
```

`forward_urls` warnings are expected when Hermes is not running. Start Hermes' webhook platform and rerun `doctor`.

## `forward_failed`

`forward_failed` means the router accepted the event but Hermes did not return `2xx`. Common causes:

- Hermes is not listening on the configured port.
- The route name in Hermes config does not match the router `forward_url`.
- Hermes rejected the method or payload.

## Script filter skipped

Check that the script exists and is executable:

```bash
chmod +x ~/.hermes/scripts/filter_custom_webhook.py
hermes webhook-router doctor --config ~/.hermes/webhook-router.yaml
```

The script must print one valid JSON object with `action` equal to `allow`, `skip`, or `rewrite`.
