from datetime import UTC

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from basic_rest_api.product.models import Product


def make_product(**overrides: object) -> Product:
    fields = {
        "name": "Widget",
        "description": "A small widget",
        "price": 9.99,
    } | overrides
    return Product(**fields)


def test_insert_assigns_id_defaults_and_utc_timestamps(session: Session) -> None:
    product = make_product()
    session.add(product)
    session.commit()

    assert product.id == 1
    assert product.is_available is True
    assert product.created_time.tzinfo == UTC
    assert product.last_modified_time.tzinfo == UTC


def test_values_round_trip(session: Session) -> None:
    session.add(make_product(price=0.0, is_available=False))
    session.commit()
    session.expire_all()

    product = session.get(Product, 1)

    assert product is not None
    assert product.price == 0.0
    assert product.is_available is False
    assert product.created_time.tzinfo == UTC


def test_update_bumps_last_modified_time_only(session: Session) -> None:
    product = make_product()
    session.add(product)
    session.commit()
    created, modified = product.created_time, product.last_modified_time

    product.price = 12.50
    session.commit()

    assert product.created_time == created
    assert product.last_modified_time > modified


def test_name_is_unique(session: Session) -> None:
    session.add(make_product(name="Widget"))
    session.commit()

    session.add(make_product(name="Widget"))
    with pytest.raises(IntegrityError):
        session.commit()


@pytest.mark.parametrize("field", ["name", "description", "price"])
def test_required_columns_reject_null(session: Session, field: str) -> None:
    session.add(make_product(**{field: None}))

    with pytest.raises(IntegrityError):
        session.commit()
