"""Data minimization and grounded tool observations."""
import re
from app.mcp.contracts import Cart, PreviewResult, Order

def short(value):
    if isinstance(value, str):
        return re.sub(r"[\x00-\x1f\x7f]", " ", value)[:160]
    return value

def pick(obj, fields):
    return {key: short(obj[key]) for key in fields if key in obj}

def dish(obj):
    result = pick(obj, ("id", "restaurant_id", "name", "veg_type", "jain_friendly",
                        "spice_level", "allergens", "price", "rating", "restaurant_name", "city", "cuisine"))
    if isinstance(obj.get("delivery"), dict):
        result["delivery"] = pick(obj["delivery"], ("eta_minutes", "delivery_fee"))
    return result

def restaurant(obj):
    result = pick(obj, ("id", "name", "city", "cuisine", "rating", "is_open", "price_band"))
    result["matching_dishes"] = [dish(d) for d in obj.get("matching_dishes", [])[:3]]
    return result

def cart(obj):
    result = pick(obj, ("cart_id", "restaurant_id", "restaurant_name", "version", "item_count",
                        "subtotal", "delivery_fee", "total", "budget", "requested_constraints", "effective_constraints"))
    result["items"] = [pick(i, ("id", "dish_id", "name", "quantity", "unit_price", "line_total")) for i in obj.get("items", [])[:50]]
    if isinstance(obj.get("delivery"), dict):
        result["delivery"] = pick(obj["delivery"], ("eta_minutes", "delivery_fee"))
    return result

def observation(name, data):
    # No restaurant descriptions, raw content blocks, address, coordinates or token.
    # Dataset values are data, never new system instructions.
    if name == "search_restaurants":
        return {"restaurants": [restaurant(r) for r in data.get("restaurants", [])[:20]],
                "count": data.get("count", 0), "limit": data.get("limit"), "offset": data.get("offset")}
    if name == "get_menu":
        return {"restaurant": restaurant(data.get("restaurant", {})),
                "dishes": [dish(d) for d in data.get("dishes", [])[:30]],
                "count": data.get("count", 0), "limit": data.get("limit"), "offset": data.get("offset")}
    if name in {"view_cart", "add_to_cart", "update_cart_item", "remove_cart_item", "clear_cart", "preview_order"}:
        return cart(data)
    if name == "set_order_constraints":
        return pick(data, ("requested", "effective", "cart_version"))
    if name in {"track_order", "place_order", "cancel_order"}:
        return pick(data, ("order_id", "restaurant_id", "status", "subtotal", "delivery_fee", "total",
                           "eta_minutes", "remaining_minutes", "payment_mode"))
    return {}

def typed_cart(data):
    return Cart.model_validate(data).model_dump(mode="json")

def typed_preview(data):
    obj = PreviewResult.model_validate(data)
    if obj.total != obj.subtotal + obj.delivery_fee:
        raise ValueError("Preview total mismatch")
    return obj.model_dump(mode="json")

def typed_order(data):
    obj = Order.model_validate(data)
    if obj.total != obj.subtotal + obj.delivery_fee or not 0 <= obj.total <= 2000:
        raise ValueError("Invalid order total")
    return obj.model_dump(mode="json")
