
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Query,
)
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.dependencies import get_current_user
from app.models import User
from app.schemas.guardrails import OrderConstraints

from app.schemas.commerce import (
    DietType,
    AddCartItem,
    UpdateCartItem,
    PreviewRequest,
    PlaceOrderRequest,
)

from app.services import commerce_service as service


router = APIRouter(prefix="/api")


@router.get(
    "/restaurants",
    tags=["Restaurants"],
)
def restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    min_rating: float = Query(0, ge=0, le=5),
    open_only: bool = True,
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.search_restaurants(
        db,
        user,
        city=city,
        cuisine=cuisine,
        min_rating=min_rating,
        open_only=open_only,
        query=query,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/restaurants/{restaurant_id}",
    tags=["Restaurants"],
)
def restaurant_details(
    restaurant_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.get_restaurant(
        db, restaurant_id
    )


@router.get(
    "/restaurants/{restaurant_id}/menu",
    tags=["Restaurants"],
)
def restaurant_menu(
    restaurant_id: str,
    diet: DietType = "any",
    max_price: int | None = Query(None, ge=0),
    max_spice: int = Query(5, ge=0, le=5),
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    service.get_restaurant(db, restaurant_id)

    return service.search_dishes(
        db,
        user,
        restaurant_id=restaurant_id,
        diet=diet,
        max_price=max_price,
        max_spice=max_spice,
        limit=limit,
        offset=offset,
    )


@router.get("/dishes", tags=["Dishes"])
def dishes(
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    diet: DietType = "any",
    max_price: int | None = Query(None, ge=0),
    max_spice: int = Query(5, ge=0, le=5),
    min_rating: float = Query(0, ge=0, le=5),
    max_eta_minutes: int | None = Query(
        None, gt=0, le=180
    ),
    exclude_allergens: list[str] | None = Query(None),
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.search_dishes(
        db,
        user,
        city=city,
        cuisine=cuisine,
        query=query,
        diet=diet,
        max_price=max_price,
        max_spice=max_spice,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        exclude_allergens=exclude_allergens,
        limit=limit,
        offset=offset,
    )


@router.get("/cart", tags=["Cart"])
def get_cart(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.view_cart(db, user)


@router.post("/cart/items", tags=["Cart"])
def add_item(
    data: AddCartItem,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.add_cart_item(
        db, user, data.dish_id, data.quantity
    )


@router.patch(
    "/cart/items/{item_id}",
    tags=["Cart"],
)
def update_item(
    item_id: UUID,
    data: UpdateCartItem,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.update_cart_item(
        db, user, item_id, data.quantity
    )


@router.delete(
    "/cart/items/{item_id}",
    tags=["Cart"],
)
def remove_item(
    item_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.remove_cart_item(
        db, user, item_id
    )


@router.delete("/cart", tags=["Cart"])
def empty_cart(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.clear_cart(db, user)


@router.post("/orders/preview", tags=["Orders"])
def preview(
    data: PreviewRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.preview_order(
        db,
        user,
        data.budget,
        data.max_eta_minutes,
    )


@router.post(
    "/orders",
    tags=["Orders"],
    status_code=201,
)
def place(
    data: PlaceOrderRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.place_order(
        db, user, data.confirmation_id
    )


@router.get("/orders", tags=["Orders"])
def orders(
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.list_orders(
        db, user, limit, offset
    )


@router.get(
    "/orders/{order_id}",
    tags=["Orders"],
)
def track(
    order_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.track_order(
        db, user, order_id
    )


@router.post(
    "/orders/{order_id}/cancel",
    tags=["Orders"],
)
def cancel(
    order_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.cancel_order(
        db, user, order_id
    )

@router.get(
    "/cart/constraints",
    tags=["Guardrails"],
)
def get_constraints(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.view_constraints(
        db, user
    )


@router.put(
    "/cart/constraints",
    tags=["Guardrails"],
)
def update_constraints(
    data: OrderConstraints,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.set_constraints(
        db,
        user,
        data,
    )


@router.delete(
    "/cart/constraints",
    tags=["Guardrails"],
)
def reset_constraints(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return service.set_constraints(
        db,
        user,
        OrderConstraints(),
    )
