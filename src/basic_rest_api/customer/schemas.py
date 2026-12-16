from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from pydantic_extra_types.phone_numbers import PhoneNumber

# Limits match the column sizes in customer/models.py.
Name = Annotated[str, Field(min_length=1, max_length=50)]
Email = Annotated[EmailStr, Field(max_length=50)]
Phone = Annotated[PhoneNumber, Field(max_length=50)]


class CustomerBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    family_name: Name
    given_name: Name
    email_address: Email
    phone_number: Phone | None = None


class CustomerCreate(CustomerBase):
    pass


class CustomerUpdate(CustomerBase):
    pass


class CustomerPatch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    family_name: Name | None = None
    given_name: Name | None = None
    email_address: Email | None = None
    phone_number: Phone | None = None

    # Omitting a field leaves it unchanged; sending null for a required column is an error.
    @field_validator("family_name", "given_name", "email_address")
    @classmethod
    def _reject_null(cls, value: str | None) -> str:
        if value is None:
            raise ValueError("may be omitted but not null")
        return value


class CustomerDelete(BaseModel):
    id: int


class CustomerRead(CustomerBase):
    id: int
    created_time: datetime
    last_modified_time: datetime

    model_config = ConfigDict(from_attributes=True)
