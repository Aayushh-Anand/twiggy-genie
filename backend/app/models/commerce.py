
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base



class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"),
        unique=True,
        nullable=False,
    )

    restaurant_id: Mapped[str | None] = mapped_column(
        ForeignKey("restaurants.id"),
        nullable=True,
    )

    version: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )

    constraints: Mapped[dict] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )


class CartItem(Base):
    __tablename__ = "cart_items"

    __table_args__ = (
        UniqueConstraint(
            "cart_id",
            "dish_id",
            name="uq_cart_dish",
        ),
        CheckConstraint(
            "quantity BETWEEN 1 AND 20",
            name="ck_cart_quantity",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )

    cart_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("carts.id", ondelete="CASCADE"),
        index=True,
    )

    dish_id: Mapped[str] = mapped_column(
        ForeignKey("dishes.id"),
        nullable=False,
    )

    quantity: Mapped[int] = mapped_column(
        Integer, nullable=False
    )



class OrderPreview(Base):
    __tablename__ = "order_previews"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"), index=True
    )

    cart_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("carts.id")
    )

    cart_version: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    snapshot: Mapped[dict] = mapped_column(
        JSONB, nullable=False
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    used: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )


class Order(Base):
    __tablename__ = "orders"

    __table_args__ = (
        CheckConstraint(
            "total >= 0 AND total <= 2000",
            name="ck_order_total",
        ),
        CheckConstraint(
            "status IN ('PLACED', 'ACCEPTED', "
            "'PREPARING', 'OUT_FOR_DELIVERY', "
            "'DELIVERED', 'CANCELLED')",
            name="ck_order_status",
        ),
        CheckConstraint(
            "total = subtotal + delivery_fee",
            name="ck_order_price_breakdown",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"), index=True
    )

    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("restaurants.id")
    )

    confirmation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("order_previews.id"),
        unique=True,
        nullable=False,
    )

    subtotal: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    delivery_fee: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    total: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    eta_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    prep_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    delivery_address: Mapped[str] = mapped_column(
        Text, nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(30), default="PLACED"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    __table_args__ = (
        CheckConstraint(
            "quantity BETWEEN 1 AND 20",
            name="ck_order_item_quantity",
        ),
        CheckConstraint(
            "unit_price >= 0",
            name="ck_order_item_price",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id"),
        index=True,
    )

    dish_id: Mapped[str] = mapped_column(
        ForeignKey("dishes.id")
    )

    dish_name: Mapped[str] = mapped_column(
        String(200), nullable=False
    )

    unit_price: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    quantity: Mapped[int] = mapped_column(
        Integer, nullable=False
    )
