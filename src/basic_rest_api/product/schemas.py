from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Limits match the column sizes in product/models.py.
Name = Annotated[str, Field(min_length=1, max_length=50)]
Description = Annotated[str, Field(max_length=255)]
# Python's JSON parser accepts Infinity and NaN; neither is a price.
Price = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class ProductBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: Name
    description: Description
    price: Price
    is_available: bool


class ProductCreate(ProductBase):
    pass


class ProductUpdate(ProductBase):
    pass


class ProductPatch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: Name | None = None
    description: Description | None = None
    price: Price | None = None
    is_available: bool | None = None

    # Omitting a field leaves it unchanged; sending null for a required column is an error.
    @field_validator("name", "description", "price", "is_available")
    @classmethod
    def _reject_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("may be omitted but not null")
        return value


class ProductDelete(BaseModel):
    id: int


class ProductRead(ProductBase):
    id: int
    created_time: datetime
    last_modified_time: datetime

    model_config = ConfigDict(from_attributes=True)
