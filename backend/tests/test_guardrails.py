
from types import SimpleNamespace

import pytest

from fastapi import HTTPException

from app.schemas.guardrails import (
    OrderConstraints,
)

from app.services.guardrail_service import (
    resolve_constraints,
    validate_dish_constraints,
    validate_total,
    validate_eta,
)

from test_commerce import (
    commerce_engine,
    env,
    register,
    add,
    preview,
    place,
)


def sample_user(**changes):
    data = {
        "id": "test-user",
        "diet": "veg",
        "allergens": ["peanut"],
        "default_budget": 1000,
    }

    data.update(changes)

    return SimpleNamespace(**data)


def sample_dish(**changes):
    data = {
        "name": "Test Dish",
        "veg_type": "veg",
        "jain_friendly": False,
        "allergens": [],
        "spice_level": 1,
        "price": 200,
    }

    data.update(changes)

    return SimpleNamespace(**data)


def set_constraints(env, headers, **data):
    return env["client"].put(
        "/api/cart/constraints",
        headers=headers,
        json=data,
    )


# ==========================================
# UNIT TESTS
# ==========================================

def test_profile_budget_cannot_be_increased():
    user = sample_user(
        default_budget=500
    )

    effective = resolve_constraints(
        user,
        OrderConstraints(budget=1500),
    )

    assert effective["budget"] == 500


def test_system_hard_budget():
    user = sample_user(
        default_budget=5000
    )

    effective = resolve_constraints(
        user,
        OrderConstraints(),
    )

    assert effective["budget"] == 2000


def test_allergen_union():
    user = sample_user()

    effective = resolve_constraints(
        user,
        OrderConstraints(
            exclude_allergens=["dairy"]
        ),
    )

    assert set(
        effective["exclude_allergens"]
    ) == {"peanut", "dairy"}


def test_allergen_alias():
    constraints = OrderConstraints(
        exclude_allergens=["peanuts"]
    )

    assert constraints.exclude_allergens == [
        "peanut"
    ]


def test_conflicting_diet():
    user = sample_user(diet="veg")

    with pytest.raises(HTTPException):
        resolve_constraints(
            user,
            OrderConstraints(diet="nonveg"),
        )


def test_jain_is_stricter_than_veg():
    user = sample_user(diet="veg")

    effective = resolve_constraints(
        user,
        OrderConstraints(diet="jain"),
    )

    assert effective["jain_required"]
    assert effective["allowed_veg_types"] == [
        "veg"
    ]


def test_request_allergen_rejection():
    user = sample_user()

    effective = resolve_constraints(
        user,
        OrderConstraints(
            exclude_allergens=["dairy"]
        ),
    )

    dish = sample_dish(
        allergens=["dairy"]
    )

    with pytest.raises(HTTPException):
        validate_dish_constraints(
            dish, user, effective
        )


def test_spice_rejection():
    user = sample_user()

    effective = resolve_constraints(
        user,
        OrderConstraints(max_spice=1),
    )

    dish = sample_dish(
        spice_level=4
    )

    with pytest.raises(HTTPException):
        validate_dish_constraints(
            dish, user, effective
        )


def test_egg_allergen_inference():
    user = sample_user(
        diet="any",
        allergens=["egg"],
    )

    effective = resolve_constraints(
        user,
        OrderConstraints(),
    )

    dish = sample_dish(
        veg_type="egg",
        allergens=[],
    )

    with pytest.raises(HTTPException):
        validate_dish_constraints(
            dish, user, effective
        )


def test_budget_rejection():
    user = sample_user()

    effective = resolve_constraints(
        user,
        OrderConstraints(budget=300),
    )

    with pytest.raises(HTTPException):
        validate_total(
            301, user, effective
        )


def test_eta_rejection():
    user = sample_user()

    effective = resolve_constraints(
        user,
        OrderConstraints(
            max_eta_minutes=30
        ),
    )

    with pytest.raises(HTTPException):
        validate_eta(
            {"eta_minutes": 31},
            user,
            effective,
        )


def test_eta_missing_coordinates():
    user = sample_user()

    effective = resolve_constraints(
        user,
        OrderConstraints(
            max_eta_minutes=30
        ),
    )

    with pytest.raises(HTTPException):
        validate_eta(
            None, user, effective
        )


# ==========================================
# API INTEGRATION TESTS
# ==========================================

def test_constraints_require_auth(env):
    response = env["client"].get(
        "/api/cart/constraints"
    )

    assert response.status_code == 401


def test_set_constraints(env):
    headers = register(env)

    response = set_constraints(
        env,
        headers,
        budget=300,
        max_spice=2,
    )

    assert response.status_code == 200

    assert (
        response.json()["effective"]["budget"]
        == 300
    )


def test_constraints_persist(env):
    headers = register(env)

    response = set_constraints(
        env,
        headers,
        budget=300,
    )

    assert response.status_code == 200

    response = env["client"].get(
        "/api/cart/constraints",
        headers=headers,
    )

    assert (
        response.json()["requested"]["budget"]
        == 300
    )


def test_request_budget_enforced(env):
    headers = register(env)

    assert set_constraints(
        env,
        headers,
        budget=300,
    ).status_code == 200

    response = add(
        env, headers, quantity=2
    )

    assert response.status_code == 422


def test_request_spice_enforced(env):
    headers = register(env)

    assert set_constraints(
        env,
        headers,
        max_spice=0,
    ).status_code == 200

    assert add(
        env, headers
    ).status_code == 422


def test_request_eta_enforced(env):
    headers = register(env)

    assert set_constraints(
        env,
        headers,
        max_eta_minutes=5,
    ).status_code == 200

    assert add(
        env, headers
    ).status_code == 422


def test_request_allergen_enforced(env):
    headers = register(
        env, allergens=[]
    )

    assert set_constraints(
        env,
        headers,
        exclude_allergens=["peanut"],
    ).status_code == 200

    assert add(
        env,
        headers,
        env["allergy"],
    ).status_code == 422


def test_request_jain_enforced(env):
    headers = register(env)

    assert set_constraints(
        env,
        headers,
        diet="jain",
    ).status_code == 200

    assert add(
        env,
        headers,
        env["veg"],
    ).status_code == 422

    assert add(
        env,
        headers,
        env["jain"],
    ).status_code == 200


def test_unknown_constraint_field(env):
    headers = register(env)

    response = set_constraints(
        env,
        headers,
        ignore_allergens=True,
    )

    assert response.status_code == 422


def test_invalid_allergen(env):
    headers = register(env)

    response = set_constraints(
        env,
        headers,
        exclude_allergens=[
            "unknown_allergen"
        ],
    )

    assert response.status_code == 422


def test_invalid_budget(env):
    headers = register(env)

    assert set_constraints(
        env,
        headers,
        budget=5000,
    ).status_code == 422


def test_hallucinated_dish(env):
    headers = register(env)

    assert add(
        env,
        headers,
        "FAKE123",
    ).status_code == 404


def test_fake_price_rejected(env):
    headers = register(env)

    response = env["client"].post(
        "/api/cart/items",
        headers=headers,
        json={
            "dish_id": env["veg"],
            "quantity": 1,
            "price": 1,
        },
    )

    assert response.status_code == 422


def test_constraint_isolation(env):
    first = register(env)
    second = register(env)

    assert set_constraints(
        env,
        first,
        budget=300,
    ).status_code == 200

    response = env["client"].get(
        "/api/cart/constraints",
        headers=second,
    )

    assert (
        response.json()["effective"]["budget"]
        == 1000
    )


def test_constraint_change_invalidates_preview(env):
    headers = register(env)

    assert add(
        env, headers
    ).status_code == 200

    cid = preview(
        env, headers
    ).json()["confirmation_id"]

    assert set_constraints(
        env,
        headers,
        budget=500,
    ).status_code == 200

    assert place(
        env,
        headers,
        cid,
    ).status_code == 409


def test_reject_string_confirmation(env):
    headers = register(env)

    assert add(
        env, headers
    ).status_code == 200

    cid = preview(
        env, headers
    ).json()["confirmation_id"]

    assert place(
        env,
        headers,
        cid,
        confirmed="true",
    ).status_code == 422


def test_reset_preserves_profile_allergies(env):
    headers = register(env)

    assert set_constraints(
        env,
        headers,
        exclude_allergens=["dairy"],
    ).status_code == 200

    response = env["client"].delete(
        "/api/cart/constraints",
        headers=headers,
    )

    assert response.status_code == 200

    assert (
        response.json()["effective"]
        ["exclude_allergens"]
        == ["peanut"]
    )


def test_incompatible_constraint_update(env):
    headers = register(env)

    assert add(
        env, headers
    ).status_code == 200

    response = set_constraints(
        env,
        headers,
        budget=100,
    )

    assert response.status_code == 422

    response = env["client"].get(
        "/api/cart/constraints",
        headers=headers,
    )

    assert (
        response.json()["effective"]["budget"]
        == 1000
    )


def test_search_respects_stored_diet(env):
    headers = register(env)

    assert set_constraints(
        env,
        headers,
        diet="jain",
    ).status_code == 200

    response = env["client"].get(
        f"/api/restaurants/"
        f"{env['restaurant']}/menu",
        headers=headers,
    )

    assert response.status_code == 200

    ids = {
        dish["id"]
        for dish in response.json()
    }

    assert env["jain"] in ids
    assert env["veg"] not in ids


def test_preview_cannot_relax_budget(env):
    headers = register(env)

    assert set_constraints(
        env,
        headers,
        budget=300,
    ).status_code == 200

    assert add(
        env, headers
    ).status_code == 200

    response = preview(
        env,
        headers,
        budget=1000,
    )

    assert response.status_code == 200

    assert response.json()["budget"] == 300


def test_constraints_reset_after_order(env):
    headers = register(env)

    assert set_constraints(
        env,
        headers,
        budget=300,
    ).status_code == 200

    assert add(
        env, headers
    ).status_code == 200

    cid = preview(
        env, headers
    ).json()["confirmation_id"]

    assert place(
        env, headers, cid
    ).status_code == 201

    response = env["client"].get(
        "/api/cart/constraints",
        headers=headers,
    )

    assert (
        response.json()["requested"]["budget"]
        is None
    )
