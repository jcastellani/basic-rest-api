from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from basic_rest_api.fields import MAX_INT, Id, Money

# Matches the CHECK constraint in order/item/models.py.
Quantity = Annotated[int, Field(gt=0, le=MAX_INT)]


class OrderItemCreate(BaseModel):
    product_id: Id
    quantity: Quantity


class OrderItemRead(OrderItemCreate):
    id: int
    # Set from the product's price when the item is ordered; not accepted from clients.
    unit_price: Money

    model_config = ConfigDict(from_attributes=True)
