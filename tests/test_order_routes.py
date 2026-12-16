from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from basic_rest_api.order import router as order_router
from basic_rest_api.product.models import Product


def create(client: TestClient, path: str, data: dict[str, Any]) -> dict[str, Any]:
    response = client.post(path, json=data)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def ada(client: TestClient) -> dict[str, Any]:
    return create(
        client,
        "/customers",
        {"given_name": "Ada", "family_name": "Lovelace", "email_address": "ada@example.com"},
    )


@pytest.fixture
def grace(client: TestClient) -> dict[str, Any]:
    return create(
        client,
        "/customers",
        {"given_name": "Grace", "family_name": "Hopper", "email_address": "grace@example.com"},
    )


@pytest.fixture
def widget(client: TestClient) -> dict[str, Any]:
    return create(
        client,
        "/products",
        {"name": "Widget", "description": "", "price": 2.5, "is_available": True},
    )


@pytest.fixture
def gadget(client: TestClient) -> dict[str, Any]:
    return create(
        client,
        "/products",
        {"name": "Gadget", "description": "", "price": 10.0, "is_available": True},
    )


@pytest.fixture
def order(client: TestClient, ada: dict[str, Any], widget: dict[str, Any]) -> dict[str, Any]:
    return create(
        client,
        "/orders",
        {"customer_id": ada["id"], "items": [{"product_id": widget["id"], "quantity": 3}]},
    )


def items_of(order: dict[str, Any]) -> dict[int, tuple[int, float]]:
    return {item["product_id"]: (item["quantity"], item["unit_price"]) for item in order["items"]}


def error_types(response: Any) -> list[str]:
    return [error["type"] for error in response.json()["detail"]]


# --- Create -----------------------------------------------------------------------------------


def test_create_returns_order(order: dict[str, Any], ada: dict[str, Any], widget: dict[str, Any]) -> None:
    assert order["id"] == 1
    assert order["customer_id"] == ada["id"]
    assert order["shipping_date"] is None
    assert order["order_date"].endswith("Z")
    assert items_of(order) == {widget["id"]: (3, 2.5)}


def test_create_copies_unit_price_from_product(
    client: TestClient, ada: dict[str, Any], widget: dict[str, Any], gadget: dict[str, Any]
) -> None:
    body = create(
        client,
        "/orders",
        {
            "customer_id": ada["id"],
            "items": [
                {"product_id": widget["id"], "quantity": 1},
                {"product_id": gadget["id"], "quantity": 2},
            ],
        },
    )

    assert items_of(body) == {widget["id"]: (1, 2.5), gadget["id"]: (2, 10.0)}


def test_create_ignores_unit_price_from_client(
    client: TestClient, ada: dict[str, Any], widget: dict[str, Any]
) -> None:
    body = create(
        client,
        "/orders",
        {
            "customer_id": ada["id"],
            "items": [{"product_id": widget["id"], "quantity": 1, "unit_price": 0.01}],
        },
    )

    assert body["items"][0]["unit_price"] == 2.5


def test_create_rejects_unknown_customer(client: TestClient, widget: dict[str, Any]) -> None:
    response = client.post(
        "/orders", json={"customer_id": 999, "items": [{"product_id": widget["id"], "quantity": 1}]}
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "customer_id"]
    assert error_types(response) == ["customer_not_found"]


def test_create_reports_every_bad_product(
    client: TestClient, ada: dict[str, Any], widget: dict[str, Any], gadget: dict[str, Any]
) -> None:
    client.patch(f"/products/{gadget['id']}", json={"is_available": False})

    response = client.post(
        "/orders",
        json={
            "customer_id": ada["id"],
            "items": [
                {"product_id": widget["id"], "quantity": 1},
                {"product_id": 999, "quantity": 1},
                {"product_id": gadget["id"], "quantity": 1},
            ],
        },
    )

    assert response.status_code == 422
    errors = response.json()["detail"]
    assert [(e["loc"], e["type"]) for e in errors] == [
        (["body", "items", 1, "product_id"], "product_not_found"),
        (["body", "items", 2, "product_id"], "product_unavailable"),
    ]


@pytest.mark.parametrize(
    "items",
    [
        [],
        [{"product_id": 1, "quantity": 0}],
        [{"product_id": 1, "quantity": 1}, {"product_id": 1, "quantity": 2}],
    ],
)
def test_create_rejects_invalid_items(
    client: TestClient, ada: dict[str, Any], widget: dict[str, Any], items: list[dict[str, int]]
) -> None:
    response = client.post("/orders", json={"customer_id": ada["id"], "items": items})

    assert response.status_code == 422


def test_failed_create_leaves_nothing_behind(client: TestClient, ada: dict[str, Any]) -> None:
    client.post("/orders", json={"customer_id": ada["id"], "items": [{"product_id": 999, "quantity": 1}]})

    assert client.get("/orders").json() == []


def test_product_deleted_during_create_returns_409(
    client: TestClient,
    ada: dict[str, Any],
    widget: dict[str, Any],
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    check_products = order_router._load_products

    def check_then_delete(*args: Any, **kwargs: Any) -> dict[int, Product]:
        products = check_products(*args, **kwargs)
        # Another request deletes the product after it passed the check but before the save.
        with session_factory() as other:
            other.delete(other.get(Product, widget["id"]))
            other.commit()
        return products

    monkeypatch.setattr(order_router, "_load_products", check_then_delete)

    response = client.post(
        "/orders",
        json={"customer_id": ada["id"], "items": [{"product_id": widget["id"], "quantity": 1}]},
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "The order conflicts with a concurrent change"}
    assert client.get("/orders").json() == []


# --- Read -------------------------------------------------------------------------------------


def test_list_is_empty_initially(client: TestClient) -> None:
    response = client.get("/orders")

    assert response.status_code == 200
    assert response.json() == []


def test_get_returns_order(client: TestClient, order: dict[str, Any]) -> None:
    response = client.get(f"/orders/{order['id']}")

    assert response.status_code == 200
    assert response.json() == order


def test_list_filters_by_customer(
    client: TestClient, order: dict[str, Any], grace: dict[str, Any], widget: dict[str, Any]
) -> None:
    grace_order = create(
        client,
        "/orders",
        {"customer_id": grace["id"], "items": [{"product_id": widget["id"], "quantity": 1}]},
    )

    everyone = client.get("/orders").json()
    graces = client.get("/orders", params={"customer_id": grace["id"]}).json()

    assert [o["id"] for o in everyone] == [order["id"], grace_order["id"]]
    assert [o["id"] for o in graces] == [grace_order["id"]]


def test_list_rejects_invalid_customer_filter(client: TestClient) -> None:
    assert client.get("/orders", params={"customer_id": 0}).status_code == 422


# --- Replace (PUT) ----------------------------------------------------------------------------


def test_replace_sets_customer_shipping_date_and_items(
    client: TestClient,
    order: dict[str, Any],
    grace: dict[str, Any],
    gadget: dict[str, Any],
) -> None:
    response = client.put(
        f"/orders/{order['id']}",
        json={
            "customer_id": grace["id"],
            "shipping_date": "2030-01-01T02:00:00+02:00",
            "items": [{"product_id": gadget["id"], "quantity": 4}],
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["customer_id"] == grace["id"]
    assert body["shipping_date"] == "2030-01-01T00:00:00Z"
    assert items_of(body) == {gadget["id"]: (4, 10.0)}
    assert body["order_date"] == order["order_date"]


def test_replace_clears_omitted_shipping_date(
    client: TestClient, order: dict[str, Any], ada: dict[str, Any], widget: dict[str, Any]
) -> None:
    client.patch(f"/orders/{order['id']}", json={"shipping_date": "2030-01-01T00:00:00Z"})

    response = client.put(
        f"/orders/{order['id']}",
        json={"customer_id": ada["id"], "items": [{"product_id": widget["id"], "quantity": 3}]},
    )

    assert response.json()["shipping_date"] is None


def test_replace_keeps_original_price_for_products_already_ordered(
    client: TestClient, order: dict[str, Any], ada: dict[str, Any], widget: dict[str, Any]
) -> None:
    client.patch(f"/products/{widget['id']}", json={"price": 99.0})

    response = client.put(
        f"/orders/{order['id']}",
        json={"customer_id": ada["id"], "items": [{"product_id": widget["id"], "quantity": 5}]},
    )

    body = response.json()
    assert items_of(body) == {widget["id"]: (5, 2.5)}
    # Same line, updated in place rather than replaced.
    assert body["items"][0]["id"] == order["items"][0]["id"]


def test_replace_allows_withdrawn_product_already_on_order(
    client: TestClient, order: dict[str, Any], ada: dict[str, Any], widget: dict[str, Any]
) -> None:
    client.patch(f"/products/{widget['id']}", json={"is_available": False})

    response = client.put(
        f"/orders/{order['id']}",
        json={"customer_id": ada["id"], "items": [{"product_id": widget["id"], "quantity": 1}]},
    )

    assert response.status_code == 200


def test_replace_rejects_unknown_customer(
    client: TestClient, order: dict[str, Any], widget: dict[str, Any]
) -> None:
    response = client.put(
        f"/orders/{order['id']}",
        json={"customer_id": 999, "items": [{"product_id": widget["id"], "quantity": 1}]},
    )

    assert response.status_code == 422
    assert error_types(response) == ["customer_not_found"]


def test_replace_rejects_shipping_before_order_date(
    client: TestClient, order: dict[str, Any], ada: dict[str, Any], widget: dict[str, Any]
) -> None:
    response = client.put(
        f"/orders/{order['id']}",
        json={
            "customer_id": ada["id"],
            "shipping_date": "2000-01-01T00:00:00Z",
            "items": [{"product_id": widget["id"], "quantity": 1}],
        },
    )

    assert response.status_code == 422
    assert error_types(response) == ["shipping_before_order"]


def test_replace_requires_items(client: TestClient, order: dict[str, Any], ada: dict[str, Any]) -> None:
    response = client.put(f"/orders/{order['id']}", json={"customer_id": ada["id"]})

    assert response.status_code == 422


# --- Update (PATCH) ---------------------------------------------------------------------------


def test_patch_sets_shipping_date_only(client: TestClient, order: dict[str, Any]) -> None:
    response = client.patch(f"/orders/{order['id']}", json={"shipping_date": "2030-01-01T00:00:00Z"})

    assert response.status_code == 200
    body = response.json()
    assert body["shipping_date"] == "2030-01-01T00:00:00Z"
    assert body["customer_id"] == order["customer_id"]
    assert body["items"] == order["items"]
    assert body["last_modified_time"] > order["last_modified_time"]


def test_patch_can_clear_shipping_date(client: TestClient, order: dict[str, Any]) -> None:
    client.patch(f"/orders/{order['id']}", json={"shipping_date": "2030-01-01T00:00:00Z"})

    response = client.patch(f"/orders/{order['id']}", json={"shipping_date": None})

    assert response.status_code == 200
    assert response.json()["shipping_date"] is None


def test_patch_changes_customer(client: TestClient, order: dict[str, Any], grace: dict[str, Any]) -> None:
    response = client.patch(f"/orders/{order['id']}", json={"customer_id": grace["id"]})

    assert response.json()["customer_id"] == grace["id"]


def test_patch_replaces_items(
    client: TestClient, order: dict[str, Any], widget: dict[str, Any], gadget: dict[str, Any]
) -> None:
    response = client.patch(
        f"/orders/{order['id']}",
        json={
            "items": [
                {"product_id": widget["id"], "quantity": 1},
                {"product_id": gadget["id"], "quantity": 2},
            ]
        },
    )

    assert response.status_code == 200
    assert items_of(response.json()) == {widget["id"]: (1, 2.5), gadget["id"]: (2, 10.0)}


def test_patch_items_bumps_last_modified_time(
    client: TestClient, order: dict[str, Any], widget: dict[str, Any]
) -> None:
    response = client.patch(
        f"/orders/{order['id']}", json={"items": [{"product_id": widget["id"], "quantity": 7}]}
    )

    assert response.json()["last_modified_time"] > order["last_modified_time"]


def test_patch_with_same_items_leaves_last_modified_time(
    client: TestClient, order: dict[str, Any], widget: dict[str, Any]
) -> None:
    response = client.patch(
        f"/orders/{order['id']}", json={"items": [{"product_id": widget["id"], "quantity": 3}]}
    )

    assert response.json()["last_modified_time"] == order["last_modified_time"]


@pytest.mark.parametrize("field", ["customer_id", "items"])
def test_patch_rejects_null(client: TestClient, order: dict[str, Any], field: str) -> None:
    response = client.patch(f"/orders/{order['id']}", json={field: None})

    assert response.status_code == 422


def test_patch_rejects_unavailable_new_product(
    client: TestClient, order: dict[str, Any], gadget: dict[str, Any]
) -> None:
    client.patch(f"/products/{gadget['id']}", json={"is_available": False})

    response = client.patch(
        f"/orders/{order['id']}", json={"items": [{"product_id": gadget["id"], "quantity": 1}]}
    )

    assert response.status_code == 422
    assert error_types(response) == ["product_unavailable"]


def test_failed_patch_changes_nothing(
    client: TestClient, order: dict[str, Any], grace: dict[str, Any]
) -> None:
    client.patch(
        f"/orders/{order['id']}",
        json={"customer_id": grace["id"], "items": [{"product_id": 999, "quantity": 1}]},
    )

    assert client.get(f"/orders/{order['id']}").json() == order


def test_patch_rejects_shipping_before_order_date(client: TestClient, order: dict[str, Any]) -> None:
    response = client.patch(f"/orders/{order['id']}", json={"shipping_date": "2000-01-01T00:00:00Z"})

    assert response.status_code == 422
    assert error_types(response) == ["shipping_before_order"]


# --- Delete -----------------------------------------------------------------------------------


def test_delete_removes_order_and_frees_product(
    client: TestClient, order: dict[str, Any], widget: dict[str, Any]
) -> None:
    response = client.delete(f"/orders/{order['id']}")

    assert response.status_code == 204
    assert client.get(f"/orders/{order['id']}").status_code == 404
    # With its order gone, the product is no longer referenced and can be deleted.
    assert client.delete(f"/products/{widget['id']}").status_code == 204


def test_customer_with_orders_cannot_be_deleted(
    client: TestClient, order: dict[str, Any], ada: dict[str, Any]
) -> None:
    response = client.delete(f"/customers/{ada['id']}")

    assert response.status_code == 409
    assert response.json() == {"detail": "Customer has orders and can't be deleted"}


def test_ordered_product_cannot_be_deleted(
    client: TestClient, order: dict[str, Any], widget: dict[str, Any]
) -> None:
    response = client.delete(f"/products/{widget['id']}")

    assert response.status_code == 409
    assert response.json() == {"detail": "Product has been ordered and can't be deleted"}


# --- Missing and invalid ids ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "body"),
    [
        ("get", None),
        ("put", {"customer_id": 1, "items": [{"product_id": 1, "quantity": 1}]}),
        ("patch", {"shipping_date": None}),
        ("delete", None),
    ],
)
def test_missing_order_returns_404(client: TestClient, method: str, body: dict[str, Any] | None) -> None:
    response = client.request(method, "/orders/999", json=body)

    assert response.status_code == 404
    assert response.json() == {"detail": "Order not found"}


@pytest.mark.parametrize("order_id", ["0", "-1", "abc", "2147483648"])
def test_invalid_id_returns_422(client: TestClient, order_id: str) -> None:
    assert client.get(f"/orders/{order_id}").status_code == 422
