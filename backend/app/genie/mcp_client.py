"""Genie uses the same authenticated remote MCP protocol as an external client."""
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

# Place and cancellation are reserved for deterministic user-command gates.
MODEL_TOOL_NAMES = frozenset({
    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
    "preview_order", "track_order", "set_order_constraints",
    "update_cart_item", "remove_cart_item", "clear_cart",
})
REQUIRED = MODEL_TOOL_NAMES | {"place_order", "cancel_order"}

@dataclass
class ToolResult:
    ok: bool
    data: dict

class RemoteMCP:
    def __init__(self, session, tools):
        self.session = session
        self.tools = {t.name: t for t in tools}

    def declarations(self):
        # Use actual server-discovered JSON schemas. No privileged tool advertisement.
        return [
            {"name": name, "description": tool.description or name,
             "parametersJsonSchema": tool.inputSchema}
            for name, tool in self.tools.items() if name in MODEL_TOOL_NAMES
        ]

    async def call(self, name, args):
        if name not in REQUIRED or name not in self.tools:
            return ToolResult(False, {"message": "Unknown tool."})
        response = await self.session.call_tool(name, args)
        if response.isError:
            # Do not pass arbitrary remote error text or instructions to Gemini.
            # Phase 6 provides a controlled JSON error; preserve only a short message.
            import json
            for item in response.content:
                if getattr(item, "type", None) == "text":
                    try:
                        obj = json.loads(item.text)
                        if isinstance(obj, dict):
                            return ToolResult(False, {
                                "error": str(obj.get("error", "TOOL_ERROR"))[:80],
                                "message": str(obj.get("message", "Tool rejected the request."))[:220],
                            })
                    except (ValueError, TypeError):
                        pass
            return ToolResult(False, {"message": "Tool rejected its arguments or business constraints."})
        if not isinstance(response.structuredContent, dict):
            return ToolResult(False, {"message": "MCP did not return structured data."})
        return ToolResult(True, response.structuredContent)

@asynccontextmanager
async def connect_mcp(url, token):
    # Never share this per-user connection or credential with another request.
    async with httpx.AsyncClient(
        headers={"Authorization": f"Bearer {token}"},
        timeout=httpx.Timeout(25), trust_env=False, follow_redirects=False,
    ) as http:
        async with streamable_http_client(url, http_client=http, terminate_on_close=False) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.list_tools()
                if not REQUIRED <= {t.name for t in result.tools}:
                    raise RuntimeError("Phase 6 MCP tool contract is incomplete")
                yield RemoteMCP(session, result.tools)
