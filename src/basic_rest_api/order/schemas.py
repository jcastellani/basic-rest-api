from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from basic_rest_api.fields import Id, UTCDatetime
from basic_rest_api.order.item.schemas import OrderItemCreate, OrderItemRead

Items = Annotated[list[OrderItemCreate], Field(min_length=1)]


def _check_unique_products(items: list[OrderItemCreate] | None) -> list[OrderItemCreate] | None:
    # Matches the (order_id, product_id) unique constraint: one line per product.
    if items is not None:
        product_ids = [item.product_id for item in items]
        if len(product_ids) != len(set(product_ids)):
            raise ValueError("each product may appear only once; combine the quantities")
    return items


class OrderBase(BaseModel):
    customer_id: Id
    items: Items

    _unique_products = field_validator("items")(_check_unique_products)


class OrderCreate(OrderBase):
    pass


class OrderUpdate(OrderBase):
    # Omitting it on a PUT clears it, marking the order as not yet shipped.
    shipping_date: UTCDatetime | None = None


class OrderPatch(BaseModel):
    customer_id: Id | None = None
    # Null is allowed: it marks the order as not yet shipped.
    shipping_date: UTCDatetime | None = None
    # Replaces the order's items when given.
    items: Items | None = None

    _unique_products = field_validator("items")(_check_unique_products)

    # Omitting a field leaves it unchanged; sending null for a required column is an error.
    @field_validator("customer_id", "items")
    @classmethod
    def _reject_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("may be omitted but not null")
        return value


class OrderRead(BaseModel):
    id: int
    customer_id: int
    order_date: datetime
    shipping_date: datetime | None
    items: list[OrderItemRead]
    created_time: datetime
    last_modified_time: datetime

    model_config = ConfigDict(from_attributes=True)
