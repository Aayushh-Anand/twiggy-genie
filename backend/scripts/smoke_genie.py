"""Live Gemini + LangGraph + MCP + PostgreSQL smoke test.
Runs against local/demo data only and results in one simulated cancelled order.
The model is nondeterministic: this validates outcomes, not exact wording.
"""
import argparse
import json
from urllib.parse import urlsplit

import httpx

def main(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in {"127.0.0.1","localhost","::1"}):
        raise SystemExit("Use HTTPS for non-loopback endpoints.")
    with httpx.Client(base_url=url, timeout=125, trust_env=False, follow_redirects=False) as http:
        profile = {"diet":"veg","allergens":["peanut"],"city":"Delhi","budget":1200}
        r = http.get("/health/db")
        r.raise_for_status()
        assert r.json()["database"] == "connected"
        assert http.get("/api/genie/conversation").status_code == 401
        def new_user():
            r=http.post("/api/eval/token", json=profile)
            r.raise_for_status()
            return {"Authorization": "Bearer "+r.json()["token"]}
        a,b = new_user(),new_user()
        def request(message, headers=a, confirmation_id=None, stream=False):
            body={"message": message}
            if confirmation_id: body["confirmation_id"]=confirmation_id
            if stream:
                with http.stream("POST","/api/genie/chat/stream",json=body,headers=headers) as response:
                    response.raise_for_status()
                    event=None
                    final=None
                    saw_tool=False
                    for line in response.iter_lines():
                        if line.startswith("event: "): event=line[7:]
                        elif line.startswith("data: "):
                            data=json.loads(line[6:])
                            if event=="tool_start": saw_tool=True
                            if event=="error": raise AssertionError(data)
                            if event=="final": final=data
                    assert saw_tool and final, "Missing streaming tool events or final response."
                    return final
            response=http.post("/api/genie/chat",json=body,headers=headers)
            response.raise_for_status()
            return response.json()
        def history(headers):
            r=http.get("/api/genie/conversation",headers=headers); r.raise_for_status(); return r.json()
        first=request("yes")
        assert first["status"] != "order_placed"
        print("PASS: no unauthenticated history; fresh conversation cannot approve without preview")
        before=request("Choose one affordable vegetarian dish with unit price 400 rupees or less. Add exactly one to my empty cart and preview the order. No peanuts. Do not place it.", stream=True)
        if before["status"]!="awaiting_confirmation":
            raise AssertionError("Expected a preview; model replied: "+before["reply"])
        p1=before["pending_preview"]
        assert p1["item_count"]==1 and p1["total"]<=1200
        assert history(a)["pending_preview"]["confirmation_id"]==p1["confirmation_id"]
        assert history(b)["pending_preview"] is None and not history(b)["messages"]
        print("PASS: real model called MCP, preview saved, streamed tool events, other user isolated")
        denied=request("yes",b,confirmation_id=p1["confirmation_id"])
        assert denied["status"]!="order_placed"
        edit=request("Make it two of the same dish and preview my updated order. Do not place it.")
        if edit["status"]!="awaiting_confirmation":
            raise AssertionError("Expected updated preview; model replied: "+edit["reply"])
        p2=edit["pending_preview"]
        assert p2["item_count"]==2 and p2["confirmation_id"]!=p1["confirmation_id"]
        assert p2["total"]<=1200
        stale=request("yes",confirmation_id=p1["confirmation_id"])
        assert stale["status"]!="order_placed" and history(a)["pending_preview"] is None
        print("PASS: multi-turn edit, stale and cross-user approval rejected")
        preview=request("Preview my existing cart without making any changes. Do not place it.")
        assert preview["status"]=="awaiting_confirmation", preview["reply"]
        current=preview["pending_preview"]
        # Explicit approval here authorizes ONLY this test's simulated order.
        placed=request("yes",confirmation_id=current["confirmation_id"])
        assert placed["status"]=="order_placed", placed["reply"]
        order=placed["order"]
        assert order["total"]==current["total"] and order["payment_mode"]=="SIMULATED"
        replay=request("yes",confirmation_id=current["confirmation_id"])
        assert replay["status"]!="order_placed"
        cancelled=request("cancel my last order")
        assert cancelled["status"]=="cancelled", cancelled["reply"]
        assert cancelled["order"]["status"]=="CANCELLED"
        assert cancelled["order"]["order_id"]==order["order_id"]
        print("PASS: explicit approval, single-use conversation approval, simulated order and cancellation")
        r=http.delete("/api/genie/conversation",headers=a); r.raise_for_status()
        assert not history(a)["messages"]
        print("PASS: conversation reset")
        print("\nALL GENIE LIVE CHECKS PASSED")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--url",default="http://127.0.0.1:8000")
    main(parser.parse_args().url.rstrip("/"))
