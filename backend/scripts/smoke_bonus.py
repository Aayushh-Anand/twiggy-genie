"""Local bonus acceptance test: one simulated order, no Gemini or weather requests."""
import argparse
import httpx


def main(base_url):
    with httpx.Client(base_url=base_url,timeout=30,trust_env=False) as http:
        def call(method,path,headers=None,body=None,status=200):
            r=http.request(method,path,headers=headers,json=body)
            assert r.status_code==status,f"{method} {path}: expected {status}, got {r.status_code}: {r.text[:200]}"
            return r.json() if r.content else None

        profile={"city":"Delhi","diet":"veg","allergens":["peanut"],"budget":1500}
        def account():
            return {"Authorization":"Bearer "+call("POST","/api/eval/token",body=profile)["token"]}
        a,b=account(),account()
        def snapshot(headers=a):
            return call("GET","/api/ui/snapshot",headers)
        original=snapshot()
        call("GET","/api/group/host",status=401)
        call("GET","/api/group/guest",status=404)
        context=call("GET","/api/ui/suggestions?weather=false",a)
        assert context["weather"] is None and context["period"]
        assert all(x["dish"]["veg_type"]=="veg" and "peanut" not in x["dish"]["allergens"] for x in context["suggestions"])
        print("PASS: contextual suggestions use actual eligible dishes, no weather requested")

        def invite():
            result=call("POST","/api/group/host",a)
            assert result["active"] and len(result["invite_token"])==43
            return {"X-Group-Invite":result["invite_token"]}

        first=invite(); group=invite()
        call("GET","/api/group/guest",first,status=404)
        assert call("GET","/api/group/host",a)["active"]
        assert not call("GET","/api/group/host",b)["active"]
        guest=call("GET","/api/group/guest",group)
        assert set(guest)=={"city","expires_at","cart"}
        assert not {"cart_id","effective_constraints","requested_constraints","address","user_id"}&set(guest["cart"])
        assert guest["cart"]["item_count"]==0
        print("PASS: scoped rotated links, host separation, guest response redaction")

        catalog=call("GET","/api/group/guest/restaurants",group)
        choices=[]
        for restaurant in catalog["restaurants"]:
            menu=call("GET",f"/api/group/guest/restaurants/{restaurant['id']}/menu",group)
            choices=[dish for dish in menu["dishes"] if dish["price"]<=400 and dish["veg_type"]=="veg" and "peanut" not in dish["allergens"]]
            if choices:
                break
        assert choices,"No matching seeded dish."
        dish=choices[0]
        body={"dish_id":dish["id"],"quantity":1,"expected_version":guest["cart"]["version"]}
        added=call("POST","/api/group/guest/items",group,body)
        assert added["item_count"]==1 and snapshot()["cart"]["item_count"]==1
        assert snapshot(b)["cart"]["item_count"]==0
        assert snapshot()["cart"]["cart_id"]==original["cart"]["cart_id"]
        call("POST","/api/group/guest/items",group,body,status=409)
        call("POST","/api/ui/checkout/preview",group,{"expected_version":added["version"]},401)
        print("PASS: guest adds to host cart, version conflict, no guest checkout")

        preview=call("POST","/api/ui/checkout/preview",a,{"expected_version":added["version"]})
        next_cart=call("POST","/api/group/guest/items",group,{**body,"expected_version":added["version"]})
        assert next_cart["item_count"]==2
        call("POST","/api/ui/checkout/confirm",a,{"confirmation_id":preview["confirmation_id"],"expected_version":added["version"]},409)
        assert not snapshot()["orders"]
        print("PASS: concurrent group add invalidates host approval")

        preview=call("POST","/api/ui/checkout/preview",a,{"expected_version":next_cart["version"]})
        order=call("POST","/api/ui/checkout/confirm",a,{"confirmation_id":preview["confirmation_id"],"expected_version":next_cart["version"]})
        assert order["payment_mode"]=="SIMULATED" and order["total"]<=1500
        call("GET","/api/group/guest",group,status=404)
        assert not call("GET","/api/group/host",a)["active"]
        print("PASS: host-only placement and automatic group closure after order")

        new=invite()
        call("DELETE","/api/group/host",a)
        call("GET","/api/group/guest",new,status=404)
        new=invite();cart=snapshot()["cart"]
        call("PUT","/api/ui/profile",a,{"city":"Delhi","diet":"veg","allergens":[],"default_budget":1400,
             "address":"Simulated bonus address","expected_version":cart["version"],"clear_cart":False})
        call("GET","/api/group/guest",new,status=404)
        print("PASS: explicit revocation and preference-change invalidation")
        print("\nALL PHASE 8.2 LIVE BONUS CHECKS PASSED")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--base-url",default="http://127.0.0.1:8000")
    main(parser.parse_args().base_url.rstrip("/"))
