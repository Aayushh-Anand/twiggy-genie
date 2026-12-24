"""Phase 8.1: authenticated editable preferences and manual commerce.

Every write shares the Genie conversation lease and Phase 5 user/cart lock.
Manual and AI flows use the same cart, preview and simulated order records.
"""
from contextlib import contextmanager
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import delete, update

from app.api.eval import CITY_CENTERS
from app.api.genie import Principal, principal
from app.api.ui import Profile, mutate_cart
from app.core.database import SessionLocal
from app.genie import repository
from app.genie.guard import valid_preview
from app.genie.settings import get_genie_settings
from app.mcp.bridge import active_user, get_menu, normalized_allergens, search_restaurants
from app.mcp.contracts import Cart, Menu, MenuResult, Order, PreviewResult, RestaurantList, Search
from app.models.commerce import CartItem
from app.models.group import GroupInvite
from app.schemas.user import UserProfile
from app.services import commerce_service as commerce

router = APIRouter(prefix="/api/ui", tags=["Manual ordering"])

Version = Annotated[int, Field(strict=True, ge=0)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ProfileChange(Input):
    city: Literal["Delhi", "Mumbai", "Bengaluru", "Hyderabad", "Pune", "Chennai"]
    diet: Literal["any", "veg", "jain", "egg", "nonveg"]
    address: Annotated[str, Field(min_length=1, max_length=500)]
    allergens: Annotated[list[Annotated[str, Field(min_length=1, max_length=50)]], Field(max_length=30)]
    default_budget: Annotated[int, Field(strict=True, ge=1, le=2000)]
    expected_version: Version
    clear_cart: bool = False


class AddDish(Input):
    dish_id: Annotated[str, Field(min_length=1, max_length=10)]
    quantity: Annotated[int, Field(strict=True, ge=1, le=20)] = 1
    expected_version: Version


class Review(Input):
    expected_version: Version


class Confirm(Input):
    confirmation_id: UUID
    expected_version: Version


class Decline(Input):
    confirmation_id: UUID


@contextmanager
def leased(auth):
    cfg = get_genie_settings()
    claim = repository.claim(
        auth.user_id, max(cfg.GENIE_LEASE_SECONDS, cfg.GENIE_TURN_TIMEOUT_SECONDS + 45)
    )
    memory = claim.memory.model_copy(deep=True)
    previous = memory.pending
    memory.pending = None
    memory.observations = []
    try:
        with SessionLocal() as db:
            user = active_user(db, auth.token)
            yield db, user, memory, previous
    finally:
        if not repository.finish(auth.user_id, claim.lease_token, memory):
            raise HTTPException(409, "Request lease expired. Refresh cart and order history before retrying.")


def locked_version(db, user, expected_version):
    cart = commerce.get_locked_cart(db, user)
    if cart.version != expected_version:
        raise HTTPException(409, "Cart changed. Refresh before continuing.")
    return cart


def require_pending(previous, confirmation_id):
    if not previous or not valid_preview(previous):
        raise HTTPException(409, "No current valid preview. Review your cart again.")
    if str(previous["confirmation_id"]) != str(confirmation_id):
        raise HTTPException(409, "Confirmation does not match the current preview.")


@router.put("/profile", response_model=Profile)
def update_profile(request: ProfileChange, auth: Principal = Depends(principal)):
    allergens = normalized_allergens(request.allergens)
    with leased(auth) as (db, user, memory, _):
        cart = locked_version(db, user, request.expected_version)
        if commerce.cart_rows(db, cart) and not request.clear_cart:
            raise HTTPException(409, "Changing saved preferences requires explicit permission to clear the current cart.")
        # City/address are simulated. Keep existing coordinates for unchanged location;
        # otherwise use the selected supported city's center, not fabricated GPS.
        same_location = user.city == request.city and user.address == request.address and user.lat is not None and user.lng is not None
        lat, lng = (user.lat, user.lng) if same_location else CITY_CENTERS[request.city]
        try:
            profile = UserProfile(
                city=request.city, diet=request.diet, allergens=allergens,
                default_budget=request.default_budget, address=request.address, lat=lat, lng=lng
            )
        except ValidationError as exc:
            raise HTTPException(422, "Invalid saved profile.") from exc
        for field in ("city", "diet", "allergens", "default_budget", "address", "lat", "lng"):
            setattr(user, field, getattr(profile, field))
        # Do not keep stale city/diet/allergen constraints or a stale checkout snapshot.
        # Atomic with profile update; old orders and user identity remain unchanged.
        db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
        cart.restaurant_id = None
        cart.constraints = {}
        cart.version += 1
        db.execute(update(GroupInvite).where(GroupInvite.owner_id == user.id).values(revoked=True))
        # Old assistant dialogue could contain conflicting profile facts; reset it on
        # explicit preference update, not the account/order history.
        memory.messages = []
        db.commit()
        return Profile(
            city=user.city, diet=user.diet, allergens=allergens,
            default_budget=user.default_budget, address=user.address
        )


@router.get("/restaurants", response_model=RestaurantList)
def restaurants(
    auth: Principal = Depends(principal),
    query: Annotated[str | None, Query(max_length=100)] = None,
    cuisine: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=3000)] = 0,
):
    with SessionLocal() as db:
        user = active_user(db, auth.token)
        params = Search(query=(query or "").strip() or None, cuisine=(cuisine or "").strip() or None, limit=limit, offset=offset)
        return search_restaurants(db, user, params.model_dump())


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuResult)
def menu(
    restaurant_id: str,
    auth: Principal = Depends(principal),
    query: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 30,
    offset: Annotated[int, Query(ge=0, le=3000)] = 0,
):
    with SessionLocal() as db:
        user = active_user(db, auth.token)
        try:
            params = Menu(restaurant_id=restaurant_id, query=(query or "").strip() or None, limit=limit, offset=offset)
        except ValidationError as exc:
            raise HTTPException(422, "Invalid menu request.") from exc
        return get_menu(db, user, params.model_dump())


@router.post("/cart/items", response_model=Cart)
def add_dish(request: AddDish, auth: Principal = Depends(principal)):
    return mutate_cart(auth, request.expected_version, commerce.add_cart_item, request.dish_id, request.quantity)


@router.post("/checkout/preview", response_model=PreviewResult)
def preview(request: Review, auth: Principal = Depends(principal)):
    with leased(auth) as (db, user, memory, _):
        locked_version(db, user, request.expected_version)
        result = PreviewResult.model_validate(commerce.preview_order(db, user))
        pending = result.model_dump(mode="json")
        if not valid_preview(pending):
            raise HTTPException(409, "Preview is no longer valid.")
        memory.pending = pending
        return result


@router.post("/checkout/confirm", response_model=Order)
def confirm(request: Confirm, auth: Principal = Depends(principal)):
    with leased(auth) as (db, user, memory, previous):
        require_pending(previous, request.confirmation_id)
        locked_version(db, user, request.expected_version)
        # The Phase 5 service checks owner, expiry, one-time use, version, all
        # restrictions, budget, restaurant and complete fresh snapshot again.
        order = commerce.place_order(db, user, request.confirmation_id)
        memory.last_order_id = order["order_id"]
        return order


@router.post("/checkout/decline", status_code=204)
def decline(request: Decline, auth: Principal = Depends(principal)):
    with leased(auth) as (_, __, ___, previous):
        require_pending(previous, request.confirmation_id)


@router.get("/orders/{order_id}", response_model=Order)
def track(order_id: UUID, auth: Principal = Depends(principal)):
    with SessionLocal() as db:
        return commerce.track_order(db, active_user(db, auth.token), order_id)


@router.post("/orders/{order_id}/cancel", response_model=Order)
def cancel(order_id: UUID, auth: Principal = Depends(principal)):
    with leased(auth) as (db, user, memory, _):
        order = commerce.cancel_order(db, user, order_id)
        memory.last_order_id = order["order_id"]
        return order
