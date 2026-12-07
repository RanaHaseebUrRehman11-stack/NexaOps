"""Service-category CRUD, isolation, and validation tests (Phase 3)."""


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


def create_business(client, owner, name="Category Biz"):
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


def create_category(client, user, business_id, name="Haircuts", **extra):
    return client.post(
        f"/businesses/{business_id}/service-categories",
        json={"name": name, **extra},
        headers=bearer(user),
    )


def create_service(client, user, business_id, category_id, name="Cut"):
    return client.post(
        f"/businesses/{business_id}/services",
        json={
            "category_id": category_id,
            "name": name,
            "duration_minutes": 30,
            "price": "20.00",
        },
        headers=bearer(user),
    )


def test_create_and_read_category(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner)

    created = create_category(
        client,
        owner,
        business["id"],
        "Haircuts",
        description="All haircut services",
    )
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "Haircuts"
    assert body["is_active"] is True
    assert body["business_id"] == business["id"]

    fetched = client.get(
        f"/businesses/{business['id']}/service-categories/{body['id']}",
        headers=bearer(owner),
    )
    assert fetched.status_code == 200
    assert fetched.json()["description"] == "All haircut services"


def test_staff_can_create_category_customer_cannot(client):
    owner = register(client, "owner@example.com", "Owner")
    staff = register(client, "staff@example.com", "Staff")
    customer = register(client, "customer@example.com", "Customer")
    business = create_business(client, owner)
    add_member(client, owner, business["id"], "staff@example.com", "STAFF")
    add_member(client, owner, business["id"], "customer@example.com", "CUSTOMER")

    staff_response = create_category(client, staff, business["id"], "Staff Cat")
    customer_response = create_category(
        client, customer, business["id"], "Customer Cat"
    )

    assert staff_response.status_code == 201
    assert customer_response.status_code == 403


def test_non_member_cannot_list_categories(client):
    owner = register(client, "owner@example.com", "Owner")
    outsider = register(client, "outsider@example.com", "Outsider")
    business = create_business(client, owner)

    response = client.get(
        f"/businesses/{business['id']}/service-categories",
        headers=bearer(outsider),
    )

    assert response.status_code == 404


def test_list_and_filter_categories(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner)
    create_category(client, owner, business["id"], "Active Cat")
    inactive = create_category(client, owner, business["id"], "Inactive Cat").json()
    client.patch(
        f"/businesses/{business['id']}/service-categories/{inactive['id']}",
        json={"is_active": False},
        headers=bearer(owner),
    )

    all_response = client.get(
        f"/businesses/{business['id']}/service-categories",
        headers=bearer(owner),
    )
    active_response = client.get(
        f"/businesses/{business['id']}/service-categories",
        params={"is_active": "true"},
        headers=bearer(owner),
    )

    assert all_response.status_code == 200
    assert len(all_response.json()) == 2
    assert [row["name"] for row in active_response.json()] == ["Active Cat"]


def test_duplicate_category_name_is_case_insensitive(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner)
    create_category(client, owner, business["id"], "Haircuts")

    response = create_category(client, owner, business["id"], "HAIRCUTS")

    assert response.status_code == 409


def test_update_category(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner)
    category = create_category(client, owner, business["id"]).json()

    response = client.patch(
        f"/businesses/{business['id']}/service-categories/{category['id']}",
        json={"name": "Coloring", "description": "Dye jobs", "is_active": False},
        headers=bearer(owner),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Coloring"
    assert body["description"] == "Dye jobs"
    assert body["is_active"] is False


def test_empty_category_update_is_rejected(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner)
    category = create_category(client, owner, business["id"]).json()

    response = client.patch(
        f"/businesses/{business['id']}/service-categories/{category['id']}",
        json={},
        headers=bearer(owner),
    )

    assert response.status_code == 422


def test_blank_category_name_is_rejected(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner)

    response = create_category(client, owner, business["id"], "   ")

    assert response.status_code == 422


def test_cross_tenant_category_access_is_404(client):
    owner_a = register(client, "a@example.com", "A")
    owner_b = register(client, "b@example.com", "B")
    business_a = create_business(client, owner_a, "A Biz")
    business_b = create_business(client, owner_b, "B Biz")
    category_b = create_category(client, owner_b, business_b["id"]).json()

    get_response = client.get(
        f"/businesses/{business_a['id']}/service-categories/{category_b['id']}",
        headers=bearer(owner_a),
    )
    patch_response = client.patch(
        f"/businesses/{business_a['id']}/service-categories/{category_b['id']}",
        json={"name": "Hijacked"},
        headers=bearer(owner_a),
    )
    delete_response = client.delete(
        f"/businesses/{business_a['id']}/service-categories/{category_b['id']}",
        headers=bearer(owner_a),
    )

    assert get_response.status_code == 404
    assert patch_response.status_code == 404
    assert delete_response.status_code == 404


def test_delete_empty_category(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner)
    category = create_category(client, owner, business["id"]).json()

    delete_response = client.delete(
        f"/businesses/{business['id']}/service-categories/{category['id']}",
        headers=bearer(owner),
    )
    get_response = client.get(
        f"/businesses/{business['id']}/service-categories/{category['id']}",
        headers=bearer(owner),
    )

    assert delete_response.status_code == 204
    assert get_response.status_code == 404


def test_delete_category_with_services_is_blocked(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner)
    category = create_category(client, owner, business["id"]).json()
    assert create_service(
        client, owner, business["id"], category["id"]
    ).status_code == 201

    response = client.delete(
        f"/businesses/{business['id']}/service-categories/{category['id']}",
        headers=bearer(owner),
    )

    assert response.status_code == 409
    assert "still has services" in response.json()["detail"]


def test_cross_business_category_cannot_be_used_for_service(client):
    owner_a = register(client, "a@example.com", "A")
    owner_b = register(client, "b@example.com", "B")
    business_a = create_business(client, owner_a, "A Biz")
    business_b = create_business(client, owner_b, "B Biz")
    category_b = create_category(client, owner_b, business_b["id"]).json()

    response = create_service(
        client,
        owner_a,
        business_a["id"],
        category_b["id"],
    )

    assert response.status_code == 422
