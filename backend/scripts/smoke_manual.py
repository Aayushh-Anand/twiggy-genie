"""Phase 8.1 local live acceptance test. Creates demo accounts and one simulated order.

No Gemini calls, real payments or real delivery. Run only on a seeded local server.
"""
import argparse

import httpx


def main(base_url):
    with httpx.Client(base_url=base_url, timeout=30, trust_env=False) as http:
        def call(method, path, headers=None, body=None, status=200):
            r = http.request(method, path, headers=headers, json=body)
            assert r.status_code == status, f"{method} {path}: expected {status}, got {r.status_code}: {r.text[:250]}"
            return r.json() if r.content else None

        assert call("GET", "/health/db")["database"] == "connected"
        call("GET", "/api/ui/restaurants", status=401)
        profile = {"city": "Delhi", "diet": "jain", "allergens": ["peanut", "dairy"], "budget": 400}
        def auth():
            # Do not print or persist tokens.
            token = call("POST", "/api/eval/token", body=profile)["token"]
            return {"Authorization": "Bearer " + token}

        a, b = auth(), auth()
        def snapshot(headers=a):
            return call("GET", "/api/ui/snapshot", headers)

        old = snapshot()
        assert old["profile"]["diet"] == "jain"
        change = {"city":"Mumbai","diet":"veg","allergens":[],"default_budget":1500,
                  "address":"Simulated smoke-test address, Mumbai",
                  "expected_version":old["cart"]["version"],"clear_cart":False}
        call("PUT","/api/ui/profile",a,{**change,"default_budget":2001},422)
        changed = call("PUT","/api/ui/profile",a,change)
        assert changed["city"] == "Mumbai" and changed["diet"] == "veg"
        current = snapshot()
        assert current["profile"]["default_budget"] == 1500
        assert snapshot(b)["profile"]["city"] == "Delhi"
        assert old["cart"]["cart_id"] == current["cart"]["cart_id"]
        assert current["cart"]["version"] > old["cart"]["version"]
        print("PASS: editable persisted profile, budget cap, account isolation")

        rs = call("GET","/api/ui/restaurants?limit=20",a)
        assert rs["restaurants"], "No eligible Mumbai restaurants; check seed data."
        dishes = []
        for r in rs["restaurants"]:
            menu = call("GET",f"/api/ui/restaurants/{r['id']}/menu",a)
            dishes.extend(d for d in menu["dishes"] if d["veg_type"]=="veg" and d["price"]<=500)
            if dishes:
                break
        assert dishes, "No affordable vegetarian dish found."
        dish = dishes[0]
        cart = current["cart"]
        add = {"dish_id":dish["id"],"quantity":1,"expected_version":cart["version"]}
        cart = call("POST","/api/ui/cart/items",a,add)
        assert cart["item_count"] == 1
        call("POST","/api/ui/cart/items",a,add,409)
        assert snapshot(b)["cart"]["item_count"] == 0
        assert snapshot()["cart"]["item_count"] == 1
        print("PASS: catalog, menu, manual add, version conflict and isolation")

        blocked_change = {**change,"expected_version":cart["version"],"diet":"any"}
        call("PUT","/api/ui/profile",a,blocked_change,409)
        assert snapshot()["cart"]["item_count"] == 1

        def review(c):
            p = call("POST","/api/ui/checkout/preview",a,{"expected_version":c["version"]})
            assert p["requires_confirmation"] is True
            assert p["total"] == c["total"]
            saved=call("GET","/api/genie/conversation",a)["pending_preview"]
            assert saved["confirmation_id"] == p["confirmation_id"]
            return {"confirmation_id":p["confirmation_id"],"expected_version":c["version"]}

        p = review(cart)
        call("POST","/api/ui/checkout/confirm",b,p,409)
        assert not snapshot()["orders"]
        call("POST","/api/ui/checkout/decline",a,{"confirmation_id":p["confirmation_id"]},204)
        call("POST","/api/ui/checkout/confirm",a,p,409)
        print("PASS: explicit preview, cross-account denial, decline and no order")

        p = review(cart)
        cart = call("PATCH",f"/api/ui/cart/items/{cart['items'][0]['id']}",a,{"quantity":2,"expected_version":cart["version"]})
        call("POST","/api/ui/checkout/confirm",a,p,409)
        assert not snapshot()["orders"]
        print("PASS: cart edit invalidates prior approval")

        p = review(cart)
        order = call("POST","/api/ui/checkout/confirm",a,p)
        orderid = order["order_id"]
        assert order["payment_mode"] == "SIMULATED"
        assert order["total"] == cart["total"]
        assert snapshot()["cart"]["item_count"] == 0
        call("POST","/api/ui/checkout/confirm",a,p,409)
        call("GET",f"/api/ui/orders/{orderid}",b,status=404)
        assert call("GET",f"/api/ui/orders/{orderid}",a)["order_id"] == orderid
        assert call("POST",f"/api/ui/orders/{orderid}/cancel",a)["status"] == "CANCELLED"
        assert snapshot()["orders"][0]["order_id"] == orderid
        print("PASS: manual placement, one-time approval, history, track and cancel")

        cart = snapshot()["cart"]
        cart = call("POST","/api/ui/cart/items",a,{"dish_id":dish["id"],"quantity":1,"expected_version":cart["version"]})
        p = review(cart)
        call("PUT","/api/ui/profile",a,{**change,"default_budget":800,"expected_version":cart["version"],"clear_cart":True})
        assert snapshot()["cart"]["item_count"] == 0
        assert snapshot()["orders"][0]["order_id"] == orderid
        call("POST","/api/ui/checkout/confirm",a,p,409)
        print("PASS: explicit profile change clears cart and preview but retains history")
        print("\nALL PHASE 8.1 LIVE MANUAL ORDERING CHECKS PASSED")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    main(parser.parse_args().base_url.rstrip("/"))
