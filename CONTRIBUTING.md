# Contributing

## Development setup

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
```

## Required checks

Run all checks before opening a pull request:

```bash
pytest
ruff check .
mypy src/hermes_webhook_router
```

If you change packaging metadata, also run:

```bash
python -m pip install build
python -m build
```

## Design expectations

- Keep the router external to Hermes core unless a raw pre-dispatch hook is verified upstream.
- Do not auto-start the HTTP server from plugin registration.
- Do not log webhook payloads by default.
- Treat non-`2xx` Hermes forward responses as failed forwarding.
- Keep script filters fail-closed by default.
