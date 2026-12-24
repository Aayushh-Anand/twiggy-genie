
from fastapi import HTTPException

from app.core.audit import audit_event

from app.schemas.guardrails import (
    OrderConstraints,
    ALLERGEN_ALIASES,
)


MAX_ORDER_VALUE = 2000


DIET_OPTIONS = {
    "any": {
        "veg", "egg", "nonveg"
    },
    "veg": {"veg"},
    "jain": {"veg"},
    "egg": {"egg"},
    "nonveg": {"nonveg"},
}


def reject(user, code, message):
    audit_event(
        "guardrail_violation",
        user_id=user.id,
        outcome="denied",
        reason=code,
    )

    raise HTTPException(
        status_code=422,
        detail={
            "code": code,
            "message": message,
        },
    )


def normalize_allergens(values):
    result = set()

    for value in values or []:
        value = value.strip().lower()

        result.add(
            ALLERGEN_ALIASES.get(value, value)
        )

    return result


def resolve_constraints(
    user,
    requested: OrderConstraints,
):
    profile_diet = user.diet

    if profile_diet not in DIET_OPTIONS:
        reject(
            user,
            "INVALID_PROFILE_DIET",
            "Unsupported profile diet.",
        )

    allowed_types = (
        DIET_OPTIONS[profile_diet]
        & DIET_OPTIONS[requested.diet]
    )

    if not allowed_types:
        reject(
            user,
            "DIET_CONFLICT",
            "Requested diet conflicts with "
            "your profile preference.",
        )

    jain_required = (
        profile_diet == "jain"
        or requested.diet == "jain"
    )

    allergens = (
        normalize_allergens(user.allergens)
        | normalize_allergens(
            requested.exclude_allergens
        )
    )

    budget = min(
        MAX_ORDER_VALUE,
        user.default_budget,
        requested.budget
        if requested.budget is not None
        else MAX_ORDER_VALUE,
    )

    return {
        "allowed_veg_types": sorted(
            allowed_types
        ),
        "jain_required": jain_required,
        "exclude_allergens": sorted(
            allergens
        ),
        "budget": budget,
        "max_spice": requested.max_spice,
        "max_eta_minutes": (
            requested.max_eta_minutes
        ),
    }


def validate_dish_constraints(
    dish,
    user,
    effective,
):
    if (
        dish.veg_type
        not in effective["allowed_veg_types"]
    ):
        reject(
            user,
            "DIET_CONFLICT",
            f"{dish.name} violates "
            "the dietary restriction.",
        )

    if effective["jain_required"]:
        if (
            dish.veg_type != "veg"
            or not dish.jain_friendly
        ):
            reject(
                user,
                "JAIN_CONFLICT",
                f"{dish.name} is not "
                "Jain-friendly.",
            )

    dish_allergens = normalize_allergens(
        dish.allergens
    )

    if dish.veg_type == "egg":
        dish_allergens.add("egg")

    conflicts = (
        dish_allergens
        & set(
            effective["exclude_allergens"]
        )
    )

    if conflicts:
        reject(
            user,
            "ALLERGEN_CONFLICT",
            "Excluded allergens detected: "
            + ", ".join(sorted(conflicts)),
        )

    if (
        dish.spice_level
        > effective["max_spice"]
    ):
        reject(
            user,
            "SPICE_LIMIT_EXCEEDED",
            f"{dish.name} exceeds "
            "the requested spice level.",
        )


def validate_total(
    total,
    user,
    effective,
):
    if total > MAX_ORDER_VALUE:
        reject(
            user,
            "HARD_LIMIT_EXCEEDED",
            "Order cannot exceed Rs. 2000.",
        )

    if total > effective["budget"]:
        reject(
            user,
            "BUDGET_EXCEEDED",
            f"Order total Rs. {total} exceeds "
            f"budget Rs. {effective['budget']}.",
        )


def validate_eta(
    delivery,
    user,
    effective,
):
    limit = effective["max_eta_minutes"]

    if limit is None:
        return

    if delivery is None:
        reject(
            user,
            "ETA_UNAVAILABLE",
            "Delivery coordinates are required "
            "to enforce the time limit.",
        )

    if delivery["eta_minutes"] > limit:
        reject(
            user,
            "ETA_LIMIT_EXCEEDED",
            "Estimated delivery exceeds "
            "the requested time limit.",
        )
