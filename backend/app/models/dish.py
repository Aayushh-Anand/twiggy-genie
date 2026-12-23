
from __future__ import annotations

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Dish(Base):
    __tablename__ = "dishes"

    __table_args__ = (
        CheckConstraint(
            "veg_type IN ('veg', 'egg', 'nonveg')",
            name="ck_dish_veg_type",
        ),
        CheckConstraint(
            "spice_level BETWEEN 0 AND 5",
            name="ck_dish_spice_level",
        ),
        CheckConstraint(
            "price >= 0",
            name="ck_dish_price",
        ),
        CheckConstraint(
            "prep_minutes > 0",
            name="ck_dish_prep_minutes",
        ),
        CheckConstraint(
            "rating >= 0 AND rating <= 5",
            name="ck_dish_rating",
        ),
    )

    id: Mapped[str] = mapped_column(
        String(10), primary_key=True
    )

    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("restaurants.id"),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(200), nullable=False
    )

    veg_type: Mapped[str] = mapped_column(
        String(20), nullable=False, index=True
    )

    jain_friendly: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

    spice_level: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    allergens: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list
    )

    price: Mapped[int] = mapped_column(
        Integer, nullable=False, index=True
    )

    prep_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    rating: Mapped[float] = mapped_column(
        Float, nullable=False
    )

    restaurant: Mapped["Restaurant"] = relationship(
        back_populates="dishes"
    )
