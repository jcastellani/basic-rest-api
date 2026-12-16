from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from basic_rest_api.database import Base, UTCDateTime, utcnow

if TYPE_CHECKING:
    from basic_rest_api.order.models import Order


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, index=True)

    given_name: Mapped[str] = mapped_column(String(50))
    family_name: Mapped[str] = mapped_column(String(50), index=True)
    email_address: Mapped[str] = mapped_column(String(50))
    phone_number: Mapped[str | None] = mapped_column(String(50))

    created_time: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_modified_time: Mapped[datetime] = mapped_column(
        UTCDateTime, default=utcnow, onupdate=utcnow
    )

    # No delete cascade: the database refuses to delete a customer who has orders.
    orders: Mapped[list[Order]] = relationship(back_populates="customer", passive_deletes="all")


# Case-insensitive uniqueness, while keeping the address as entered.
Index("uq_customers_email_address_lower", func.lower(Customer.email_address), unique=True)
