"""Business dashboard statistics and authorization tests (Phase 3)."""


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


def create_business(client, owner, name="Dashboard Biz"):
    response = client.post(
        "/businesses",
        json={"name": name},
        headers=bearer(owner),
    )
    assert response.status_code == 201
    return response.json()


def add_member(client, owner, business_id, email, role="STAFF", status="ACTIVE"):
    response = client.post(
        f"/businesses/{business_id}/members",
        json={"email": email, "role": role, "status": status},
        headers=bearer(owner),
    )
    assert response.status_code == 201
    return response.json()


def create_category(client, owner, business_id, name):
    response = client.post(
        f"/businesses/{business_id}/service-categories",
        json={"name": name},
        headers=bearer(owner),
    )
    assert response.status_code == 201
    return response.json()


def create_service(client, owner, business_id, category_id, name):
    response = client.post(
        f"/businesses/{business_id}/services",
        json={
            "category_id": category_id,
            "name": name,
            "duration_minutes": 30,
            "price": "10.00",
        },
        headers=bearer(owner),
    )
    assert response.status_code == 201
    return response.json()


def put_week(client, owner, business_id, closed_days=(5, 6)):
    hours = [
        {
            "day_of_week": day,
            "is_closed": day in closed_days,
            "open_time": None if day in closed_days else "09:00:00",
            "close_time": None if day in closed_days else "17:00:00",
        }
        for day in range(7)
    ]
    return client.put(
        f"/businesses/{business_id}/operating-hours",
        json={"hours": hours},
        headers=bearer(owner),
    )


def test_dashboard_for_new_business(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner, "Fresh Biz")

    response = client.get(
        f"/businesses/{business['id']}/dashboard",
        headers=bearer(owner),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["business"]["id"] == business["id"]
    assert body["business"]["name"] == "Fresh Biz"
    assert body["active_staff"] == 1
    assert body["total_staff"] == 1
    assert body["active_service_categories"] == 0
    assert body["total_service_categories"] == 0
    assert body["active_services"] == 0
    assert body["total_services"] == 0
    assert body["open_days_per_week"] == 0


def test_dashboard_reflects_operational_data(client):
    owner = register(client, "owner@example.com", "Owner")
    register(client, "staff@example.com", "Staff")
    register(client, "suspended@example.com", "Suspended")
    business = create_business(client, owner)
    business_id = business["id"]

    add_member(client, owner, business_id, "staff@example.com")
    suspended_membership = add_member(
        client, owner, business_id, "suspended@example.com"
    )
    client.patch(
        f"/businesses/{business_id}/members/{suspended_membership['user_id']}",
        json={"status": "SUSPENDED"},
        headers=bearer(owner),
    )

    active_category = create_category(client, owner, business_id, "Active Cat")
    inactive_category = create_category(client, owner, business_id, "Inactive Cat")
    client.patch(
        f"/businesses/{business_id}/service-categories/{inactive_category['id']}",
        json={"is_active": False},
        headers=bearer(owner),
    )

    create_service(client, owner, business_id, active_category["id"], "Active Service")
    inactive_service = create_service(
        client, owner, business_id, active_category["id"], "Inactive Service"
    )
    client.patch(
        f"/businesses/{business_id}/services/{inactive_service['id']}",
        json={"is_active": False},
        headers=bearer(owner),
    )

    assert put_week(client, owner, business_id, closed_days=(5, 6)).status_code == 200

    response = client.get(
        f"/businesses/{business_id}/dashboard",
        headers=bearer(owner),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["active_staff"] == 2
    assert body["total_staff"] == 3
    assert body["active_service_categories"] == 1
    assert body["total_service_categories"] == 2
    assert body["active_services"] == 1
    assert body["total_services"] == 2
    assert body["open_days_per_week"] == 5


def test_staff_can_read_dashboard(client):
    owner = register(client, "owner@example.com", "Owner")
    staff = register(client, "staff@example.com", "Staff")
    business = create_business(client, owner)
    add_member(client, owner, business["id"], "staff@example.com")

    response = client.get(
        f"/businesses/{business['id']}/dashboard",
        headers=bearer(staff),
    )

    assert response.status_code == 200


def test_customer_cannot_read_dashboard(client):
    owner = register(client, "owner@example.com", "Owner")
    customer = register(client, "customer@example.com", "Customer")
    business = create_business(client, owner)
    add_member(client, owner, business["id"], "customer@example.com", "CUSTOMER")

    response = client.get(
        f"/businesses/{business['id']}/dashboard",
        headers=bearer(customer),
    )

    assert response.status_code == 403


def test_non_member_cannot_read_dashboard(client):
    owner = register(client, "owner@example.com", "Owner")
    outsider = register(client, "outsider@example.com", "Outsider")
    business = create_business(client, owner)

    response = client.get(
        f"/businesses/{business['id']}/dashboard",
        headers=bearer(outsider),
    )

    assert response.status_code == 404


def test_dashboard_is_tenant_scoped(client):
    owner_a = register(client, "a@example.com", "A")
    owner_b = register(client, "b@example.com", "B")
    business_a = create_business(client, owner_a, "A Biz")
    business_b = create_business(client, owner_b, "B Biz")
    create_category(client, owner_b, business_b["id"], "B Only")

    response = client.get(
        f"/businesses/{business_a['id']}/dashboard",
        headers=bearer(owner_a),
    )

    assert response.status_code == 200
    assert response.json()["active_service_categories"] == 0
