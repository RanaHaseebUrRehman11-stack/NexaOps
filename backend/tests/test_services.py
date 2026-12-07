"""Service CRUD, pricing, duration, and isolation tests (Phase 3)."""

from decimal import Decimal


def register(client, email, full_name="User"):
    response = client.post(
        "/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": "securepass123",
        },
    )
    assert response.status_code == 201
    return response


def bearer(response) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {response.json()['tokens']['access_token']}"
    }


def create_business(client, owner, name="Service Biz"):
    response = client.post(
        "/businesses",
        json={"name": name},
        headers=bearer(owner),
    )
    assert response.status_code == 201
    return response.json()


def add_member(client, owner, business_id, email, role="STAFF"):
    response = client.post(
        f"/businesses/{business_id}/members",
        json={"email": email, "role": role},
        headers=bearer(owner),
    )
    assert response.status_code == 201


def create_category(client, user, business_id, name="Haircuts"):
    response = client.post(
        f"/businesses/{business_id}/service-categories",
        json={"name": name},
        headers=bearer(user),
    )
    assert response.status_code == 201
    return response.json()


def create_service(client, user, business_id, category_id, **overrides):
    payload = {
        "category_id": category_id,
        "name": "Standard Cut",
        "description": "A standard haircut",
        "duration_minutes": 30,
        "price": "20.00",
        "currency": "USD",
        **overrides,
    }
    return client.post(
        f"/businesses/{business_id}/services",
        json=payload,
        headers=bearer(user),
    )


def setup(client, email="owner@example.com", business_name="Service Biz"):
    owner = register(client, email, "Owner")
    business = create_business(client, owner, business_name)
    category = create_category(client, owner, business["id"])
    return owner, business, category


def test_create_and_read_service(client):
    owner, business, category = setup(client)

    response = create_service(client, owner, business["id"], category["id"])

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Standard Cut"
    assert body["duration_minutes"] == 30
    assert Decimal(str(body["price"])) == Decimal("20.00")
    assert body["currency"] == "USD"
    assert body["category"]["id"] == category["id"]

    fetched = client.get(
        f"/businesses/{business['id']}/services/{body['id']}",
        headers=bearer(owner),
    )
    assert fetched.status_code == 200
    assert fetched.json()["id"] == body["id"]


def test_staff_can_create_customer_cannot(client):
    owner, business, category = setup(client)
    staff = register(client, "staff@example.com", "Staff")
    customer = register(client, "customer@example.com", "Customer")
    add_member(client, owner, business["id"], "staff@example.com")
    add_member(client, owner, business["id"], "customer@example.com", "CUSTOMER")

    staff_response = create_service(
        client, staff, business["id"], category["id"], name="Staff Service"
    )
    customer_response = create_service(
        client, customer, business["id"], category["id"], name="Customer Service"
    )
    read_response = client.get(
        f"/businesses/{business['id']}/services",
        headers=bearer(customer),
    )

    assert staff_response.status_code == 201
    assert customer_response.status_code == 403
    assert read_response.status_code == 200


def test_non_member_cannot_access_services(client):
    owner, business, category = setup(client)
    outsider = register(client, "outsider@example.com", "Outsider")
    service = create_service(client, owner, business["id"], category["id"]).json()

    list_response = client.get(
        f"/businesses/{business['id']}/services",
        headers=bearer(outsider),
    )
    get_response = client.get(
        f"/businesses/{business['id']}/services/{service['id']}",
        headers=bearer(outsider),
    )

    assert list_response.status_code == 404
    assert get_response.status_code == 404


def test_list_services_and_filter(client):
    owner, business, category = setup(client)
    create_service(client, owner, business["id"], category["id"], name="Active One")
    inactive = create_service(
        client, owner, business["id"], category["id"], name="Inactive One"
    ).json()
    client.patch(
        f"/businesses/{business['id']}/services/{inactive['id']}",
        json={"is_active": False},
        headers=bearer(owner),
    )

    all_response = client.get(
        f"/businesses/{business['id']}/services",
        headers=bearer(owner),
    )
    active_response = client.get(
        f"/businesses/{business['id']}/services",
        params={"is_active": "true"},
        headers=bearer(owner),
    )
    category_response = client.get(
        f"/businesses/{business['id']}/services",
        params={"category_id": category["id"]},
        headers=bearer(owner),
    )

    assert len(all_response.json()) == 2
    assert [row["name"] for row in active_response.json()] == ["Active One"]
    assert len(category_response.json()) == 2


def test_update_price_endpoint(client):
    owner, business, category = setup(client)
    service = create_service(client, owner, business["id"], category["id"]).json()

    response = client.patch(
        f"/businesses/{business['id']}/services/{service['id']}/price",
        json={"price": "35.75"},
        headers=bearer(owner),
    )

    assert response.status_code == 200
    assert Decimal(str(response.json()["price"])) == Decimal("35.75")


def test_update_duration_endpoint(client):
    owner, business, category = setup(client)
    service = create_service(client, owner, business["id"], category["id"]).json()

    response = client.patch(
        f"/businesses/{business['id']}/services/{service['id']}/duration",
        json={"duration_minutes": 90},
        headers=bearer(owner),
    )

    assert response.status_code == 200
    assert response.json()["duration_minutes"] == 90


def test_invalid_price_is_rejected(client):
    owner, business, category = setup(client)

    negative = create_service(
        client, owner, business["id"], category["id"], price="-1.00"
    )
    too_many_decimals = create_service(
        client, owner, business["id"], category["id"], name="X", price="1.234"
    )
    negative_update = client.patch(
        f"/businesses/{business['id']}/services/1/price",
        json={"price": "-5.00"},
        headers=bearer(owner),
    )

    assert negative.status_code == 422
    assert too_many_decimals.status_code == 422
    assert negative_update.status_code == 422


def test_invalid_duration_is_rejected(client):
    owner, business, category = setup(client)

    zero = create_service(
        client, owner, business["id"], category["id"], duration_minutes=0
    )
    too_long = create_service(
        client, owner, business["id"], category["id"], name="Y", duration_minutes=1441
    )

    assert zero.status_code == 422
    assert too_long.status_code == 422


def test_invalid_currency_is_rejected(client):
    owner, business, category = setup(client)

    short = create_service(
        client, owner, business["id"], category["id"], currency="US"
    )
    long = create_service(
        client, owner, business["id"], category["id"], name="Z", currency="USDX"
    )

    assert short.status_code == 422
    assert long.status_code == 422


def test_currency_is_normalized_to_uppercase(client):
    owner, business, category = setup(client)

    response = create_service(
        client, owner, business["id"], category["id"], currency="eur"
    )

    assert response.status_code == 201
    assert response.json()["currency"] == "EUR"


def test_missing_category_is_rejected(client):
    owner, business, _ = setup(client)

    response = create_service(client, owner, business["id"], 999999)

    assert response.status_code == 422


def test_duplicate_service_name_is_case_insensitive(client):
    owner, business, category = setup(client)
    create_service(client, owner, business["id"], category["id"], name="Wash")

    response = create_service(
        client, owner, business["id"], category["id"], name="WASH"
    )

    assert response.status_code == 409


def test_update_service_can_move_category_and_deactivate(client):
    owner, business, category = setup(client)
    other_category = create_category(client, owner, business["id"], "Coloring")
    service = create_service(client, owner, business["id"], category["id"]).json()

    response = client.patch(
        f"/businesses/{business['id']}/services/{service['id']}",
        json={"category_id": other_category["id"], "is_active": False},
        headers=bearer(owner),
    )

    assert response.status_code == 200
    assert response.json()["category"]["id"] == other_category["id"]
    assert response.json()["is_active"] is False


def test_update_with_cross_tenant_category_is_rejected(client):
    owner_a, business_a, category_a = setup(client, "a@example.com", "A Biz")
    owner_b, business_b, category_b = setup(client, "b@example.com", "B Biz")
    service = create_service(
        client, owner_a, business_a["id"], category_a["id"]
    ).json()

    response = client.patch(
        f"/businesses/{business_a['id']}/services/{service['id']}",
        json={"category_id": category_b["id"]},
        headers=bearer(owner_a),
    )

    assert response.status_code == 422


def test_cross_tenant_service_access_is_404(client):
    owner_a, business_a, category_a = setup(client, "a@example.com", "A Biz")
    owner_b, business_b, _ = setup(client, "b@example.com", "B Biz")
    service_a = create_service(
        client, owner_a, business_a["id"], category_a["id"]
    ).json()

    get_response = client.get(
        f"/businesses/{business_b['id']}/services/{service_a['id']}",
        headers=bearer(owner_b),
    )
    patch_response = client.patch(
        f"/businesses/{business_b['id']}/services/{service_a['id']}",
        json={"name": "Hijacked"},
        headers=bearer(owner_b),
    )
    delete_response = client.delete(
        f"/businesses/{business_b['id']}/services/{service_a['id']}",
        headers=bearer(owner_b),
    )
    price_response = client.patch(
        f"/businesses/{business_b['id']}/services/{service_a['id']}/price",
        json={"price": "1.00"},
        headers=bearer(owner_b),
    )

    assert get_response.status_code == 404
    assert patch_response.status_code == 404
    assert delete_response.status_code == 404
    assert price_response.status_code == 404


def test_delete_service(client):
    owner, business, category = setup(client)
    service = create_service(client, owner, business["id"], category["id"]).json()

    response = client.delete(
        f"/businesses/{business['id']}/services/{service['id']}",
        headers=bearer(owner),
    )

    assert response.status_code == 204
    assert (
        client.get(
            f"/businesses/{business['id']}/services/{service['id']}",
            headers=bearer(owner),
        ).status_code
        == 404
    )
