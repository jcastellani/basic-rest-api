from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from basic_rest_api.database import Base, UTCDateTime, utcnow
from basic_rest_api.order.item.models import OrderItem

if TYPE_CHECKING:
    from basic_rest_api.customer.models import Customer
    from basic_rest_api.product.models import Product


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # RESTRICT: a customer with orders can't be deleted out from under them.
    customer_id: Mapped[int] = mapped_column(
        ForeignKey("customers.id", ondelete="RESTRICT"), index=True
    )
    order_date: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    # Null until the order ships.
    shipping_date: Mapped[datetime | None] = mapped_column(UTCDateTime)

    created_time: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_modified_time: Mapped[datetime] = mapped_column(
        UTCDateTime, default=utcnow, onupdate=utcnow
    )

    customer: Mapped[Customer] = relationship(back_populates="orders")
    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by=OrderItem.id
    )
    # Read-only shortcut through the items; change products via `items`, which hold quantities.
    products: Mapped[list[Product]] = relationship(
        secondary="order_items", order_by="Product.id", viewonly=True
    )
