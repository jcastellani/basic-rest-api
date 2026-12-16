from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from basic_rest_api.product.models import Product
from basic_rest_api.product.schemas import ProductCreate, ProductPatch, ProductRead

VALID = {
    "name": "Widget",
    "description": "A small widget",
    "price": 9.99,
    "is_available": True,
}


def test_create_accepts_valid_data() -> None:
    product = ProductCreate(**VALID)

    assert product.model_dump() == VALID | {"price": Decimal("9.99")}


def test_price_is_exact_decimal() -> None:
    product = ProductCreate(**VALID | {"price": 0.1})

    assert product.price == Decimal("0.1")
    assert product.price + Decimal("0.2") == Decimal("0.3")


def test_price_accepts_string_and_largest_value() -> None:
    assert ProductCreate(**VALID | {"price": "12.50"}).price == Decimal("12.50")
    assert ProductCreate(**VALID | {"price": "99999999.99"}).price == Decimal("99999999.99")


def test_price_is_sent_as_json_number() -> None:
    product = ProductCreate(**VALID | {"price": "12.50"})

    assert '"price":12.5' in product.model_dump_json()


def test_create_strips_whitespace() -> None:
    product = ProductCreate(**VALID | {"name": "  Widget  ", "description": "\tA small widget\n"})

    assert product.name == "Widget"
    assert product.description == "A small widget"


def test_create_accepts_free_product_and_empty_description() -> None:
    product = ProductCreate(**VALID | {"price": 0, "description": ""})

    assert product.price == 0
    assert product.description == ""


def test_create_accepts_values_at_max_length() -> None:
    product = ProductCreate(**VALID | {"name": "x" * 50, "description": "x" * 255})

    assert len(product.name) == 50
    assert len(product.description) == 255


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", ""),
        ("name", "   "),
        ("name", "x" * 51),
        ("description", "x" * 256),
        ("price", -0.01),
        ("price", float("inf")),
        ("price", float("nan")),
        ("price", "cheap"),
        ("price", "Infinity"),
        ("price", 9.999),
        ("price", "100000000.00"),
        ("is_available", "maybe"),
    ],
)
def test_create_rejects_invalid_field(field: str, value: object) -> None:
    with pytest.raises(ValidationError) as exc_info:
        ProductCreate(**VALID | {field: value})

    assert exc_info.value.errors()[0]["loc"] == (field,)


@pytest.mark.parametrize("field", ["name", "description", "price", "is_available"])
def test_create_requires_field(field: str) -> None:
    data = dict(VALID)
    del data[field]

    with pytest.raises(ValidationError):
        ProductCreate(**data)


def test_patch_only_includes_fields_that_were_sent() -> None:
    patch = ProductPatch(price=5)

    assert patch.model_dump(exclude_unset=True) == {"price": 5}


@pytest.mark.parametrize("field", ["name", "description", "price", "is_available"])
def test_patch_rejects_null(field: str) -> None:
    with pytest.raises(ValidationError, match="may be omitted but not null"):
        ProductPatch(**{field: None})


def test_patch_strips_whitespace() -> None:
    assert ProductPatch(name="  Widget  ").name == "Widget"


def test_patch_rejects_blank_name() -> None:
    with pytest.raises(ValidationError):
        ProductPatch(name="   ")


def test_patch_validates_values() -> None:
    with pytest.raises(ValidationError):
        ProductPatch(price=-1)


def test_read_builds_from_model_instance() -> None:
    now = datetime(2026, 12, 15, tzinfo=UTC)
    model = Product(id=3, created_time=now, last_modified_time=now, **VALID)

    read = ProductRead.model_validate(model)

    assert read.id == 3
    assert read.name == "Widget"
    assert read.created_time == now
