from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from basic_rest_api.customer.models import Customer
from basic_rest_api.customer.schemas import (
    CustomerCreate,
    CustomerPatch,
    CustomerRead,
    CustomerUpdate,
)
from basic_rest_api.database import get_session

router = APIRouter(prefix="/customers", tags=["customers"])

SessionDep = Annotated[Session, Depends(get_session)]
# Ids start at 1, so anything lower is rejected before it reaches the database.
Id = Annotated[int, Path(gt=0)]


def _get_or_404(session: Session, customer_id: int) -> Customer:
    customer = session.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")
    return customer


def _commit(
    session: Session, conflict_detail: str = "A customer with that email address already exists"
) -> None:
    try:
        session.commit()
    except IntegrityError as err:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, conflict_detail) from err


@router.get("", response_model=list[CustomerRead])
def list_customers(session: SessionDep) -> list[Customer]:
    return list(session.scalars(select(Customer).order_by(Customer.id)))


@router.get("/{customer_id}", response_model=CustomerRead)
def get_customer(customer_id: Id, session: SessionDep) -> Customer:
    return _get_or_404(session, customer_id)


@router.post("", response_model=CustomerRead, status_code=status.HTTP_201_CREATED)
def create_customer(data: CustomerCreate, session: SessionDep) -> Customer:
    customer = Customer(**data.model_dump())
    session.add(customer)
    _commit(session)
    return customer


@router.put("/{customer_id}", response_model=CustomerRead)
def replace_customer(customer_id: Id, data: CustomerUpdate, session: SessionDep) -> Customer:
    customer = _get_or_404(session, customer_id)
    for field, value in data.model_dump().items():
        setattr(customer, field, value)
    _commit(session)
    return customer


@router.patch("/{customer_id}", response_model=CustomerRead)
def update_customer(customer_id: Id, data: CustomerPatch, session: SessionDep) -> Customer:
    customer = _get_or_404(session, customer_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(customer, field, value)
    _commit(session)
    return customer


@router.delete("/{customer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_customer(customer_id: Id, session: SessionDep) -> Response:
    session.delete(_get_or_404(session, customer_id))
    _commit(session, "Customer has orders and can't be deleted")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
