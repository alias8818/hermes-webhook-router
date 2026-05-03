from __future__ import annotations

from .schemas import STATUS_SCHEMA, TEST_SCHEMA
from .tools import webhook_router_status, webhook_router_test

__all__ = ["register"]
__version__ = "0.1.0"


def register(ctx):
    """Register Hermes Webhook Router plugin without starting the HTTP server."""
    from .cli import handle_cli, setup_argparse
    from .commands import handle_slash_command

    ctx.register_cli_command(
        name="webhook-router",
        help="Manage Hermes Webhook Router",
        setup_fn=setup_argparse,
        handler_fn=handle_cli,
    )
    ctx.register_command(
        "webhook-router",
        handler=handle_slash_command,
        description="Inspect Hermes Webhook Router status and test routes",
    )
    ctx.register_tool(
        name="webhook_router_status",
        toolset="webhook-router",
        schema=STATUS_SCHEMA,
        handler=webhook_router_status,
    )
    ctx.register_tool(
        name="webhook_router_test",
        toolset="webhook-router",
        schema=TEST_SCHEMA,
        handler=webhook_router_test,
    )
