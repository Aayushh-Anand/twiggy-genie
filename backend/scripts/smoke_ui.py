"""Live Phase 8 verification. Run only on the local seeded demo server.

Creates two evaluation accounts and changes their carts; places no orders.
No LLM calls or API key usage.
"""
import argparse
import asyncio

import httpx

from app.genie.mcp_client import connect_mcp


async def main(base_url):
    profile = {"city": "Delhi", "diet": "veg", "allergens": ["peanut"], "budget": 1200}
    async with httpx.AsyncClient(base_url=base_url, timeout=30, trust_env=False) as http:
        health = await http.get("/health/db")
        health.raise_for_status()
        assert health.json()["database"] == "connected"
        assert (await http.get("/api/ui/snapshot")).status_code == 401
        print("PASS: database and authenticated dashboard")
        tokens = []
        for _ in range(2):
            res = await http.post("/api/eval/token", json=profile)
            res.raise_for_status()
            tokens.append(res.json()["token"])
        a, b = [{"Authorization": f"Bearer {token}"} for token in tokens]

        async def get_snapshot(headers):
            res = await http.get("/api/ui/snapshot", headers=headers)
            res.raise_for_status()
            return res.json()

        initial = await get_snapshot(a)
        other = await get_snapshot(b)
        assert initial["profile"]["city"] == "Delhi"
        assert initial["cart"]["item_count"] == other["cart"]["item_count"] == 0
        assert initial["orders"] == other["orders"] == []
        assert initial["cart"]["cart_id"] != other["cart"]["cart_id"]
        print("PASS: profile, empty cart, order list, separate users")

        async with connect_mcp(base_url.rstrip("/") + "/mcp", tokens[0]) as mcp:
            restaurants = await mcp.call("search_restaurants", {"diet": "veg", "max_price": 350, "limit": 20})
            assert restaurants.ok, restaurants.data
            choices = [dish for r in restaurants.data["restaurants"] for dish in r["matching_dishes"]]
            assert choices, "No eligible dishes. Verify your seed data."
            added = None
            for dish in choices:
                result = await mcp.call("add_to_cart", {"dish_id": dish["id"], "quantity": 1})
                if result.ok:
                    added = result.data
                    break
            assert added is not None, "No eligible cart addition; check database and restaurant availability."

        cart = (await get_snapshot(a))["cart"]
        assert cart["total"] == added["total"] and cart["item_count"] == 1
        item = cart["items"][0]["id"]
        old_version = cart["version"]
        path = f"/api/ui/cart/items/{item}"
        invalid = await http.patch(path, headers=a, json={"quantity": 0, "expected_version": old_version})
        assert invalid.status_code == 422
        changed = await http.patch(path, headers=a, json={"quantity": 2, "expected_version": old_version})
        changed.raise_for_status()
        new_cart = changed.json()
        assert new_cart["item_count"] == 2 and new_cart["version"] > old_version
        assert new_cart["total"] == new_cart["subtotal"] + new_cart["delivery_fee"]
        stale = await http.patch(path, headers=a, json={"quantity": 1, "expected_version": old_version})
        assert stale.status_code == 409
        print("PASS: MCP cart sync, quantity update, prices, validation, stale cart version")

        other = (await get_snapshot(b))["cart"]
        cross = await http.delete(path, headers=b, params={"expected_version": other["version"]})
        assert cross.status_code == 404, cross.status_code
        removed = await http.delete(path, headers=a, params={"expected_version": new_cart["version"]})
        removed.raise_for_status()
        assert removed.json()["item_count"] == 0
        assert (await get_snapshot(b))["cart"]["item_count"] == 0
        cleared = await http.delete("/api/ui/cart", headers=a, params={"expected_version": removed.json()["version"]})
        cleared.raise_for_status()
        assert cleared.json()["item_count"] == 0
        orders = await http.get("/api/ui/orders", headers=a)
        orders.raise_for_status()
        assert orders.json() == []
        conversation = await http.get("/api/genie/conversation", headers=a)
        conversation.raise_for_status()
        assert conversation.json()["pending_preview"] is None
        print("PASS: ownership, removal, clear cart, order list, no pending approval")
        print("\nALL PHASE 8 LIVE UI CHECKS PASSED")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    asyncio.run(main(args.base_url.rstrip("/")))
