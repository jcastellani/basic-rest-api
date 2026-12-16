from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from basic_rest_api.fields import MAX_INT
from basic_rest_api.order.item.models import OrderItem
from basic_rest_api.order.models import Order
from basic_rest_api.order.schemas import OrderCreate, OrderPatch, OrderRead, OrderUpdate

VALID = {"customer_id": 1, "items": [{"product_id": 1, "quantity": 2}]}


def test_create_accepts_valid_data() -> None:
    order = OrderCreate(**VALID)

    assert order.customer_id == 1
    assert order.items[0].product_id == 1
    assert order.items[0].quantity == 2


def test_create_ignores_shipping_date() -> None:
    order = OrderCreate(**VALID | {"shipping_date": "2030-01-01T00:00:00Z"})

    assert "shipping_date" not in order.model_dump()


@pytest.mark.parametrize(
    ("data", "loc"),
    [
        (VALID | {"customer_id": 0}, ("customer_id",)),
        (VALID | {"customer_id": MAX_INT + 1}, ("customer_id",)),
        (VALID | {"items": []}, ("items",)),
        (VALID | {"items": [{"product_id": 0, "quantity": 1}]}, ("items", 0, "product_id")),
        (VALID | {"items": [{"product_id": 1, "quantity": 0}]}, ("items", 0, "quantity")),
        (VALID | {"items": [{"product_id": 1, "quantity": MAX_INT + 1}]}, ("items", 0, "quantity")),
        (VALID | {"items": [{"product_id": 1}]}, ("items", 0, "quantity")),
    ],
)
def test_create_rejects_invalid_data(data: dict[str, object], loc: tuple[object, ...]) -> None:
    with pytest.raises(ValidationError) as exc_info:
        OrderCreate(**data)

    assert exc_info.value.errors()[0]["loc"] == loc


@pytest.mark.parametrize("field", ["customer_id", "items"])
def test_create_requires_field(field: str) -> None:
    data = dict(VALID)
    del data[field]

    with pytest.raises(ValidationError):
        OrderCreate(**data)


def test_create_rejects_duplicate_products() -> None:
    items = [{"product_id": 1, "quantity": 1}, {"product_id": 1, "quantity": 2}]

    with pytest.raises(ValidationError, match="each product may appear only once"):
        OrderCreate(**VALID | {"items": items})


def test_create_accepts_quantity_at_max() -> None:
    order = OrderCreate(**VALID | {"items": [{"product_id": 1, "quantity": MAX_INT}]})

    assert order.items[0].quantity == MAX_INT


def test_update_converts_shipping_date_to_utc() -> None:
    order = OrderUpdate(**VALID | {"shipping_date": "2030-01-01T02:00:00+02:00"})

    assert order.shipping_date == datetime(2030, 1, 1, tzinfo=UTC)
    assert order.shipping_date.utcoffset() == timedelta(0)


def test_update_rejects_shipping_date_without_timezone() -> None:
    with pytest.raises(ValidationError, match="timezone"):
        OrderUpdate(**VALID | {"shipping_date": "2030-01-01T00:00:00"})


def test_update_defaults_shipping_date_to_none() -> None:
    assert OrderUpdate(**VALID).shipping_date is None


def test_patch_only_includes_fields_that_were_sent() -> None:
    patch = OrderPatch(customer_id=2)

    assert patch.model_dump(exclude_unset=True) == {"customer_id": 2}


@pytest.mark.parametrize("field", ["customer_id", "items"])
def test_patch_rejects_null(field: str) -> None:
    with pytest.raises(ValidationError, match="may be omitted but not null"):
        OrderPatch(**{field: None})


def test_patch_allows_null_shipping_date() -> None:
    patch = OrderPatch(shipping_date=None)

    assert patch.model_dump(exclude_unset=True) == {"shipping_date": None}


def test_patch_validates_items() -> None:
    with pytest.raises(ValidationError, match="each product may appear only once"):
        OrderPatch(items=[{"product_id": 1, "quantity": 1}, {"product_id": 1, "quantity": 1}])

    with pytest.raises(ValidationError):
        OrderPatch(items=[])


def test_patch_converts_shipping_date_to_utc() -> None:
    eastern = timezone(timedelta(hours=-5))

    patch = OrderPatch(shipping_date=datetime(2030, 1, 1, 7, tzinfo=eastern))

    assert patch.shipping_date == datetime(2030, 1, 1, 12, tzinfo=UTC)
    assert patch.shipping_date.tzinfo == UTC


def test_read_builds_from_model_instance() -> None:
    now = datetime(2026, 12, 15, tzinfo=UTC)
    model = Order(
        id=5,
        customer_id=1,
        order_date=now,
        shipping_date=None,
        created_time=now,
        last_modified_time=now,
        items=[OrderItem(id=9, product_id=3, quantity=2, unit_price=4.5)],
    )

    read = OrderRead.model_validate(model)

    assert read.id == 5
    assert read.shipping_date is None
    assert read.items[0].model_dump() == {"product_id": 3, "quantity": 2, "id": 9, "unit_price": 4.5}
