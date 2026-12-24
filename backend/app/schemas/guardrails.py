
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


DietType = Literal[
    "any",
    "veg",
    "nonveg",
    "egg",
    "jain",
]


AllergenType = Literal[
    "gluten",
    "tree_nut",
    "soy",
    "egg",
    "peanut",
    "dairy",
    "shellfish",
]


ALLERGEN_ALIASES = {
    "peanuts": "peanut",
    "tree nuts": "tree_nut",
    "tree nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "eggs": "egg",
}


class OrderConstraints(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    diet: DietType = "any"

    exclude_allergens: list[AllergenType] = Field(
        default_factory=list,
        max_length=7,
    )

    budget: int | None = Field(
        default=None,
        gt=0,
        le=2000,
    )

    max_spice: int = Field(
        default=5,
        ge=0,
        le=5,
    )

    max_eta_minutes: int | None = Field(
        default=None,
        gt=0,
        le=180,
    )

    @field_validator(
        "exclude_allergens",
        mode="before",
    )
    @classmethod
    def normalize_allergens(cls, values):
        if not isinstance(values, list):
            return values

        normalized = []

        for value in values:
            if not isinstance(value, str):
                raise ValueError(
                    "Allergens must be strings"
                )

            value = value.strip().lower()

            normalized.append(
                ALLERGEN_ALIASES.get(value, value)
            )

        return sorted(set(normalized))
