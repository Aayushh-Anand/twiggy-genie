"""End-to-end smoke test through the actual MCP Python client over HTTP.
Creates fresh, simulated evaluation users and one simulated cancelled order.
Run only against your local/demo environment.
"""
import argparse
import asyncio
from contextlib import AsyncExitStack
from uuid import uuid4
from urllib.parse import urlsplit

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


REQUIRED = {
    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
    "preview_order", "place_order", "track_order", "cancel_order",
}


async def call(session, name, args=None, *, error=False):
    result = await session.call_tool(name, args or {})
    assert result.isError == error, f"{name}: unexpected result: {result.content}"
    if error:
        return
    assert isinstance(result.structuredContent, dict), f"{name}: missing structured output"
    return result.structuredContent


async def connect(stack, base_url, token):
    http_client = await stack.enter_async_context(
        httpx.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=30, trust_env=False)
    )
    read, write, _ = await stack.enter_async_context(
        streamable_http_client(f"{base_url}/mcp", http_client=http_client, terminate_on_close=False)
    )
    session = await stack.enter_async_context(ClientSession(read, write))
    await session.initialize()
    return session


async def main(base_url):
    profile = {"diet": "veg", "allergens": ["peanut", "egg"], "city": "Delhi", "budget": 1000}
    async with httpx.AsyncClient(timeout=30, trust_env=False) as http:
        health = await http.get(base_url + "/health/db")
        health.raise_for_status()
        assert health.json()["database"] == "connected"
        no_auth = await http.post(
            base_url + "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={"Accept": "application/json, text/event-stream"},
        )
        assert no_auth.status_code == 401, no_auth.text
        bad = await http.post(base_url + "/api/eval/token", json={**profile, "budget": 2001})
        assert bad.status_code == 422, bad.text
        responses = [await http.post(base_url + "/api/eval/token", json=profile) for _ in range(2)]
        for response in responses:
            response.raise_for_status()
        token_a, token_b = [response.json()["token"] for response in responses]
        assert token_a != token_b
        print("PASS: database, bearer enforcement, evaluation account creation, budget cap")

    async with AsyncExitStack() as stack:
        a = await connect(stack, base_url, token_a)
        b = await connect(stack, base_url, token_b)
        listed = await a.list_tools()
        names = {tool.name for tool in listed.tools}
        assert REQUIRED <= names, names
        print("PASS: MCP initialize and tool discovery:", len(names), "tools")

        # Set additional restrictions BEFORE selecting/adding food.
        restrictions = await call(a, "set_order_constraints", {"budget": 900, "max_spice": 4, "exclude_allergens": ["shellfish"]})
        assert restrictions["effective"]["budget"] == 900
        assert restrictions["effective"]["max_spice"] == 4
        assert {"peanut", "egg", "shellfish"} <= set(restrictions["effective"]["exclude_allergens"])
        # A subsequent broader request may not relax earlier saved constraints.
        unchanged = await call(a, "set_order_constraints", {"budget": 1000, "max_spice": 5})
        assert unchanged["effective"]["budget"] == 900
        assert unchanged["effective"]["max_spice"] == 4
        print("PASS: persistent, monotonic request guardrails")

        restaurants = await call(a, "search_restaurants", {"limit": 20, "diet": "veg"})
        assert restaurants["restaurants"], "No eligible restaurants; check seed data."
        restaurant = restaurants["restaurants"][0]
        menu = await call(a, "get_menu", {"restaurant_id": restaurant["id"], "limit": 30})
        assert menu["dishes"], "No eligible dishes."
        for dish in menu["dishes"]:
            assert dish["veg_type"] == "veg"
            assert not {"peanut", "egg", "shellfish"} & set(dish["allergens"])
            assert dish["spice_level"] <= 4
        dish_id = menu["dishes"][0]["id"]
        print("PASS: restaurant discovery and filtered menu")

        await call(a, "add_to_cart", {"dish_id": dish_id, "quantity": 21}, error=True)
        cart = await call(a, "add_to_cart", {"dish_id": dish_id, "quantity": 1})
        assert cart["item_count"] == 1 and cart["total"] <= 900
        current = await call(a, "view_cart")
        assert current["cart_id"] == cart["cart_id"]
        other_cart = await call(b, "view_cart")
        assert other_cart["cart_id"] != cart["cart_id"] and other_cart["item_count"] == 0
        print("PASS: add/view cart, quantity limit, user isolation")

        await call(a, "place_order", {}, error=True)
        await call(a, "place_order", {"confirmation_id": str(uuid4())}, error=True)
        stale = await call(a, "preview_order")
        assert stale["requires_confirmation"] is True
        assert stale["confirmation_id"]
        await call(b, "place_order", {"confirmation_id": stale["confirmation_id"]}, error=True)
        await call(a, "remove_cart_item", {"item_id": cart["items"][0]["id"]})
        await call(a, "add_to_cart", {"dish_id": dish_id})
        await call(a, "place_order", {"confirmation_id": stale["confirmation_id"]}, error=True)
        print("PASS: missing, fake, cross-user and stale confirmations rejected")

        preview = await call(a, "preview_order", {"budget": 900})
        # This scripted test approval is solely for a fresh simulated evaluation account.
        order = await call(a, "place_order", {"confirmation_id": preview["confirmation_id"]})
        assert order["total"] == preview["total"] and order["payment_mode"] == "SIMULATED"
        await call(a, "place_order", {"confirmation_id": preview["confirmation_id"]}, error=True)
        tracked = await call(a, "track_order", {"order_id": order["order_id"]})
        assert tracked["order_id"] == order["order_id"]
        await call(b, "track_order", {"order_id": order["order_id"]}, error=True)
        await call(b, "cancel_order", {"order_id": order["order_id"]}, error=True)
        cancelled = await call(a, "cancel_order", {"order_id": order["order_id"]})
        assert cancelled["status"] == "CANCELLED"
        empty = await call(a, "view_cart")
        assert empty["item_count"] == 0
        print("PASS: preview, place, single-use confirmation, track, cancel, order ownership and cart reset")
    print("\nALL MCP LIVE CHECKS PASSED")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    base_url = parser.parse_args().url.rstrip("/")
    parsed = urlsplit(base_url)
    if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}):
        parser.error("Use HTTPS for remote URLs; HTTP is allowed only for loopback.")
    asyncio.run(main(base_url))
