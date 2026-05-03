import httpx

from hermes_webhook_router.config import RouteConfig
from hermes_webhook_router.forwarder import forward_payload


async def test_forwarder_preserves_headers():
    seen = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.update(request.headers)
        return httpx.Response(204)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    route = RouteConfig(name="r", listen_path="/r", forward_url="https://example.test/webhooks/r")
    result = await forward_payload(route, {"ok": True}, {"X-GitHub-Event": "issues", "Authorization": "secret"}, client=client)
    await client.aclose()
    assert result.ok
    assert seen["x-github-event"] == "issues"
    assert seen["x-hermes-webhook-router"] == "1"
    assert "authorization" not in seen
