from typing import Any

import pytest
from fastapi.testclient import TestClient

WIDGET = {
    "name": "Widget",
    "description": "A small widget",
    "price": 9.99,
    "is_available": True,
}
GADGET = {
    "name": "Gadget",
    "description": "A useful gadget",
    "price": 24.5,
    "is_available": False,
}


def create(client: TestClient, data: dict[str, Any]) -> dict[str, Any]:
    response = client.post("/products", json=data)
    assert response.status_code == 201, response.text
    return response.json()


def test_list_is_empty_initially(client: TestClient) -> None:
    response = client.get("/products")

    assert response.status_code == 200
    assert response.json() == []


def test_create_returns_product(client: TestClient) -> None:
    body = create(client, WIDGET)

    assert body["id"] == 1
    assert {k: body[k] for k in WIDGET} == WIDGET
    assert body["created_time"].endswith("Z")
    assert body["last_modified_time"] >= body["created_time"]


def test_list_returns_products_in_id_order(client: TestClient) -> None:
    create(client, WIDGET)
    create(client, GADGET)

    response = client.get("/products")

    assert [p["name"] for p in response.json()] == ["Widget", "Gadget"]


def test_get_returns_product(client: TestClient) -> None:
    created = create(client, WIDGET)

    response = client.get(f"/products/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


def test_create_rejects_duplicate_name(client: TestClient) -> None:
    create(client, WIDGET)

    response = client.post("/products", json=GADGET | {"name": "Widget"})

    assert response.status_code == 409
    assert response.json() == {"detail": "A product with that name already exists"}


@pytest.mark.parametrize(
    "data",
    [
        {k: v for k, v in WIDGET.items() if k != "price"},
        WIDGET | {"price": -1},
        WIDGET | {"name": ""},
        WIDGET | {"is_available": None},
    ],
)
def test_create_rejects_invalid_data(client: TestClient, data: dict[str, Any]) -> None:
    assert client.post("/products", json=data).status_code == 422


def test_create_rejects_non_finite_price(client: TestClient) -> None:
    # Sent as raw JSON, because the JSON standard has no Infinity and httpx won't encode it.
    body = '{"name": "Widget", "description": "", "price": Infinity, "is_available": true}'

    response = client.post("/products", content=body, headers={"content-type": "application/json"})

    assert response.status_code == 422


def test_replace_overwrites_all_fields(client: TestClient) -> None:
    created = create(client, WIDGET)

    response = client.put(f"/products/{created['id']}", json=GADGET)

    assert response.status_code == 200
    body = response.json()
    assert {k: body[k] for k in GADGET} == GADGET
    assert body["created_time"] == created["created_time"]
    assert body["last_modified_time"] > created["last_modified_time"]


def test_replace_requires_every_field(client: TestClient) -> None:
    created = create(client, WIDGET)

    response = client.put(f"/products/{created['id']}", json={"price": 1})

    assert response.status_code == 422


def test_replace_rejects_name_of_another_product(client: TestClient) -> None:
    create(client, WIDGET)
    gadget = create(client, GADGET)

    response = client.put(f"/products/{gadget['id']}", json=GADGET | {"name": "Widget"})

    assert response.status_code == 409


def test_patch_changes_only_sent_fields(client: TestClient) -> None:
    created = create(client, WIDGET)

    response = client.patch(f"/products/{created['id']}", json={"price": 7.25})

    assert response.status_code == 200
    body = response.json()
    assert body["price"] == 7.25
    assert body["name"] == "Widget"
    assert body["is_available"] is True


def test_patch_can_mark_unavailable(client: TestClient) -> None:
    created = create(client, WIDGET)

    response = client.patch(f"/products/{created['id']}", json={"is_available": False})

    assert response.json()["is_available"] is False


def test_patch_rejects_null(client: TestClient) -> None:
    created = create(client, WIDGET)

    response = client.patch(f"/products/{created['id']}", json={"price": None})

    assert response.status_code == 422


def test_patch_rejects_name_of_another_product(client: TestClient) -> None:
    create(client, WIDGET)
    gadget = create(client, GADGET)

    response = client.patch(f"/products/{gadget['id']}", json={"name": "Widget"})

    assert response.status_code == 409


def test_delete_removes_product(client: TestClient) -> None:
    created = create(client, WIDGET)

    response = client.delete(f"/products/{created['id']}")

    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/products/{created['id']}").status_code == 404


@pytest.mark.parametrize(
    ("method", "body"),
    [("get", None), ("put", GADGET), ("patch", {"price": 1}), ("delete", None)],
)
def test_missing_product_returns_404(client: TestClient, method: str, body: dict[str, Any] | None) -> None:
    response = client.request(method, "/products/999", json=body)

    assert response.status_code == 404
    assert response.json() == {"detail": "Product not found"}


@pytest.mark.parametrize("product_id", ["0", "-1", "abc", "2147483648"])
def test_invalid_id_returns_422(client: TestClient, product_id: str) -> None:
    assert client.get(f"/products/{product_id}").status_code == 422
