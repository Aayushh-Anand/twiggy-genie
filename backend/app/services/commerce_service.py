from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session


from app.schemas.guardrails import OrderConstraints

from app.services.guardrail_service import (
    resolve_constraints,
    validate_dish_constraints,
    validate_total,
    validate_eta,
)

from app.core.audit import audit_event


from app.models import (
    User,
    Restaurant,
    Dish,
    Cart,
    CartItem,
    OrderPreview,
    Order,
    OrderItem,
)

from app.schemas.commerce import (
    RestaurantResponse,
    DishResponse,
)

from app.services.delivery_service import (
    calculate_delivery,
    DELIVERY_FEE,
)


MAX_ORDER_VALUE = 2000
PREVIEW_EXPIRY_MINUTES = 5

ALLERGEN_ALIASES = {
    "peanuts": "peanut",
    "tree nuts": "tree_nut",
    "tree nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "eggs": "egg",
}


def utcnow():
    return datetime.now(timezone.utc)


def fail(message, status=400):
    raise HTTPException(
        status_code=status,
        detail=message,
    )


# ==========================================
# DIET AND ALLERGEN GUARDRAILS
# ==========================================

def normalize_allergens(values):
    result = set()

    for value in values or []:
        value = value.strip().lower()
        result.add(
            ALLERGEN_ALIASES.get(value, value)
        )

    return result


def matches_diet(dish, diet):
    if diet == "any":
        return True

    if diet == "jain":
        return (
            dish.veg_type == "veg"
            and dish.jain_friendly
        )

    return dish.veg_type == diet


def dish_allergens(dish):
    values = normalize_allergens(dish.allergens)

    if dish.veg_type == "egg":
        values.add("egg")

    return values


def dish_allowed(
    dish,
    user,
    requested_diet="any",
    excluded_allergens=None,
):
    if not matches_diet(dish, user.diet):
        return False

    if not matches_diet(dish, requested_diet):
        return False

    excluded = (
        normalize_allergens(user.allergens)
        | normalize_allergens(excluded_allergens)
    )

    return not bool(
        excluded & dish_allergens(dish)
    )


def validate_dish(dish, user):
    if not matches_diet(dish, user.diet):
        fail(
            f"{dish.name} conflicts with "
            "your dietary preference.",
            422,
        )

    conflicts = (
        normalize_allergens(user.allergens)
        & dish_allergens(dish)
    )

    if conflicts:
        fail(
            "Allergen conflict: "
            + ", ".join(sorted(conflicts)),
            422,
        )


def validate_restaurant(restaurant, user):
    if restaurant is None:
        fail("Restaurant not found", 404)

    if not restaurant.is_open:
        fail("Restaurant is currently closed", 409)

    if not user.city:
        fail("Set your delivery city first", 422)

    if restaurant.city.casefold() != user.city.casefold():
        fail(
            "Restaurant is outside your delivery city",
            422,
        )


def effective_budget(user, requested_budget=None):
    return min(
        MAX_ORDER_VALUE,
        user.default_budget,
        requested_budget
        if requested_budget is not None
        else MAX_ORDER_VALUE,
    )


def validate_budget(total, user, requested_budget=None):
    budget = effective_budget(
        user, requested_budget
    )

    if total > budget:
        fail(
            f"Order total Rs. {total} exceeds "
            f"the allowed budget of Rs. {budget}.",
            422,
        )


# ==========================================
# RESTAURANT AND MENU SEARCH
# ==========================================

def search_restaurants(
    db,
    user,
    city=None,
    cuisine=None,
    min_rating=0,
    open_only=True,
    query=None,
    limit=30,
    offset=0,
):
    stmt = select(Restaurant)

    city = city or user.city

    if city:
        stmt = stmt.where(
            Restaurant.city.ilike(city)
        )

    if cuisine:
        stmt = stmt.where(
            Restaurant.cuisine.ilike(
                f"%{cuisine}%"
            )
        )

    if query:
        stmt = stmt.where(
            Restaurant.name.ilike(
                f"%{query}%"
            )
        )

    if open_only:
        stmt = stmt.where(
            Restaurant.is_open.is_(True)
        )

    stmt = stmt.where(
        Restaurant.rating >= min_rating
    )

    stmt = (
        stmt.order_by(
            Restaurant.rating.desc(),
            Restaurant.id,
        )
        .offset(offset)
        .limit(limit)
    )

    restaurants = db.scalars(stmt).all()

    return [
        RestaurantResponse.model_validate(r)
        .model_dump()
        for r in restaurants
    ]


def get_restaurant(db, restaurant_id):
    restaurant = db.get(
        Restaurant, restaurant_id
    )

    if not restaurant:
        fail("Restaurant not found", 404)

    return RestaurantResponse.model_validate(
        restaurant
    ).model_dump()


def search_dishes(
    db,
    user,
    restaurant_id=None,
    city=None,
    cuisine=None,
    query=None,
    diet="any",
    max_price=None,
    max_spice=5,
    min_rating=0,
    max_eta_minutes=None,
    exclude_allergens=None,
    limit=30,
    offset=0,
):
    cart = db.scalar(
    select(Cart).where(
        Cart.user_id == user.id
    )
    )

    stored = (
    get_requested_constraints(cart)
    if cart is not None
    else OrderConstraints()
    )

    effective = resolve_constraints(
    user, stored
    )

    max_spice = min(
    max_spice,
    effective["max_spice"],
    )

    exclude_allergens = sorted(
    normalize_allergens(exclude_allergens)
    | set(effective["exclude_allergens"])
    )

    stored_eta = effective["max_eta_minutes"]

    if stored_eta is not None:
        max_eta_minutes = min(
        stored_eta,
        max_eta_minutes
        if max_eta_minutes is not None
        else stored_eta,
    )

    stmt = (
        select(Dish, Restaurant)
        .join(
            Restaurant,
            Dish.restaurant_id == Restaurant.id,
        )
        .where(
            Restaurant.is_open.is_(True),
            Dish.spice_level <= max_spice,
            Dish.rating >= min_rating,
        )
    )

    city = city or user.city

    if city:
        stmt = stmt.where(
            Restaurant.city.ilike(city)
        )

    if restaurant_id:
        stmt = stmt.where(
            Dish.restaurant_id == restaurant_id
        )

    if cuisine:
        stmt = stmt.where(
            Restaurant.cuisine.ilike(
                f"%{cuisine}%"
            )
        )

    if query:
        stmt = stmt.where(
            Dish.name.ilike(f"%{query}%")
        )

    budget = effective["budget"]

    price_limit = max(0, budget - DELIVERY_FEE)

    if max_price is not None:
        price_limit = min(price_limit, max_price)

    stmt = stmt.where(
        Dish.price <= price_limit
    )

    stmt = stmt.order_by(
        Dish.rating.desc(),
        Dish.price.asc(),
        Dish.id,
    )

    results = []

    for dish, restaurant in db.execute(stmt):
        if (
            dish.veg_type
            not in effective["allowed_veg_types"]
            ):
            continue

        if (
            effective["jain_required"]
            and not dish.jain_friendly
            ):
            continue
        
        if not dish_allowed(
            dish,
            user,
            diet,
            exclude_allergens,
        ):
            continue

        delivery = None

        if (
            user.lat is not None
            and user.lng is not None
            and user.city
            and user.city.casefold()
            == restaurant.city.casefold()
        ):
            delivery = calculate_delivery(
                restaurant.lat,
                restaurant.lng,
                user.lat,
                user.lng,
                dish.prep_minutes,
            )

        if max_eta_minutes is not None:
            if (
                delivery is None
                or delivery["eta_minutes"]
                > max_eta_minutes
            ):
                continue

        result = DishResponse.model_validate(
            dish
        ).model_dump()

        result["restaurant_name"] = restaurant.name
        result["city"] = restaurant.city
        result["cuisine"] = restaurant.cuisine
        result["delivery"] = delivery

        results.append(result)

    return results[offset:offset + limit]


def get_requested_constraints(cart):
    return OrderConstraints.model_validate(
        cart.constraints or {}
    )


def get_effective_constraints(cart, user):
    return resolve_constraints(
        user,
        get_requested_constraints(cart),
    )


def view_constraints(db, user):
    cart = get_locked_cart(db, user)

    result = {
        "requested": (
            get_requested_constraints(cart)
            .model_dump()
        ),
        "effective": (
            get_effective_constraints(cart, user)
        ),
        "cart_version": cart.version,
    }

    db.commit()

    return result


def set_constraints(db, user, constraints):
    cart = get_locked_cart(db, user)

    effective = resolve_constraints(
        user, constraints
    )

    cart.constraints = constraints.model_dump()
    cart.version += 1

    db.flush()

    if cart_rows(db, cart):
        validate_cart(db, cart, user)

    result = {
        "requested": cart.constraints,
        "effective": effective,
        "cart_version": cart.version,
    }

    db.commit()

    audit_event(
        "constraints_updated",
        user_id=user.id,
        outcome="allowed",
    )

    return result



# ==========================================
# CART MANAGEMENT
# ==========================================

def lock_user(db, user):
    locked_user = db.scalar(
        select(User)
        .where(User.id == user.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )

    if not locked_user or not locked_user.is_active:
        fail("Invalid user", 401)

    return locked_user


def get_locked_cart(db, user):
    # Serialize commerce mutations per user.
    lock_user(db, user)

    stmt = (
        insert(Cart)
        .values(user_id=user.id, version=0)
        .on_conflict_do_nothing(
            index_elements=["user_id"]
        )
    )

    db.execute(stmt)

    return db.scalar(
        select(Cart)
        .where(Cart.user_id == user.id)
        .with_for_update()
    )


def cart_rows(db, cart):
    return db.execute(
        select(CartItem, Dish)
        .join(
            Dish,
            CartItem.dish_id == Dish.id,
        )
        .where(CartItem.cart_id == cart.id)
        .order_by(CartItem.dish_id)
    ).all()


def cart_snapshot(db, cart, user):
    rows = cart_rows(db, cart)

    effective = get_effective_constraints(
        cart, user
    )

    items = []
    subtotal = 0
    prep_minutes = 0

    for item, dish in rows:
        line_total = dish.price * item.quantity

        subtotal += line_total

        prep_minutes = max(
            prep_minutes, dish.prep_minutes
        )

        items.append({
            "id": str(item.id),
            "dish_id": dish.id,
            "name": dish.name,
            "quantity": item.quantity,
            "unit_price": dish.price,
            "line_total": line_total,
        })

    delivery_fee = DELIVERY_FEE if items else 0

    restaurant = (
        db.get(Restaurant, cart.restaurant_id)
        if cart.restaurant_id
        else None
    )

    delivery = None

    if (
        items
        and restaurant
        and user.lat is not None
        and user.lng is not None
        and user.city
        and user.city.casefold()
        == restaurant.city.casefold()
    ):
        delivery = calculate_delivery(
            restaurant.lat,
            restaurant.lng,
            user.lat,
            user.lng,
            prep_minutes,
        )

    return {
        "cart_id": str(cart.id),
        "restaurant_id": cart.restaurant_id,
        "restaurant_name": (
            restaurant.name if restaurant else None
        ),
        "version": cart.version,
        "items": items,
        "item_count": sum(
            item["quantity"] for item in items
        ),
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total": subtotal + delivery_fee,
        "budget": effective["budget"],
        "requested_constraints": (
            get_requested_constraints(cart).model_dump()
        ),
        "effective_constraints": effective,
        "delivery": delivery,
    }

def validate_cart(
    db,
    cart,
    user,
    requested_budget=None,
):
    rows = db.execute(
    select(CartItem, Dish)
    .join(
        Dish,
        CartItem.dish_id == Dish.id,
    )
    .where(
        CartItem.cart_id == cart.id
    )
    .order_by(CartItem.dish_id)
    .with_for_update(of=Dish)
    .execution_options(
        populate_existing=True
    )
    ).all()

    if not rows:
        fail("Cart is empty", 422)

    restaurant = db.scalar(
    select(Restaurant)
    .where(
        Restaurant.id == cart.restaurant_id
    )
    .with_for_update()
    .execution_options(
        populate_existing=True
    )
    )

    validate_restaurant(restaurant, user)

    effective = get_effective_constraints(
        cart, user
    )

    if requested_budget is not None:
        effective["budget"] = min(
            effective["budget"],
            requested_budget,
        )

    for item, dish in rows:
        if (
            dish.restaurant_id
            != cart.restaurant_id
        ):
            fail("Mixed restaurant cart", 409)

        # Preserve Phase 4 profile validation.
        validate_dish(dish, user)

        # Enforce Phase 5 request constraints.
        validate_dish_constraints(
            dish,
            user,
            effective,
        )

    snapshot = cart_snapshot(
        db, cart, user
    )

    validate_total(
        snapshot["total"],
        user,
        effective,
    )

    validate_eta(
        snapshot["delivery"],
        user,
        effective,
    )

    snapshot["budget"] = effective["budget"]

    snapshot["effective_constraints"] = (
        effective
    )

    return snapshot


def view_cart(db, user):
    cart = get_locked_cart(db, user)

    result = cart_snapshot(db, cart, user)

    db.commit()

    return result


def add_cart_item(db, user, dish_id, quantity):
    cart = get_locked_cart(db, user)

    dish = db.get(Dish, dish_id)

    if not dish:
        fail("Dish not found", 404)

    restaurant = db.get(
        Restaurant, dish.restaurant_id
    )

    validate_restaurant(restaurant, user)
    validate_dish(dish, user)

    if (
        cart.restaurant_id
        and cart.restaurant_id != dish.restaurant_id
    ):
        fail(
            "Cart already contains dishes from "
            "another restaurant. Clear it first.",
            409,
        )

    cart.restaurant_id = dish.restaurant_id

    item = db.scalar(
        select(CartItem).where(
            CartItem.cart_id == cart.id,
            CartItem.dish_id == dish_id,
        )
    )

    if item:
        new_quantity = item.quantity + quantity

        if new_quantity > 20:
            fail("Maximum quantity is 20", 422)

        item.quantity = new_quantity

    else:
        db.add(
            CartItem(
                cart_id=cart.id,
                dish_id=dish_id,
                quantity=quantity,
            )
        )

    cart.version += 1

    db.flush()

    result = validate_cart(db, cart, user)

    db.commit()

    return result


def get_owned_cart_item(db, cart, item_id):
    item = db.scalar(
        select(CartItem).where(
            CartItem.id == item_id,
            CartItem.cart_id == cart.id,
        )
    )

    if not item:
        fail("Cart item not found", 404)

    return item


def update_cart_item(
    db,
    user,
    item_id,
    quantity,
):
    cart = get_locked_cart(db, user)

    item = get_owned_cart_item(
        db, cart, item_id
    )

    previous_quantity = item.quantity
    item.quantity = quantity
    cart.version += 1

    db.flush()

    # Allow reductions even if a changed profile
    # has made the existing cart invalid.
    if quantity > previous_quantity:
        result = validate_cart(db, cart, user)
    else:
        result = cart_snapshot(db, cart, user)

    db.commit()

    return result


def remove_cart_item(db, user, item_id):
    cart = get_locked_cart(db, user)

    item = get_owned_cart_item(
        db, cart, item_id
    )

    db.delete(item)
    cart.version += 1

    db.flush()

    if not cart_rows(db, cart):
        cart.restaurant_id = None

    result = cart_snapshot(db, cart, user)

    db.commit()

    return result


def clear_cart(db, user):
    cart = get_locked_cart(db, user)

    db.execute(
        delete(CartItem).where(
            CartItem.cart_id == cart.id
        )
    )

    cart.restaurant_id = None
    cart.version += 1

    db.flush()

    result = cart_snapshot(db, cart, user)

    db.commit()

    return result

# ==========================================
# ORDER PREVIEW AND CONFIRMATION
# ==========================================


def checkout_snapshot(
    db,
    cart,
    user,
    budget=None,
    max_eta_minutes=None,
):
    snapshot = validate_cart(
        db,
        cart,
        user,
        budget,
    )

    if (
        not user.address
        or not user.address.strip()
    ):
        fail(
            "Delivery address is required",
            422,
        )

    if snapshot["delivery"] is None:
        fail(
            "Delivery coordinates are required",
            422,
        )

    effective = snapshot[
        "effective_constraints"
    ]

    if max_eta_minutes is not None:
        existing_limit = effective[
            "max_eta_minutes"
        ]

        effective["max_eta_minutes"] = min(
            existing_limit
            if existing_limit is not None
            else max_eta_minutes,
            max_eta_minutes,
        )

    validate_eta(
        snapshot["delivery"],
        user,
        effective,
    )

    snapshot["delivery_address"] = (
        user.address
    )

    snapshot["delivery_city"] = user.city
    snapshot["delivery_lat"] = user.lat
    snapshot["delivery_lng"] = user.lng
    snapshot["diet"] = user.diet

    snapshot["allergens"] = sorted(
        normalize_allergens(user.allergens)
    )

    snapshot["requested_budget"] = budget

    snapshot["max_eta_minutes"] = (
        max_eta_minutes
    )

    return snapshot


def preview_order(
    db,
    user,
    budget=None,
    max_eta_minutes=None,
):
    cart = get_locked_cart(db, user)

    snapshot = checkout_snapshot(
        db,
        cart,
        user,
        budget,
        max_eta_minutes,
    )

    preview = OrderPreview(
        user_id=user.id,
        cart_id=cart.id,
        cart_version=cart.version,
        snapshot=snapshot,
        expires_at=utcnow() + timedelta(
            minutes=PREVIEW_EXPIRY_MINUTES
        ),
        used=False,
    )

    db.add(preview)
    db.flush()

    result = {
        **snapshot,
        "confirmation_id": str(preview.id),
        "expires_at": preview.expires_at.isoformat(),
        "requires_confirmation": True,
        "message": (
            "Review your order and confirm "
            "before placing it."
        ),
    }

    db.commit()

    return result


def place_order(db, user, confirmation_id):
    cart = get_locked_cart(db, user)

    preview = db.scalar(
        select(OrderPreview)
        .where(
            OrderPreview.id == confirmation_id,
            OrderPreview.user_id == user.id,
        )
        .with_for_update()
    )

    if not preview:
        fail("Confirmation not found", 404)

    if preview.used:
        fail("Confirmation already used", 409)

    if preview.expires_at <= utcnow():
        fail("Confirmation expired", 409)

    if (
        preview.cart_id != cart.id
        or preview.cart_version != cart.version
    ):
        fail(
            "Cart changed. Generate a new preview.",
            409,
        )

    snapshot = checkout_snapshot(
        db,
        cart,
        user,
        preview.snapshot["requested_budget"],
        preview.snapshot["max_eta_minutes"],
    )

    if snapshot != preview.snapshot:
        fail(
            "Order details changed. "
            "Generate a new preview.",
            409,
        )

    order = Order(
        user_id=user.id,
        restaurant_id=cart.restaurant_id,
        confirmation_id=preview.id,
        subtotal=snapshot["subtotal"],
        delivery_fee=snapshot["delivery_fee"],
        total=snapshot["total"],
        eta_minutes=snapshot["delivery"]["eta_minutes"],
        prep_minutes=snapshot["delivery"]["prep_minutes"],
        delivery_address=user.address,
        status="PLACED",
    )

    db.add(order)
    db.flush()

    for item in snapshot["items"]:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item["dish_id"],
                dish_name=item["name"],
                unit_price=item["unit_price"],
                quantity=item["quantity"],
            )
        )

    preview.used = True

    db.execute(
        delete(CartItem).where(
            CartItem.cart_id == cart.id
        )
    )

    cart.restaurant_id = None
    cart.constraints = {}
    cart.version += 1

    db.flush()

    result = order_response(db, order)

    db.commit()

    audit_event(
    "order_placed",
    user_id=user.id,
    outcome="allowed",
    )

    return result


# ==========================================
# ORDER TRACKING AND CANCELLATION
# ==========================================

def simulated_status(order):
    if order.status == "CANCELLED":
        return "CANCELLED"

    elapsed = (
        utcnow() - order.created_at
    ).total_seconds()

    total_seconds = order.eta_minutes * 60
    prep_end = order.prep_minutes * 60

    if elapsed >= total_seconds:
        return "DELIVERED"

    if elapsed >= prep_end:
        return "OUT_FOR_DELIVERY"

    if elapsed >= 60:
        return "PREPARING"

    if elapsed >= 15:
        return "ACCEPTED"

    return "PLACED"


def order_response(db, order):
    items = db.scalars(
        select(OrderItem)
        .where(OrderItem.order_id == order.id)
        .order_by(OrderItem.dish_id)
    ).all()

    status = simulated_status(order)

    elapsed_minutes = max(
        0,
        int(
            (utcnow() - order.created_at)
            .total_seconds() / 60
        ),
    )

    remaining = max(
        0,
        order.eta_minutes - elapsed_minutes,
    )

    if status in ("CANCELLED", "DELIVERED"):
        remaining = 0

    return {
        "order_id": str(order.id),
        "restaurant_id": order.restaurant_id,
        "status": status,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "total": order.total,
        "eta_minutes": order.eta_minutes,
        "remaining_minutes": remaining,
        "delivery_address": order.delivery_address,
        "created_at": order.created_at.isoformat(),
        "payment_mode": "SIMULATED",
        "items": [
            {
                "dish_id": item.dish_id,
                "name": item.dish_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": (
                    item.unit_price * item.quantity
                ),
            }
            for item in items
        ],
    }


def get_owned_order(
    db,
    user,
    order_id,
    lock=False,
):
    stmt = select(Order).where(
        Order.id == order_id,
        Order.user_id == user.id,
    )

    if lock:
        stmt = stmt.with_for_update()

    order = db.scalar(stmt)

    if not order:
        fail("Order not found", 404)

    return order


def track_order(db, user, order_id):
    order = get_owned_order(
        db, user, order_id
    )

    return order_response(db, order)


def list_orders(db, user, limit=30, offset=0):
    orders = db.scalars(
        select(Order)
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()

    return [
        order_response(db, order)
        for order in orders
    ]


def cancel_order(db, user, order_id):
    lock_user(db, user)

    order = get_owned_order(
        db, user, order_id, lock=True
    )

    status = simulated_status(order)

    if status == "CANCELLED":
        return order_response(db, order)

    if status not in ("PLACED", "ACCEPTED"):
        fail(
            "Order can no longer be cancelled",
            409,
        )

    order.status = "CANCELLED"
    order.cancelled_at = utcnow()

    db.flush()

    result = order_response(db, order)

    db.commit()

    return result
