
from datetime import timedelta
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.core.config import settings
from app.core.database import Base, get_db

from app.models import (
    Restaurant,
    Dish,
    Order,
    OrderPreview,
)

from app.services.delivery_service import (
    haversine_distance,
    calculate_delivery,
)

from app.services.commerce_service import utcnow


@pytest.fixture(scope="module")
def commerce_engine():
    url = make_url(settings.DATABASE_URL).set(
        database="twiggy_genie_test"
    )

    engine = create_engine(url)

    assert engine.url.database == "twiggy_genie_test"

    Base.metadata.create_all(engine)

    yield engine

    engine.dispose()


@pytest.fixture
def env(commerce_engine):
    connection = commerce_engine.connect()
    transaction = connection.begin()

    TestSession = sessionmaker(
        bind=connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
        autoflush=False,
    )

    suffix = uuid4().hex[:6]

    restaurant_id = "R" + suffix
    second_id = "S" + suffix
    closed_id = "C" + suffix

    veg_id = "V" + suffix
    nonveg_id = "N" + suffix
    allergy_id = "A" + suffix
    jain_id = "J" + suffix
    other_id = "O" + suffix
    closed_dish_id = "X" + suffix

    with TestSession() as db:
        for rid, is_open in [
            (restaurant_id, True),
            (second_id, True),
            (closed_id, False),
        ]:
            db.add(
                Restaurant(
                    id=rid,
                    name=f"Test Restaurant {rid}",
                    city="Delhi",
                    cuisine="North Indian",
                    description="Test restaurant",
                    lat=28.6315,
                    lng=77.2167,
                    rating=4.5,
                    open_hours="09:00-23:00",
                    is_open=is_open,
                    price_band=2,
                )
            )

        db.flush()

        records = [
            (veg_id, restaurant_id, "veg", False, []),
            (nonveg_id, restaurant_id, "nonveg", False, []),
            (allergy_id, restaurant_id, "veg", False, ["peanut"]),
            (jain_id, restaurant_id, "veg", True, []),
            (other_id, second_id, "veg", True, []),
            (closed_dish_id, closed_id, "veg", True, []),
        ]

        for did, rid, veg_type, jain, allergens in records:
            db.add(
                Dish(
                    id=did,
                    restaurant_id=rid,
                    name=f"Test Dish {did}",
                    veg_type=veg_type,
                    jain_friendly=jain,
                    spice_level=1,
                    allergens=allergens,
                    price=200,
                    prep_minutes=10,
                    rating=4.5,
                )
            )

        db.commit()

    def override_db():
        with TestSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db

    try:
        with TestClient(app) as client:
            yield {
                "client": client,
                "session": TestSession,
                "restaurant": restaurant_id,
                "veg": veg_id,
                "nonveg": nonveg_id,
                "allergy": allergy_id,
                "jain": jain_id,
                "other": other_id,
                "closed": closed_dish_id,
            }

    finally:
        app.dependency_overrides.pop(get_db, None)
        transaction.rollback()
        connection.close()


def register(env, **changes):
    data = {
        "name": "Commerce Test User",
        "email": f"{uuid4().hex}@example.com",
        "password": "TestPassword@123",
        "city": "Delhi",
        "address": "Test delivery address",
        "lat": 28.6315,
        "lng": 77.2167,
        "diet": "veg",
        "allergens": ["peanut"],
        "default_budget": 1000,
    }

    data.update(changes)

    response = env["client"].post(
        "/api/auth/register",
        json=data,
    )

    assert response.status_code == 201

    return {
        "Authorization": (
            "Bearer "
            + response.json()["access_token"]
        )
    }


def add(env, headers, dish=None, quantity=1):
    return env["client"].post(
        "/api/cart/items",
        headers=headers,
        json={
            "dish_id": dish or env["veg"],
            "quantity": quantity,
        },
    )


def preview(env, headers, **changes):
    return env["client"].post(
        "/api/orders/preview",
        headers=headers,
        json=changes,
    )


def place(env, headers, confirmation_id, confirmed=True):
    return env["client"].post(
        "/api/orders",
        headers=headers,
        json={
            "confirmation_id": confirmation_id,
            "confirmed": confirmed,
        },
    )


def create_order(env, headers):
    assert add(env, headers).status_code == 200

    response = preview(env, headers)
    assert response.status_code == 200

    result = place(
        env,
        headers,
        response.json()["confirmation_id"],
    )

    assert result.status_code == 201

    return result.json()


def test_haversine_same_location():
    assert haversine_distance(
        28.6, 77.2, 28.6, 77.2
    ) == 0


def test_delivery_calculation():
    result = calculate_delivery(
        28.6, 77.2, 28.6, 77.2, 10
    )

    assert result["eta_minutes"] == 15
    assert result["delivery_fee"] == 30


def test_unauthorized_cart(env):
    assert env["client"].get(
        "/api/cart"
    ).status_code == 401


def test_restaurant_search(env):
    headers = register(env)

    response = env["client"].get(
        "/api/restaurants?city=Delhi",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()

    assert all(
        r["city"] == "Delhi" and r["is_open"]
        for r in response.json()
    )


def test_diet_and_allergen_search(env):
    headers = register(env)

    response = env["client"].get(
        f"/api/restaurants/{env['restaurant']}/menu",
        headers=headers,
    )

    assert response.status_code == 200

    ids = {d["id"] for d in response.json()}

    assert env["veg"] in ids
    assert env["nonveg"] not in ids
    assert env["allergy"] not in ids


def test_empty_cart(env):
    headers = register(env)

    response = env["client"].get(
        "/api/cart", headers=headers
    )

    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_add_item(env):
    headers = register(env)

    response = add(env, headers)

    assert response.status_code == 200
    assert response.json()["total"] == 230


def test_add_duplicate_item(env):
    headers = register(env)

    assert add(env, headers).status_code == 200

    response = add(env, headers)

    assert response.status_code == 200
    assert response.json()["item_count"] == 2
    assert response.json()["total"] == 430


def test_reject_nonveg(env):
    headers = register(env)

    assert add(
        env, headers, env["nonveg"]
    ).status_code == 422


def test_reject_allergen(env):
    headers = register(env)

    assert add(
        env, headers, env["allergy"]
    ).status_code == 422


def test_jain_guardrail(env):
    headers = register(env, diet="jain")

    assert add(
        env, headers, env["veg"]
    ).status_code == 422

    assert add(
        env, headers, env["jain"]
    ).status_code == 200


def test_closed_restaurant(env):
    headers = register(env)

    assert add(
        env, headers, env["closed"]
    ).status_code == 409


def test_budget_guardrail(env):
    headers = register(env, default_budget=300)

    assert add(
        env, headers, quantity=2
    ).status_code == 422

    response = env["client"].get(
        "/api/cart", headers=headers
    )

    assert response.json()["items"] == []


def test_hard_budget_limit(env):
    headers = register(env, default_budget=2000)

    assert add(
        env, headers, quantity=10
    ).status_code == 422


def test_mixed_restaurant(env):
    headers = register(env)

    assert add(env, headers).status_code == 200

    assert add(
        env, headers, env["other"]
    ).status_code == 409


def test_invalid_quantity(env):
    headers = register(env)

    assert add(
        env, headers, quantity=0
    ).status_code == 422


def test_update_quantity(env):
    headers = register(env)

    item = add(env, headers).json()["items"][0]

    response = env["client"].patch(
        f"/api/cart/items/{item['id']}",
        headers=headers,
        json={"quantity": 2},
    )

    assert response.status_code == 200
    assert response.json()["total"] == 430


def test_remove_item(env):
    headers = register(env)

    item = add(env, headers).json()["items"][0]

    response = env["client"].delete(
        f"/api/cart/items/{item['id']}",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_clear_cart(env):
    headers = register(env)

    add(env, headers)

    response = env["client"].delete(
        "/api/cart", headers=headers
    )

    assert response.status_code == 200
    assert response.json()["items"] == []


def test_cart_isolation(env):
    first = register(env)
    second = register(env)

    item = add(env, first).json()["items"][0]

    response = env["client"].delete(
        f"/api/cart/items/{item['id']}",
        headers=second,
    )

    assert response.status_code == 404


def test_empty_preview(env):
    headers = register(env)

    assert preview(
        env, headers
    ).status_code == 422


def test_order_preview(env):
    headers = register(env)

    add(env, headers)

    response = preview(env, headers)

    assert response.status_code == 200
    assert response.json()["requires_confirmation"]
    assert response.json()["total"] == 230
    assert "confirmation_id" in response.json()


def test_preview_budget(env):
    headers = register(env)

    add(env, headers)

    assert preview(
        env, headers, budget=100
    ).status_code == 422


def test_preview_eta(env):
    headers = register(env)

    add(env, headers)

    assert preview(
        env, headers, max_eta_minutes=5
    ).status_code == 422


def test_place_order(env):
    headers = register(env)

    order = create_order(env, headers)

    assert order["total"] == 230
    assert order["status"] == "PLACED"

    cart = env["client"].get(
        "/api/cart", headers=headers
    ).json()

    assert cart["items"] == []


def test_confirmation_required(env):
    headers = register(env)

    add(env, headers)

    cid = preview(
        env, headers
    ).json()["confirmation_id"]

    assert place(
        env, headers, cid, confirmed=False
    ).status_code == 422


def test_duplicate_confirmation(env):
    headers = register(env)

    add(env, headers)

    cid = preview(
        env, headers
    ).json()["confirmation_id"]

    assert place(
        env, headers, cid
    ).status_code == 201

    assert place(
        env, headers, cid
    ).status_code == 409


def test_stale_confirmation(env):
    headers = register(env)

    add(env, headers)

    cid = preview(
        env, headers
    ).json()["confirmation_id"]

    add(env, headers)

    assert place(
        env, headers, cid
    ).status_code == 409


def test_expired_confirmation(env):
    from uuid import UUID

    headers = register(env)

    add(env, headers)

    cid = preview(
        env, headers
    ).json()["confirmation_id"]

    with env["session"]() as db:
        record = db.get(OrderPreview, UUID(cid))
        record.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()

    assert place(
        env, headers, cid
    ).status_code == 409


def test_confirmation_isolation(env):
    first = register(env)
    second = register(env)

    add(env, first)

    cid = preview(
        env, first
    ).json()["confirmation_id"]

    assert place(
        env, second, cid
    ).status_code == 404


def test_track_order(env):
    headers = register(env)

    order = create_order(env, headers)

    response = env["client"].get(
        f"/api/orders/{order['order_id']}",
        headers=headers,
    )

    assert response.status_code == 200


def test_order_isolation(env):
    first = register(env)
    second = register(env)

    order = create_order(env, first)

    response = env["client"].get(
        f"/api/orders/{order['order_id']}",
        headers=second,
    )

    assert response.status_code == 404


def test_cancel_order(env):
    headers = register(env)

    order = create_order(env, headers)

    response = env["client"].post(
        f"/api/orders/{order['order_id']}/cancel",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"


def test_late_cancellation(env):
    from uuid import UUID

    headers = register(env)

    order = create_order(env, headers)

    with env["session"]() as db:
        record = db.get(
            Order, UUID(order["order_id"])
        )

        record.created_at = utcnow() - timedelta(
            minutes=2
        )

        db.commit()

    response = env["client"].post(
        f"/api/orders/{order['order_id']}/cancel",
        headers=headers,
    )

    assert response.status_code == 409


def test_order_history(env):
    headers = register(env)

    create_order(env, headers)

    response = env["client"].get(
        "/api/orders", headers=headers
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
