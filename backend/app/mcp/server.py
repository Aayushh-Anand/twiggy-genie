"""Actual MCP protocol server (official MCP SDK v1, Streamable HTTP)."""
from collections.abc import Callable
from contextlib import asynccontextmanager
import logging
from typing import Any

import anyio
from fastapi import HTTPException
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import ValidationError
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.mcp import contracts as c

logger = logging.getLogger(__name__)
# name: (description, input model, output model, read-only, destructive, idempotent)
TOOLS = {
    "search_restaurants": ("Search restaurants and matching safe dishes. Prices are INR. Defaults to the authenticated user's city.", c.Search, c.RestaurantList, True, False, True),
    "get_menu": ("Get eligible dishes for a restaurant ID; profile and saved restrictions always apply.", c.Menu, c.MenuResult, True, False, True),
    "add_to_cart": ("Add quantity of an existing dish ID to this user's cart. Use set_order_constraints before adding when the user specifies additional restrictions.", c.Add, c.Cart, False, False, False),
    "view_cart": ("Read this user's cart, totals in INR, ETA and constraints.", c.Empty, c.Cart, True, False, True),
    "preview_order": ("Create a five-minute order confirmation ID. Show the complete preview to the user and wait for explicit approval. Does NOT place an order.", c.Preview, c.PreviewResult, False, False, False),
    "place_order": ("Place a simulated order only AFTER the user explicitly approves the current preview. Requires its valid, unexpired, single-use confirmation_id. Never invent or reuse IDs.", c.Place, c.Order, False, True, False),
    "track_order": ("Track an existing order belonging to the authenticated user.", c.OrderID, c.Order, True, False, True),
    "cancel_order": ("Cancel this user's eligible order only when requested by the user.", c.OrderID, c.Order, False, True, True),
    "set_order_constraints": ("Set additional dietary, allergen, budget, spice and ETA restrictions before selecting dishes. Restrictions are merged and cannot weaken earlier restrictions.", c.Constraints, c.ConstraintResult, False, False, False),
    "update_cart_item": ("Set the cart item's quantity using item_id from view_cart.", c.Update, c.Cart, False, True, False),
    "remove_cart_item": ("Remove an item from the user's cart using its item_id.", c.Remove, c.Cart, False, True, False),
    "clear_cart": ("Clear the current user's cart when requested. Saved request constraints remain in effect.", c.Empty, c.Cart, False, True, False),
}


def bearer(request: Request) -> str | None:
    values = request.headers.getlist("authorization")
    if len(values) != 1:
        return None
    scheme, _, token = values[0].partition(" ")
    if scheme.lower() != "bearer" or not token or any(ch.isspace() for ch in token):
        return None
    return token


def tool_error(code: str, message: str) -> types.CallToolResult:
    import json
    return types.CallToolResult(
        isError=True,
        content=[types.TextContent(type="text", text=json.dumps({"error": code, "message": message}))],
    )


def create_server(execute: Callable[[str, str, dict], Any]) -> Server:
    server = Server("twiggy-genie")

    @server.list_tools()
    async def list_tools():
        return [
            types.Tool(
                name=name, description=details[0],
                inputSchema=details[1].model_json_schema(),
                outputSchema=details[2].model_json_schema(mode="serialization"),
                annotations=types.ToolAnnotations(
                    readOnlyHint=details[3], destructiveHint=details[4],
                    idempotentHint=details[5], openWorldHint=False,
                ),
            )
            for name, details in TOOLS.items()
        ]

    @server.call_tool(validate_input=True)
    async def call_tool(name: str, arguments: dict):
        details = TOOLS.get(name)
        if details is None:
            return tool_error("UNKNOWN_TOOL", "Tool not found.")
        request = server.request_context.request
        token = bearer(request) if isinstance(request, Request) else None
        if not token:
            return tool_error("UNAUTHORIZED", "A valid bearer token is required.")
        try:
            # SDK validates JSON Schema; Pydantic additionally checks UUID format and strict integers.
            params = details[1].model_validate(arguments).model_dump()
        except ValidationError:
            return tool_error("INVALID_ARGUMENTS", "Arguments do not match the tool schema.")
        try:
            result = await anyio.to_thread.run_sync(execute, token, name, params)
            return details[2].model_validate(result).model_dump(mode="json")
        except HTTPException as exc:
            message = exc.detail if isinstance(exc.detail, str) and exc.status_code < 500 else "Request could not be completed."
            return tool_error(f"HTTP_{exc.status_code}", message)
        except Exception:
            logger.exception("MCP tool failed: %s", name)
            return tool_error("INTERNAL_ERROR", "The service could not complete this request.")

    return server


class Gateway:
    def __init__(self, authenticate: Callable[[str], bool]):
        self.authenticate = authenticate
        self.manager: StreamableHTTPSessionManager | None = None

    async def __call__(self, scope, receive, send):
        request = Request(scope, receive=receive)
        token = bearer(request)
        try:
            valid = token is not None and await anyio.to_thread.run_sync(self.authenticate, token)
        except Exception:
            logger.exception("MCP authentication service unavailable")
            await JSONResponse({"detail": "Authentication unavailable"}, status_code=503)(scope, receive, send)
            return
        if not valid:
            await JSONResponse(
                {"detail": "Invalid or missing bearer token"},
                status_code=401, headers={"WWW-Authenticate": "Bearer"},
            )(scope, receive, send)
            return
        if self.manager is None:
            await JSONResponse({"detail": "MCP server not started"}, status_code=503)(scope, receive, send)
            return
        await self.manager.handle_request(scope, receive, send)


def install_mcp(app, *, authenticate=None, execute=None):
    """Install exact /mcp route and a fresh manager on every app startup."""
    if authenticate is None or execute is None:
        from app.mcp.bridge import authenticate as db_authenticate, execute as db_execute
        authenticate = authenticate or db_authenticate
        execute = execute or db_execute

    gateway = Gateway(authenticate)
    original_lifespan = app.router.lifespan_context
    app.add_route("/mcp", gateway, methods=["GET", "POST", "DELETE"], include_in_schema=False)

    @asynccontextmanager
    async def lifespan(application):
        # Intended for a non-browser bearer-token client. Local origin/host
        # protection is enabled; explicitly allow deployment host via env.
        import os
        hosts = ["127.0.0.1", "localhost", "[::1]", "127.0.0.1:*", "localhost:*", "[::1]:*"]
        hosts += [h.strip() for h in os.getenv("MCP_ALLOWED_HOSTS", "").split(",") if h.strip()]
        origins = ["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"]
        origins += [o.strip() for o in os.getenv("MCP_ALLOWED_ORIGINS", "").split(",") if o.strip()]
        manager = StreamableHTTPSessionManager(
            app=create_server(execute), stateless=True, json_response=True,
            security_settings=TransportSecuritySettings(
                enable_dns_rebinding_protection=True, allowed_hosts=hosts,
                allowed_origins=origins,
            ),
        )
        async with original_lifespan(application) as state:
            async with manager.run():
                gateway.manager = manager
                try:
                    yield state
                finally:
                    gateway.manager = None

    app.router.lifespan_context = lifespan
