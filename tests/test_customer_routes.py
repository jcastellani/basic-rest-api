from typing import Any

import pytest
from fastapi.testclient import TestClient

ADA = {
    "given_name": "Ada",
    "family_name": "Lovelace",
    "email_address": "ada@example.com",
    "phone_number": "+44 20 7946 0000",
}
GRACE = {
    "given_name": "Grace",
    "family_name": "Hopper",
    "email_address": "grace@example.com",
}


def create(client: TestClient, data: dict[str, Any]) -> dict[str, Any]:
    response = client.post("/customers", json=data)
    assert response.status_code == 201, response.text
    return response.json()


def test_list_is_empty_initially(client: TestClient) -> None:
    response = client.get("/customers")

    assert response.status_code == 200
    assert response.json() == []


def test_create_returns_customer(client: TestClient) -> None:
    body = create(client, ADA)

    assert body["id"] == 1
    assert body["given_name"] == "Ada"
    assert body["phone_number"] == "tel:+44-20-7946-0000"
    assert body["created_time"].endswith("Z")
    assert body["last_modified_time"] >= body["created_time"]


def test_list_returns_customers_in_id_order(client: TestClient) -> None:
    create(client, ADA)
    create(client, GRACE)

    response = client.get("/customers")

    assert [c["given_name"] for c in response.json()] == ["Ada", "Grace"]


def test_get_returns_customer(client: TestClient) -> None:
    created = create(client, ADA)

    response = client.get(f"/customers/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


def test_create_rejects_duplicate_email_ignoring_case(client: TestClient) -> None:
    create(client, ADA)

    response = client.post("/customers", json=GRACE | {"email_address": "ADA@example.com"})

    assert response.status_code == 409
    assert response.json() == {"detail": "A customer with that email address already exists"}


@pytest.mark.parametrize(
    "data",
    [
        {k: v for k, v in ADA.items() if k != "email_address"},
        ADA | {"email_address": "not-an-email"},
        ADA | {"given_name": ""},
        ADA | {"phone_number": "12345"},
    ],
)
def test_create_rejects_invalid_data(client: TestClient, data: dict[str, Any]) -> None:
    assert client.post("/customers", json=data).status_code == 422


def test_replace_overwrites_all_fields(client: TestClient) -> None:
    created = create(client, ADA)

    response = client.put(f"/customers/{created['id']}", json=GRACE)

    assert response.status_code == 200
    body = response.json()
    assert body["given_name"] == "Grace"
    # Omitted from a PUT, so it's cleared rather than kept.
    assert body["phone_number"] is None
    assert body["created_time"] == created["created_time"]
    assert body["last_modified_time"] > created["last_modified_time"]


def test_replace_requires_every_required_field(client: TestClient) -> None:
    created = create(client, ADA)

    response = client.put(f"/customers/{created['id']}", json={"given_name": "Augusta"})

    assert response.status_code == 422


def test_replace_rejects_email_of_another_customer(client: TestClient) -> None:
    create(client, ADA)
    grace = create(client, GRACE)

    response = client.put(f"/customers/{grace['id']}", json=GRACE | {"email_address": ADA["email_address"]})

    assert response.status_code == 409


def test_patch_changes_only_sent_fields(client: TestClient) -> None:
    created = create(client, ADA)

    response = client.patch(f"/customers/{created['id']}", json={"given_name": "Augusta"})

    assert response.status_code == 200
    body = response.json()
    assert body["given_name"] == "Augusta"
    assert body["family_name"] == "Lovelace"
    assert body["phone_number"] == created["phone_number"]


def test_patch_can_clear_phone_number(client: TestClient) -> None:
    created = create(client, ADA)

    response = client.patch(f"/customers/{created['id']}", json={"phone_number": None})

    assert response.status_code == 200
    assert response.json()["phone_number"] is None


def test_patch_rejects_null_for_required_field(client: TestClient) -> None:
    created = create(client, ADA)

    response = client.patch(f"/customers/{created['id']}", json={"family_name": None})

    assert response.status_code == 422


def test_patch_rejects_email_of_another_customer(client: TestClient) -> None:
    create(client, ADA)
    grace = create(client, GRACE)

    response = client.patch(f"/customers/{grace['id']}", json={"email_address": "Ada@Example.com"})

    assert response.status_code == 409


def test_patch_allows_changing_case_of_own_email(client: TestClient) -> None:
    created = create(client, ADA)

    response = client.patch(f"/customers/{created['id']}", json={"email_address": "ADA@example.com"})

    assert response.status_code == 200
    assert response.json()["email_address"] == "ADA@example.com"


def test_delete_removes_customer(client: TestClient) -> None:
    created = create(client, ADA)

    response = client.delete(f"/customers/{created['id']}")

    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/customers/{created['id']}").status_code == 404


@pytest.mark.parametrize(
    ("method", "body"),
    [("get", None), ("put", GRACE), ("patch", {"given_name": "X"}), ("delete", None)],
)
def test_missing_customer_returns_404(client: TestClient, method: str, body: dict[str, Any] | None) -> None:
    response = client.request(method, "/customers/999", json=body)

    assert response.status_code == 404
    assert response.json() == {"detail": "Customer not found"}


@pytest.mark.parametrize("customer_id", ["0", "-1", "abc", "2147483648"])
def test_invalid_id_returns_422(client: TestClient, customer_id: str) -> None:
    assert client.get(f"/customers/{customer_id}").status_code == 422
