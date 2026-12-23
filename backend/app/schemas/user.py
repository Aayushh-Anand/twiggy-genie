
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)


DietType = Literal[
    "any",
    "veg",
    "nonveg",
    "egg",
    "jain",
]


class UserProfile(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    city: str | None = Field(
        default=None, max_length=100
    )

    address: str | None = Field(
        default=None, max_length=500
    )

    lat: float | None = Field(
        default=None, ge=-90, le=90
    )

    lng: float | None = Field(
        default=None, ge=-180, le=180
    )

    diet: DietType = "any"

    allergens: list[str] = Field(
        default_factory=list,
        max_length=30,
    )

    default_budget: int = Field(
        default=500,
        gt=0,
        le=2000,
    )

    @field_validator("allergens")
    @classmethod
    def normalize_allergens(cls, values):
        normalized = set()

        aliases = {
            "peanuts": "peanut",
            "tree nuts": "tree_nut",
            "tree nut": "tree_nut",
            "tree_nuts": "tree_nut",
            "eggs": "egg",
        }

        for value in values:
            value = value.strip().lower()

            if not value or len(value) > 50:
                raise ValueError("Invalid allergen")

            normalized.add(
                aliases.get(value, value)
            )

        return sorted(normalized)

    @model_validator(mode="after")
    def validate_coordinates(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError(
                "Latitude and longitude must be supplied together"
            )

        return self


class UserProfileUpdate(UserProfile):
    name: str = Field(
        min_length=2,
        max_length=100,
    )


class UserResponse(UserProfile):
    model_config = ConfigDict(
        from_attributes=True,
    )

    id: UUID
    name: str
    email: EmailStr
    is_active: bool
    created_at: datetime
    updated_at: datetime
