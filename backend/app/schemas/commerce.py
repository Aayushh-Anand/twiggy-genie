
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


DietType = Literal[
    "any", "veg", "nonveg", "egg", "jain"
]


class RestaurantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    rating: float
    lat: float
    lng: float
    open_hours: str
    is_open: bool
    price_band: int


class DishResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float


class AddCartItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dish_id: str = Field(min_length=1, max_length=10)

    quantity: int = Field(
        default=1, ge=1, le=20, strict=True
    )


class UpdateCartItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(
        ge=1, le=20, strict=True
    )


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    budget: int | None = Field(
        default=None, gt=0, le=2000, strict=True
    )

    max_eta_minutes: int | None = Field(
        default=None, gt=0, le=180
    )


class PlaceOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation_id: UUID
    confirmed: Literal[True]
