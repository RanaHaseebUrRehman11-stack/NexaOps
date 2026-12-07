"""Business operating-hours tests (Phase 3)."""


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


def create_business(client, user_response, name="Hours Biz"):
    response = client.post(
        "/businesses",
        json={"name": name},
        headers=bearer(user_response),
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


def week(open_time="09:00:00", close_time="17:00:00", closed_days=()):
    return {
        "hours": [
            {
                "day_of_week": day,
                "is_closed": day in closed_days,
                "open_time": None if day in closed_days else open_time,
                "close_time": None if day in closed_days else close_time,
            }
            for day in range(7)
        ]
    }


def test_owner_can_set_full_week(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner)

    response = client.put(
        f"/businesses/{business['id']}/operating-hours",
        json=week(closed_days=(5, 6)),
        headers=bearer(owner),
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 7
    assert [row["day_of_week"] for row in body] == list(range(7))
    assert body[5]["is_closed"] is True
    assert body[5]["open_time"] is None
    assert body[0]["open_time"] == "09:00:00"
    assert body[0]["close_time"] == "17:00:00"


def test_operating_hours_are_readable_by_active_customer(client):
    owner = register(client, "owner@example.com", "Owner")
    customer = register(client, "customer@example.com", "Customer")
    business = create_business(client, owner)
    add_member(client, owner, business["id"], "customer@example.com", "CUSTOMER")
    client.put(
        f"/businesses/{business['id']}/operating-hours",
        json=week(),
        headers=bearer(owner),
    )

    response = client.get(
        f"/businesses/{business['id']}/operating-hours",
        headers=bearer(customer),
    )

    assert response.status_code == 200
    assert len(response.json()) == 7


def test_staff_can_update_operating_hours(client):
    owner = register(client, "owner@example.com", "Owner")
    staff = register(client, "staff@example.com", "Staff")
    business = create_business(client, owner)
    add_member(client, owner, business["id"], "staff@example.com", "STAFF")

    response = client.put(
        f"/businesses/{business['id']}/operating-hours",
        json=week(),
        headers=bearer(staff),
    )

    assert response.status_code == 200


def test_customer_cannot_update_operating_hours(client):
    owner = register(client, "owner@example.com", "Owner")
    customer = register(client, "customer@example.com", "Customer")
    business = create_business(client, owner)
    add_member(client, owner, business["id"], "customer@example.com", "CUSTOMER")

    response = client.put(
        f"/businesses/{business['id']}/operating-hours",
        json=week(),
        headers=bearer(customer),
    )

    assert response.status_code == 403


def test_non_member_cannot_read_operating_hours(client):
    owner = register(client, "owner@example.com", "Owner")
    outsider = register(client, "outsider@example.com", "Outsider")
    business = create_business(client, owner)

    response = client.get(
        f"/businesses/{business['id']}/operating-hours",
        headers=bearer(outsider),
    )

    assert response.status_code == 404


def test_invalid_time_range_is_rejected(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner)

    response = client.put(
        f"/businesses/{business['id']}/operating-hours",
        json=week(open_time="18:00:00", close_time="09:00:00"),
        headers=bearer(owner),
    )

    assert response.status_code == 422


def test_missing_day_is_rejected(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner)
    payload = week()
    payload["hours"] = payload["hours"][:6]

    response = client.put(
        f"/businesses/{business['id']}/operating-hours",
        json=payload,
        headers=bearer(owner),
    )

    assert response.status_code == 422


def test_duplicate_day_is_rejected(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner)
    payload = week()
    payload["hours"][1]["day_of_week"] = 0

    response = client.put(
        f"/businesses/{business['id']}/operating-hours",
        json=payload,
        headers=bearer(owner),
    )

    assert response.status_code == 422


def test_replace_updates_existing_rows(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner)
    url = f"/businesses/{business['id']}/operating-hours"

    client.put(url, json=week(open_time="08:00:00"), headers=bearer(owner))
    response = client.put(
        url,
        json=week(open_time="10:30:00", close_time="19:00:00"),
        headers=bearer(owner),
    )

    assert response.status_code == 200
    assert len(response.json()) == 7
    assert response.json()[0]["open_time"] == "10:30:00"
    assert response.json()[0]["close_time"] == "19:00:00"
