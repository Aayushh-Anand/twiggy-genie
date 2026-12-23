
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class User(Base):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "diet IN ('any', 'veg', 'nonveg', 'egg', 'jain')",
            name="ck_user_diet",
        ),
        CheckConstraint(
            "default_budget > 0 AND default_budget <= 2000",
            name="ck_user_budget",
        ),
        CheckConstraint(
            "lat BETWEEN -90 AND 90",
            name="ck_user_lat",
        ),
        CheckConstraint(
            "lng BETWEEN -180 AND 180",
            name="ck_user_lng",
        ),
        CheckConstraint(
            "(lat IS NULL) = (lng IS NULL)",
            name="ck_user_coordinate_pair",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )

    name: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=False,
    )

    hashed_password: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    city: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )

    address: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    lat: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )

    lng: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )

    diet: Mapped[str] = mapped_column(
        String(20),
        default="any",
        nullable=False,
    )

    allergens: Mapped[list[str]] = mapped_column(
        JSONB,
        default=list,
        nullable=False,
    )

    default_budget: Mapped[int] = mapped_column(
        Integer,
        default=500,
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
