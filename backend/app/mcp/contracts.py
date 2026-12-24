"""MCP tool input/output contracts; no database dependencies."""
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Diet = Literal["any", "veg", "jain", "egg", "eggetarian", "nonveg"]
Budget = Annotated[int, Field(strict=True, ge=1, le=2000)]
Rating = Annotated[float, Field(ge=0, le=5)]
Spice = Annotated[int, Field(strict=True, ge=0, le=5)]
ETA = Annotated[int, Field(strict=True, ge=1, le=240)]
Quantity = Annotated[int, Field(strict=True, ge=1, le=20)]
Identifier = Annotated[str, Field(min_length=1, max_length=10)]
Query = Annotated[str, Field(min_length=1, max_length=100)]
Allergens = Annotated[list[Annotated[str, Field(min_length=1, max_length=50)]], Field(max_length=50)]
Limit = Annotated[int, Field(strict=True, ge=1, le=50)]
Offset = Annotated[int, Field(strict=True, ge=0, le=3000)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Empty(Input):
    pass


class Filters(Input):
    diet: Diet = "any"
    exclude_allergens: Allergens = Field(default_factory=list)
    max_price: Annotated[int, Field(strict=True, ge=0, le=2000)] | None = None
    max_spice: Spice = 5
    max_eta_minutes: ETA | None = None


class Search(Filters):
    city: Query | None = None
    cuisine: Query | None = None
    query: Query | None = Field(default=None, description="Restaurant or dish name")
    dish_query: Query | None = Field(default=None, description="Specific dish name")
    min_rating: Rating = 0
    open_only: bool = True
    limit: Limit = 10
    offset: Offset = 0


class Menu(Filters):
    restaurant_id: Identifier
    query: Query | None = None
    min_rating: Rating = 0
    limit: Limit = 30
    offset: Offset = 0


class Add(Input):
    dish_id: Identifier
    quantity: Quantity = 1


class Update(Input):
    item_id: UUID
    quantity: Quantity


class Remove(Input):
    item_id: UUID


class Constraints(Input):
    diet: Diet = "any"
    exclude_allergens: Allergens = Field(default_factory=list)
    budget: Budget | None = None
    max_spice: Spice | None = None
    max_eta_minutes: ETA | None = None


class Preview(Input):
    budget: Budget | None = None
    max_eta_minutes: ETA | None = None


class Place(Input):
    confirmation_id: UUID


class OrderID(Input):
    order_id: UUID


# Public output models intentionally select only known fields from service results.
class Output(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Delivery(Output):
    distance_km: float
    estimated_road_distance_km: float | None = None
    prep_minutes: int
    travel_minutes: int | None = None
    eta_minutes: int
    delivery_fee: int


class Dish(Output):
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
    restaurant_name: str
    city: str
    cuisine: str
    delivery: Delivery | None = None


class Restaurant(Output):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    open_hours: str
    price_band: int
    matching_dishes: list[Dish] = Field(default_factory=list)


class RestaurantList(Output):
    restaurants: list[Restaurant]
    count: int
    limit: int
    offset: int


class MenuResult(Output):
    restaurant: Restaurant
    dishes: list[Dish]
    count: int
    limit: int
    offset: int


class Requested(Output):
    diet: str
    exclude_allergens: list[str]
    budget: int | None = None
    max_spice: int | None = None
    max_eta_minutes: int | None = None


class Effective(Output):
    allowed_veg_types: list[str]
    jain_required: bool
    exclude_allergens: list[str]
    budget: int
    max_spice: int
    max_eta_minutes: int | None = None


class ConstraintResult(Output):
    requested: Requested
    effective: Effective
    cart_version: int


class Line(Output):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class CartLine(Line):
    id: str


class Cart(Output):
    cart_id: str
    restaurant_id: str | None
    restaurant_name: str | None
    version: int
    items: list[CartLine]
    item_count: int
    subtotal: int
    delivery_fee: int
    total: int
    budget: int
    requested_constraints: Requested
    effective_constraints: Effective
    delivery: Delivery | None


class PreviewResult(Cart):
    delivery_address: str
    delivery_city: str
    delivery_lat: float
    delivery_lng: float
    diet: str
    allergens: list[str]
    requested_budget: int | None
    max_eta_minutes: int | None
    confirmation_id: str
    expires_at: str
    requires_confirmation: Literal[True]
    message: str


class Order(Output):
    order_id: str
    restaurant_id: str
    status: str
    subtotal: int
    delivery_fee: int
    total: int
    eta_minutes: int
    remaining_minutes: int
    delivery_address: str
    created_at: str
    payment_mode: str
    items: list[Line]
