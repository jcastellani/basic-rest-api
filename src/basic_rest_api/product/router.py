from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from basic_rest_api.database import get_session
from basic_rest_api.product.models import Product
from basic_rest_api.product.schemas import (
    ProductCreate,
    ProductPatch,
    ProductRead,
    ProductUpdate,
)

router = APIRouter(prefix="/products", tags=["products"])

SessionDep = Annotated[Session, Depends(get_session)]

# Ids start at 1, so anything lower is rejected before it reaches the database.
Id = Annotated[int, Path(gt=0)]

def _get_or_404(session: Session, product_id: int) -> Product:
    product = session.get(Product, product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return product


def _commit(
    session: Session, conflict_detail: str = "A product with that name already exists"
) -> None:
    try:
        session.commit()
    except IntegrityError as err:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, conflict_detail) from err


@router.get("", response_model=list[ProductRead])
def list_products(session: SessionDep) -> list[Product]:
    return list(session.scalars(select(Product).order_by(Product.id)))


@router.get("/{product_id}", response_model=ProductRead)
def get_product(product_id: Id, session: SessionDep) -> Product:
    return _get_or_404(session, product_id)


@router.post("", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
def create_product(data: ProductCreate, session: SessionDep) -> Product:
    product = Product(**data.model_dump())
    session.add(product)
    _commit(session)
    return product


@router.put("/{product_id}", response_model=ProductRead)
def replace_product(product_id: Id, data: ProductUpdate, session: SessionDep) -> Product:
    product = _get_or_404(session, product_id)
    for field, value in data.model_dump().items():
        setattr(product, field, value)
    _commit(session)
    return product


@router.patch("/{product_id}", response_model=ProductRead)
def update_product(product_id: Id, data: ProductPatch, session: SessionDep) -> Product:
    product = _get_or_404(session, product_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(product, field, value)
    _commit(session)
    return product


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: Id, session: SessionDep) -> Response:
    session.delete(_get_or_404(session, product_id))
    _commit(session, "Product has been ordered and can't be deleted")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
