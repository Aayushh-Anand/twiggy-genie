"""Real MCP SDK transport tests, isolated from the database."""
from uuid import uuid4

import unittest
import os
from unittest.mock import patch
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.mcp.server import install_mcp, TOOLS


HEADERS = {
    "Authorization": "Bearer user-a",
    "Accept": "application/json, text/event-stream",
    "MCP-Protocol-Version": "2025-03-26",
}
REQUIRED = {
    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
    "preview_order", "place_order", "track_order", "cancel_order",
}


def setup():
    app = FastAPI()
    calls = []
    def execute(token, name, arguments):
        calls.append((token, name, arguments))
        if name == "search_restaurants":
            return {"restaurants": [], "count": 0, "limit": arguments["limit"], "offset": arguments["offset"]}
        if name == "view_cart":
            return {
                "cart_id": token, "restaurant_id": None, "restaurant_name": None,
                "version": 0, "items": [], "item_count": 0,
                "subtotal": 0, "delivery_fee": 0, "total": 0, "budget": 500,
                "requested_constraints": {"diet": "any", "exclude_allergens": []},
                "effective_constraints": {"allowed_veg_types": ["veg"], "jain_required": False, "exclude_allergens": [], "budget": 500, "max_spice": 5},
                "delivery": None,
            }
        if name == "place_order":
            raise HTTPException(404, "Confirmation not found")
        raise HTTPException(422, "Guardrail rejected")
    install_mcp(app, authenticate=lambda token: token in {"user-a", "user-b"}, execute=execute)
    return app, calls


def rpc(client, method, params=None, headers=None, request_id=1):
    body = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        body["params"] = params
    return client.post("/mcp", headers=HEADERS if headers is None else headers, json=body)


def tool(client, name, arguments, headers=None):
    response = rpc(client, "tools/call", {"name": name, "arguments": arguments}, headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert "result" in body, body
    return body["result"]


class TestMCPTransport(unittest.TestCase):
    def setUp(self):
        patcher = patch.dict(os.environ, {"MCP_ALLOWED_HOSTS": "testserver"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_initialize(self):
        app, _ = setup()
        with TestClient(app) as client:
            response = rpc(client, "initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "pytest", "version": "1"}})
            assert response.status_code == 200
            assert response.json()["result"]["serverInfo"]["name"] == "twiggy-genie"


    def test_authentication(self):
        for authorization in [None, "Basic user-a", "Bearer invalid", "Bearer user-a extra", "Bearer"]:
            with self.subTest(authorization=authorization):
                self.check_authentication(authorization)

    def check_authentication(self, authorization):
        app, calls = setup()
        headers = dict(HEADERS)
        headers.pop("Authorization")
        if authorization is not None:
            headers["Authorization"] = authorization
        with TestClient(app) as client:
            response = rpc(client, "tools/list", headers=headers)
            assert response.status_code == 401
            assert response.headers["www-authenticate"] == "Bearer"
            assert calls == []


    def test_list_tools_and_schemas(self):
        app, _ = setup()
        with TestClient(app) as client:
            response = rpc(client, "tools/list")
            assert response.status_code == 200, response.text
            found = {t["name"]: t for t in response.json()["result"]["tools"]}
            assert REQUIRED <= set(found) == set(TOOLS)
            assert found["place_order"]["inputSchema"]["required"] == ["confirmation_id"]
            assert all("outputSchema" in tool for tool in found.values())
            assert found["add_to_cart"]["inputSchema"]["additionalProperties"] is False


    def test_structured_output(self):
        app, calls = setup()
        with TestClient(app) as client:
            result = tool(client, "search_restaurants", {"limit": 5})
            assert not result["isError"]
            assert result["structuredContent"]["restaurants"] == []
            assert calls[0][0] == "user-a"
            assert calls[0][2]["limit"] == 5


    def test_invalid_add(self):
        for args in [{"dish_id": "D0001", "quantity": 0}, {"dish_id": "D0001", "quantity": 21}, {"dish_id": "D0001", "quantity": "3"}, {"dish_id": "D0001", "user_id": "other"}]:
            with self.subTest(args=args):
                self.check_invalid_add(args)

    def check_invalid_add(self, args):
        app, calls = setup()
        with TestClient(app) as client:
            assert tool(client, "add_to_cart", args)["isError"]
            assert calls == []


    def test_invalid_confirmation(self):
        for args in [{}, {"confirmation_id": "not-a-uuid"}]:
            with self.subTest(args=args):
                self.check_invalid_confirmation(args)

    def check_invalid_confirmation(self, args):
        app, calls = setup()
        with TestClient(app) as client:
            assert tool(client, "place_order", args)["isError"]
            assert calls == []


    def test_service_confirmation_error(self):
        app, calls = setup()
        with TestClient(app) as client:
            result = tool(client, "place_order", {"confirmation_id": str(uuid4())})
            assert result["isError"]
            assert "Confirmation not found" in result["content"][0]["text"]
            assert len(calls) == 1


    def test_guardrail_error(self):
        app, calls = setup()
        with TestClient(app) as client:
            result = tool(client, "add_to_cart", {"dish_id": "D0001"})
            assert result["isError"]
            assert "Guardrail rejected" in result["content"][0]["text"]
            assert len(calls) == 1


    def test_user_identity_and_no_cross_talk(self):
        app, _ = setup()
        with TestClient(app) as client:
            first = tool(client, "view_cart", {})
            second = tool(client, "view_cart", {}, {**HEADERS, "Authorization": "Bearer user-b"})
            assert first["structuredContent"]["cart_id"] == "user-a"
            assert second["structuredContent"]["cart_id"] == "user-b"


    def test_lifespan_restarts(self):
        app, _ = setup()
        for _ in range(2):
            with TestClient(app) as client:
                assert rpc(client, "tools/list").status_code == 200


    def test_origin_rejected(self):
        app, _ = setup()
        with TestClient(app) as client:
            result = rpc(client, "tools/list", headers={**HEADERS, "Origin": "https://evil.example"})
            assert result.status_code == 403
