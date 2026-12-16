from datetime import UTC

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from basic_rest_api.customer.models import Customer
from basic_rest_api.order.item.models import OrderItem
from basic_rest_api.order.models import Order
from basic_rest_api.product.models import Product


@pytest.fixture
def customer(session: Session) -> Customer:
    customer = Customer(given_name="Ada", family_name="Lovelace", email_address="ada@example.com")
    session.add(customer)
    session.commit()
    return customer


@pytest.fixture
def products(session: Session) -> list[Product]:
    products = [
        Product(name="Widget", description="", price=2.5),
        Product(name="Gadget", description="", price=10.0),
    ]
    session.add_all(products)
    session.commit()
    return products


@pytest.fixture
def order(session: Session, customer: Customer, products: list[Product]) -> Order:
    order = Order(
        customer=customer,
        items=[OrderItem(product=products[0], quantity=2, unit_price=products[0].price)],
    )
    session.add(order)
    session.commit()
    return order


def item_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(OrderItem))


def test_insert_assigns_defaults_and_utc_timestamps(order: Order) -> None:
    assert order.id == 1
    assert order.shipping_date is None
    assert order.order_date.tzinfo == UTC
    assert order.created_time.tzinfo == UTC
    assert order.last_modified_time.tzinfo == UTC


def test_relationships_link_both_ways(
    order: Order, customer: Customer, products: list[Product]
) -> None:
    item = order.items[0]

    assert customer.orders == [order]
    assert item.order is order
    assert item.product is products[0]
    assert products[0].order_items == [item]


def test_shortcuts_link_orders_and_products_through_items(
    session: Session, order: Order, customer: Customer, products: list[Product]
) -> None:
    widget, gadget = products
    second = Order(
        customer=customer,
        items=[
            OrderItem(product=gadget, quantity=1, unit_price=10.0),
            OrderItem(product=widget, quantity=1, unit_price=2.5),
        ],
    )
    session.add(second)
    session.commit()
    session.expire_all()

    assert session.get(Order, second.id).products == [widget, gadget]
    assert session.get(Product, widget.id).orders == [order, second]
    assert session.get(Product, gadget.id).orders == [second]


def test_shortcuts_follow_item_changes(
    session: Session, order: Order, products: list[Product]
) -> None:
    widget, gadget = products
    order.items.clear()
    order.items.append(OrderItem(product=gadget, quantity=1, unit_price=10.0))
    session.commit()
    session.expire_all()

    assert session.get(Order, order.id).products == [gadget]
    assert session.get(Product, widget.id).orders == []


def test_items_are_ordered_by_id(session: Session, order: Order, products: list[Product]) -> None:
    order.items.append(OrderItem(product=products[1], quantity=1, unit_price=10.0))
    session.commit()
    session.expire_all()

    assert [item.id for item in session.get(Order, order.id).items] == [1, 2]


def test_removing_item_from_order_deletes_it(session: Session, order: Order) -> None:
    order.items.clear()
    session.commit()

    assert item_count(session) == 0


def test_deleting_order_deletes_its_items(session: Session, order: Order) -> None:
    session.delete(order)
    session.commit()

    assert item_count(session) == 0


def test_customer_with_orders_cannot_be_deleted(
    session: Session, order: Order, customer: Customer
) -> None:
    session.delete(customer)

    with pytest.raises(IntegrityError):
        session.commit()


def test_ordered_product_cannot_be_deleted(
    session: Session, order: Order, products: list[Product]
) -> None:
    session.delete(products[0])

    with pytest.raises(IntegrityError):
        session.commit()


def test_unordered_product_can_be_deleted(
    session: Session, order: Order, products: list[Product]
) -> None:
    session.delete(products[1])
    session.commit()

    assert session.get(Product, products[1].id) is None


def test_product_appears_once_per_order(
    session: Session, order: Order, products: list[Product]
) -> None:
    session.add(OrderItem(order_id=order.id, product_id=products[0].id, quantity=1, unit_price=1))

    with pytest.raises(IntegrityError):
        session.commit()


@pytest.mark.parametrize(("quantity", "unit_price"), [(0, 1.0), (-1, 1.0), (1, -0.01)])
def test_item_check_constraints(
    session: Session, order: Order, products: list[Product], quantity: int, unit_price: float
) -> None:
    session.add(
        OrderItem(
            order_id=order.id, product_id=products[1].id, quantity=quantity, unit_price=unit_price
        )
    )

    with pytest.raises(IntegrityError):
        session.commit()


def test_order_requires_existing_customer(session: Session) -> None:
    session.add(Order(customer_id=999))

    with pytest.raises(IntegrityError):
        session.commit()
