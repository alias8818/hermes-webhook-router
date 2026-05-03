import httpx

from hermes_webhook_router.config import RouteConfig, RouterConfig, ServerConfig
from hermes_webhook_router.server import create_app


def _config(route: RouteConfig) -> RouterConfig:
    return RouterConfig(server=ServerConfig(), routes={route.name: route})


async def test_server_ignored_event_does_not_forward():
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200)

    route = RouteConfig(
        name="github",
        listen_path="/router/github",
        forward_url="https://example.test/webhooks/github",
        filters=[{"expr": "action == 'labeled'"}],
    )
    app = create_app(_config(route), client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/router/github", json={"action": "opened"})
    assert response.status_code == 200
    assert response.json()["status"] == "ignored"
    assert calls == 0


async def test_server_accepted_event_forwards():
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(202)

    route = RouteConfig(
        name="github",
        listen_path="/router/github",
        forward_url="https://example.test/webhooks/github",
        filters=[{"expr": "action == 'labeled'"}],
    )
    app = create_app(_config(route), client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/router/github", json={"action": "labeled"})
    assert response.status_code == 202
    assert response.json()["status"] == "accepted"
    assert calls == 1

async def test_server_accepted_response_excludes_debug_payload():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200)

    route = RouteConfig(
        name="github",
        listen_path="/router/github",
        forward_url="https://example.test/webhooks/github",
        filters=[{"expr": "action == 'labeled'"}],
        transform={"mode": "merge", "add": {"secret_payload": "visible only internally"}},
    )
    app = create_app(_config(route), client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/router/github", json={"action": "labeled"})
    body = response.json()
    assert body["status"] == "accepted"
    assert "payload" not in body
    assert "filters" not in body
    assert "forward_url" not in body


async def test_server_audit_log_excludes_payload_by_default(tmp_path):
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200)

    audit_path = tmp_path / "audit.jsonl"
    route = RouteConfig(name="r", listen_path="/r", forward_url="https://example.test/r")
    cfg = RouterConfig(server=ServerConfig(audit_log=str(audit_path)), routes={"r": route})
    app = create_app(cfg, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        await client.post("/r", json={"token": "secret", "content": "private"})
    logged = audit_path.read_text()
    assert "private" not in logged
    assert "secret" not in logged
    assert "accepted" in logged


async def test_server_forward_5xx_retries_then_reports_failure():
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503)

    route = RouteConfig(
        name="r",
        listen_path="/r",
        forward_url="https://example.test/r",
        forward=__import__("hermes_webhook_router.config", fromlist=["ForwardConfig"]).ForwardConfig(retries=1),
    )
    app = create_app(_config(route), client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/r", json={"ok": True})
    assert response.status_code == 502
    assert response.json()["status"] == "forward_failed"
    assert calls == 2

async def test_server_forward_404_reports_failure_without_retry():
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(404)

    route = RouteConfig(name="r", listen_path="/r", forward_url="https://example.test/missing")
    app = create_app(_config(route), client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/r", json={"ok": True})
    assert response.status_code == 502
    assert response.json()["status"] == "forward_failed"
    assert response.json()["forward_status"] == 404
    assert calls == 1
