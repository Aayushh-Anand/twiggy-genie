"""Phase 8 dashboard adapter. Existing commerce services remain the source of truth."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from app.api.genie import Principal, principal
from app.core.database import SessionLocal
from app.genie import repository
from app.genie.settings import get_genie_settings
from app.mcp.bridge import active_user
from app.mcp.contracts import Cart, Order
from app.services import commerce_service as commerce

router = APIRouter(prefix="/api/ui", tags=["Dashboard"])


class Profile(BaseModel):
    city: str | None
    diet: str
    allergens: list[str]
    default_budget: int
    address: str | None = None


class Snapshot(BaseModel):
    profile: Profile
    cart: Cart
    orders: list[Order]


class SetQuantity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: Annotated[int, Field(strict=True, ge=1, le=20)]
    expected_version: Annotated[int, Field(strict=True, ge=0)]


def profile_data(user, auth):
    return Profile(
        city=user.city,
        diet=user.diet,
        allergens=auth.profile["allergens"],
        default_budget=user.default_budget,
        address=user.address,
    )


@router.get("/snapshot", response_model=Snapshot)
def snapshot(response: Response, auth: Principal = Depends(principal)):
    response.headers["Cache-Control"] = "no-store"
    with SessionLocal() as db:
        user = active_user(db, auth.token)
        return Snapshot(
            profile=profile_data(user, auth),
            cart=commerce.view_cart(db, user),
            orders=commerce.list_orders(db, user, limit=30, offset=0),
        )


@router.get("/orders", response_model=list[Order])
def orders(response: Response, auth: Principal = Depends(principal)):
    response.headers["Cache-Control"] = "no-store"
    with SessionLocal() as db:
        user = active_user(db, auth.token)
        return commerce.list_orders(db, user, limit=30, offset=0)


def mutate_cart(auth, expected_version, operation, *args):
    """Use the same per-user Genie lease + existing commerce transaction lock.
    Explicit manual edits disarm pending previews, even if the edit fails.
    Never place an order through this router.
    """
    config = get_genie_settings()
    claim = repository.claim(
        auth.user_id, max(config.GENIE_LEASE_SECONDS, config.GENIE_TURN_TIMEOUT_SECONDS + 45)
    )
    memory = claim.memory.model_copy(deep=True)
    memory.pending = None
    # Drop stale cart observations after direct edits; retain dialogue/order IDs.
    memory.observations = []
    try:
        with SessionLocal() as db:
            user = active_user(db, auth.token)
            locked = commerce.get_locked_cart(db, user)
            if locked.version != expected_version:
                raise HTTPException(409, "Cart has changed. Refresh it before editing.")
            return operation(db, user, *args)
    finally:
        if not repository.finish(auth.user_id, claim.lease_token, memory):
            raise HTTPException(409, "Conversation lease expired. Refresh the cart and check its current state.")


@router.patch("/cart/items/{item_id}", response_model=Cart)
def set_quantity(item_id: UUID, request: SetQuantity, auth: Principal = Depends(principal)):
    return mutate_cart(auth, request.expected_version, commerce.update_cart_item, item_id, request.quantity)


@router.delete("/cart/items/{item_id}", response_model=Cart)
def remove_item(item_id: UUID, expected_version: Annotated[int, Query(ge=0)], auth: Principal = Depends(principal)):
    return mutate_cart(auth, expected_version, commerce.remove_cart_item, item_id)


@router.delete("/cart", response_model=Cart)
def clear(expected_version: Annotated[int, Query(ge=0)], auth: Principal = Depends(principal)):
    return mutate_cart(auth, expected_version, commerce.clear_cart)
