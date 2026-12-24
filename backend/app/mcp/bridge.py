"""Adapter from typed MCP calls to the existing Phase 5 service layer."""
from collections import defaultdict

from fastapi import HTTPException

from app.core.database import SessionLocal
from app.core.security import decode_access_token
from app.models import User
from app.schemas.guardrails import OrderConstraints
from app.services import commerce_service as service


KNOWN_ALLERGENS = {"gluten", "tree_nut", "soy", "egg", "peanut", "dairy", "shellfish"}


def normalized_allergens(values):
    result = service.normalize_allergens(values)
    if not result <= KNOWN_ALLERGENS:
        raise HTTPException(422, "Unsupported allergen. Dataset supports gluten, tree_nut, soy, egg, peanut, dairy and shellfish.")
    return sorted(result)


def diet_alias(value):
    return "egg" if value == "eggetarian" else value


def active_user(db, token):
    user_id = decode_access_token(token)
    user = db.get(User, user_id) if user_id is not None else None
    if user is None or not user.is_active:
        raise HTTPException(401, "Invalid or expired bearer token.")
    return user


def authenticate(token):
    # Each transport request, including initialize and list_tools, is authenticated.
    with SessionLocal() as db:
        try:
            active_user(db, token)
            return True
        except HTTPException:
            return False


def search_filters(params):
    return {
        "diet": diet_alias(params["diet"]),
        "exclude_allergens": normalized_allergens(params["exclude_allergens"]),
        "max_price": params["max_price"],
        "max_spice": params["max_spice"],
        "max_eta_minutes": params["max_eta_minutes"],
    }


def check_city(user, city=None):
    if not user.city:
        raise HTTPException(422, "Set your delivery city first.")
    if city and city.casefold() != user.city.casefold():
        raise HTTPException(422, "Search city must match your delivery city.")


def search_restaurants(db, user, params):
    check_city(user, params["city"])
    records = service.search_restaurants(
        db, user, city=user.city, cuisine=params["cuisine"],
        min_rating=params["min_rating"], open_only=params["open_only"],
        limit=3000, offset=0,
    )
    dishes = service.search_dishes(
        db, user, city=user.city, cuisine=params["cuisine"],
        **search_filters(params), query=params["dish_query"], limit=3000, offset=0,
    )
    grouped = defaultdict(list)
    for dish in dishes:
        grouped[dish["restaurant_id"]].append(dish)
    query = (params["query"] or "").casefold()
    if not params["open_only"]:
        # Closed restaurants may appear in the catalog without eligible dishes.
        # They cannot be added to a cart by Phase 5.
        require_matches = any([
            params["dish_query"], params["diet"] != "any",
            params["exclude_allergens"], params["max_price"] is not None,
            params["max_spice"] != 5, params["max_eta_minutes"] is not None,
        ])
    else:
        require_matches = True
    result = []
    for restaurant in records:
        matches = grouped[restaurant["id"]]
        if query and query not in restaurant["name"].casefold() and query not in restaurant["cuisine"].casefold():
            matches = [dish for dish in matches if query in dish["name"].casefold()]
            if not matches:
                continue
        if not matches and require_matches:
            continue
        result.append({**restaurant, "matching_dishes": matches[:3]})
    offset, limit = params["offset"], params["limit"]
    return {"restaurants": result[offset:offset + limit], "count": len(result), "limit": limit, "offset": offset}


def get_menu(db, user, params):
    check_city(user)
    restaurant = service.get_restaurant(db, params["restaurant_id"])
    check_city(user, restaurant["city"])
    offset, limit = params["offset"], params["limit"]
    dishes = service.search_dishes(
        db, user, restaurant_id=params["restaurant_id"],
        query=params["query"], min_rating=params["min_rating"],
        **search_filters(params), limit=3000, offset=0,
    )
    return {
        "restaurant": restaurant, "dishes": dishes[offset:offset + limit],
        "count": len(dishes), "limit": limit, "offset": offset,
    }


def smaller(old, new):
    if old is None:
        return new
    if new is None:
        return old
    return min(old, new)


def merge_diet(old, new):
    new = diet_alias(new)
    if new == "any" or old == new:
        return old
    if old == "any":
        return new
    if {old, new} == {"veg", "jain"}:
        return "jain"
    raise HTTPException(422, "Conflicting order diets. Existing restrictions were not changed.")


def set_order_constraints(db, user, params):
    # Hold the same per-user/cart lock while reading and merging preferences.
    cart = service.get_locked_cart(db, user)
    old = service.get_requested_constraints(cart)
    allergens = normalized_allergens(params["exclude_allergens"])
    merged = {
        "diet": merge_diet(old.diet, params["diet"]),
        "exclude_allergens": sorted(set(old.exclude_allergens) | set(allergens)),
        "budget": smaller(old.budget, params["budget"]),
        "max_spice": smaller(old.max_spice, params["max_spice"]),
        "max_eta_minutes": smaller(old.max_eta_minutes, params["max_eta_minutes"]),
    }
    try:
        constraints = OrderConstraints.model_validate(merged)
    except ValueError:
        raise HTTPException(422, "Invalid order constraints.") from None
    return service.set_constraints(db, user, constraints)


def execute(token, name, params):
    # A new SQLAlchemy session for each tool, never global mutable user state.
    with SessionLocal() as db:
        try:
            user = active_user(db, token)
            if name == "search_restaurants":
                return search_restaurants(db, user, params)
            if name == "get_menu":
                return get_menu(db, user, params)
            if name == "set_order_constraints":
                return set_order_constraints(db, user, params)
            functions = {
                "add_to_cart": service.add_cart_item,
                "view_cart": service.view_cart,
                "preview_order": service.preview_order,
                "place_order": service.place_order,
                "track_order": service.track_order,
                "cancel_order": service.cancel_order,
                "update_cart_item": service.update_cart_item,
                "remove_cart_item": service.remove_cart_item,
                "clear_cart": service.clear_cart,
            }
            if name not in functions:
                raise HTTPException(404, "Tool not found.")
            return functions[name](db, user, **params)
        except Exception:
            db.rollback()
            raise
