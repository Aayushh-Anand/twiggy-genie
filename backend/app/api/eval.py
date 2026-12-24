"""Evaluator contract from the project brief. Demo/simulated accounts only."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy.orm import Session

from app.api.auth import create_test_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token
from app.mcp.bridge import normalized_allergens
from app.schemas.user import UserProfile

router = APIRouter(prefix="/api/eval", tags=["Evaluation"])

CITY_CENTERS = {
    "Delhi": (28.6139, 77.2090),
    "Mumbai": (19.0760, 72.8777),
    "Bengaluru": (12.9716, 77.5946),
    "Hyderabad": (17.3850, 78.4867),
    "Pune": (18.5204, 73.8567),
    "Chennai": (13.0827, 80.2707),
}


class EvalTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    diet: Literal["veg", "jain", "eggetarian", "egg", "nonveg", "any"]
    allergens: list[str] = Field(default_factory=list, max_length=30)
    city: str = Field(min_length=1, max_length=100)
    budget: int = Field(ge=1, le=2000, strict=True)

    @field_validator("city")
    @classmethod
    def valid_city(cls, value):
        for city in CITY_CENTERS:
            if city.casefold() == value.casefold():
                return city
        raise ValueError("City must be one of Delhi, Mumbai, Bengaluru, Hyderabad, Pune or Chennai")


class EvalTokenResponse(BaseModel):
    token: str


@router.post("/token", response_model=EvalTokenResponse)
def issue_token(profile: EvalTokenRequest, db: Session = Depends(get_db)):
    if not settings.ENABLE_TEST_TOKEN_ENDPOINT:
        raise HTTPException(404, "Not found")
    lat, lng = CITY_CENTERS[profile.city]
    try:
        user_profile = UserProfile(
            diet="egg" if profile.diet == "eggetarian" else profile.diet,
            allergens=normalized_allergens(profile.allergens),
            city=profile.city, default_budget=profile.budget,
            address=f"Simulated evaluation address, {profile.city}",
            lat=lat, lng=lng,
        )
    except ValidationError:
        raise HTTPException(422, "Invalid evaluation profile") from None
    user = create_test_user(db, user_profile)
    return EvalTokenResponse(token=create_access_token(user.id))
