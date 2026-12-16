from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from basic_rest_api.database import Base, UTCDateTime, utcnow

# if TYPE_CHECKING:
#     from basic_rest_api.order.item.models import OrderItem


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)

    name: Mapped[str] = mapped_column(String(50), index=True, nullable=False, unique=True)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    price: Mapped[float] = mapped_column(Float, nullable=False)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    created_time: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_modified_time: Mapped[datetime] = mapped_column(
        UTCDateTime, default=utcnow, onupdate=utcnow
    )

    # # No delete cascade: the database refuses to delete a product that has been ordered.
    # order_items: Mapped[list[OrderItem]] = relationship(
    #     back_populates="product", passive_deletes="all"
    # )
