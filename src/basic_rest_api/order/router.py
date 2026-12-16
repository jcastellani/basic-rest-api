from collections.abc import Set as AbstractSet
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.exceptions import RequestValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from basic_rest_api.customer.models import Customer
from basic_rest_api.database import get_session, utcnow
from basic_rest_api.fields import Id
from basic_rest_api.order.item.models import OrderItem
from basic_rest_api.order.item.schemas import OrderItemCreate
from basic_rest_api.order.models import Order
from basic_rest_api.order.schemas import OrderCreate, OrderPatch, OrderRead, OrderUpdate
from basic_rest_api.product.models import Product

router = APIRouter(prefix="/orders", tags=["orders"])

SessionDep = Annotated[Session, Depends(get_session)]


def _get_or_404(session: Session, order_id: int) -> Order:
    order = session.get(Order, order_id, options=[selectinload(Order.items)])
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    return order


def _commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as err:
        # The checks below run first, so this is a race, e.g. a product deleted mid-request.
        session.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "The order conflicts with a concurrent change"
        ) from err


def _error(loc: tuple[str | int, ...], error_type: str, msg: str, value: Any) -> dict[str, Any]:
    # Same shape as Pydantic's errors, so FastAPI renders it like any other 422.
    return {"type": error_type, "loc": ("body", *loc), "msg": msg, "input": value}


def _check_customer(session: Session, customer_id: int) -> None:
    if session.get(Customer, customer_id) is None:
        raise RequestValidationError(
            [_error(("customer_id",), "customer_not_found", "Customer does not exist", customer_id)]
        )


def _check_shipping_date(order_date: datetime, shipping_date: datetime | None) -> None:
    if shipping_date is not None and shipping_date < order_date:
        raise RequestValidationError(
            [
                _error(
                    ("shipping_date",),
                    "shipping_before_order",
                    f"Shipping date can't be earlier than the order date ({order_date.isoformat()})",
                    shipping_date.isoformat(),
                )
            ]
        )


def _load_products(
    session: Session, items: list[OrderItemCreate], already_ordered: AbstractSet[int]
) -> dict[int, Product]:
    product_ids = {item.product_id for item in items}
    products = {
        product.id: product
        for product in session.scalars(select(Product).where(Product.id.in_(product_ids)))
    }
    errors = []
    for index, item in enumerate(items):
        loc = ("items", index, "product_id")
        product = products.get(item.product_id)
        if product is None:
            errors.append(
                _error(loc, "product_not_found", "Product does not exist", item.product_id)
            )
        # Products already on the order stay orderable even if they've since been withdrawn.
        elif not product.is_available and item.product_id not in already_ordered:
            errors.append(
                _error(loc, "product_unavailable", "Product is not available", item.product_id)
            )
    if errors:
        raise RequestValidationError(errors)
    return products


def _set_items(session: Session, order: Order, items: list[OrderItemCreate]) -> None:
    """Make the order's items match `items`, updating existing lines in place.

    Lines are matched by product, so a product already on the order keeps the price it was
    ordered at, and no line is deleted and re-inserted (which could trip the
    one-line-per-product constraint, since SQLAlchemy flushes inserts before deletes).
    """
    existing = {item.product_id: item for item in order.items}
    # Don't let the lookup flush the caller's pending order changes before validation
    # passes; a constraint error from that early flush would escape _commit as a 500.
    with session.no_autoflush:
        products = _load_products(session, items, already_ordered=existing.keys())
    wanted = {item.product_id: item.quantity for item in items}

    changed = False
    for product_id, line in existing.items():
        if product_id not in wanted:
            order.items.remove(line)
            changed = True
    for product_id, quantity in wanted.items():
        if product_id not in existing:
            price = products[product_id].price
            order.items.append(
                OrderItem(product_id=product_id, quantity=quantity, unit_price=price)
            )
            changed = True
        elif existing[product_id].quantity != quantity:
            existing[product_id].quantity = quantity
            changed = True
    if changed:
        # Item changes don't touch the orders row, so its onupdate wouldn't fire on its own.
        order.last_modified_time = utcnow()


@router.get("", response_model=list[OrderRead])
def list_orders(session: SessionDep, customer_id: Id | None = None) -> list[Order]:
    query = select(Order).options(selectinload(Order.items)).order_by(Order.id)
    if customer_id is not None:
        query = query.where(Order.customer_id == customer_id)
    return list(session.scalars(query))


@router.get("/{order_id}", response_model=OrderRead)
def get_order(order_id: Id, session: SessionDep) -> Order:
    return _get_or_404(session, order_id)


@router.post("", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
def create_order(data: OrderCreate, session: SessionDep) -> Order:
    _check_customer(session, data.customer_id)
    order = Order(customer_id=data.customer_id, items=[])
    _set_items(session, order, data.items)
    session.add(order)
    _commit(session)
    return order


@router.put("/{order_id}", response_model=OrderRead)
def replace_order(order_id: Id, data: OrderUpdate, session: SessionDep) -> Order:
    order = _get_or_404(session, order_id)
    _check_customer(session, data.customer_id)
    _check_shipping_date(order.order_date, data.shipping_date)
    order.customer_id = data.customer_id
    order.shipping_date = data.shipping_date
    _set_items(session, order, data.items)
    _commit(session)
    return order


@router.patch("/{order_id}", response_model=OrderRead)
def update_order(order_id: Id, data: OrderPatch, session: SessionDep) -> Order:
    order = _get_or_404(session, order_id)
    changes = data.model_dump(exclude_unset=True, include={"customer_id", "shipping_date"})
    if "customer_id" in changes:
        _check_customer(session, changes["customer_id"])
    if "shipping_date" in changes:
        _check_shipping_date(order.order_date, changes["shipping_date"])
    for field, value in changes.items():
        setattr(order, field, value)
    if data.items is not None:
        _set_items(session, order, data.items)
    _commit(session)
    return order


@router.delete("/{order_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_order(order_id: Id, session: SessionDep) -> Response:
    session.delete(_get_or_404(session, order_id))
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
