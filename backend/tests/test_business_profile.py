"""Business profile, slug, and authorization tests (Phase 3)."""

from sqlalchemy.orm import Session

from app.models import Business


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


def create_business(client, user_response, name="Profile Biz", **extra):
    payload = {"name": name, **extra}
    return client.post("/businesses", json=payload, headers=bearer(user_response))


def test_create_business_with_full_profile(client):
    owner = register(client, "owner@example.com", "Owner")

    response = create_business(
        client,
        owner,
        "Sunrise Gym",
        description="Neighborhood gym",
        category="gym",
        email="hello@sunrise.example",
        phone="+1 (555) 123-4567",
        website="https://sunrise.example",
        address="1 Main Street",
        city="Springfield",
        country="US",
        logo_url="https://sunrise.example/logo.png",
        timezone="America/New_York",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Sunrise Gym"
    assert body["slug"] == "sunrise-gym"
    assert body["category"] == "gym"
    assert body["email"] == "hello@sunrise.example"
    assert body["timezone"] == "America/New_York"
    assert body["is_active"] is True
    assert body["role"] == "BUSINESS_OWNER"


def test_slug_is_auto_generated_and_unique(client):
    owner = register(client, "owner@example.com", "Owner")

    first = create_business(client, owner, "Same Name").json()
    second = create_business(client, owner, "Same Name").json()

    assert first["slug"] == "same-name"
    assert second["slug"] == "same-name-2"
    assert first["slug"] != second["slug"]


def test_duplicate_explicit_slug_rejected(client):
    owner = register(client, "owner@example.com", "Owner")
    assert create_business(client, owner, "First", slug="my-shop").status_code == 201

    response = create_business(client, owner, "Second", slug="my-shop")

    assert response.status_code == 409


def test_invalid_slug_and_timezone_are_rejected(client):
    owner = register(client, "owner@example.com", "Owner")

    bad_slug = create_business(client, owner, "Biz", slug="Not Valid!")
    bad_timezone = create_business(client, owner, "Biz", timezone="Mars/Olympus")

    assert bad_slug.status_code == 422
    assert bad_timezone.status_code == 422


def test_invalid_website_and_phone_are_rejected(client):
    owner = register(client, "owner@example.com", "Owner")

    bad_website = create_business(client, owner, "Biz", website="not-a-url")
    bad_phone = create_business(client, owner, "Biz", phone="abc")

    assert bad_website.status_code == 422
    assert bad_phone.status_code == 422


def test_owner_can_update_all_profile_sections(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner).json()

    response = client.patch(
        f"/businesses/{business['id']}",
        json={
            "name": "Updated Name",
            "description": "Updated description",
            "category": "salon",
            "email": "new@example.com",
            "phone": "+1 555 0000",
            "website": "https://updated.example",
            "address": "2 New Street",
            "city": "New City",
            "country": "CA",
            "logo_url": "https://updated.example/logo.png",
            "timezone": "Europe/London",
        },
        headers=bearer(owner),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Updated Name"
    assert body["category"] == "salon"
    assert body["address"] == "2 New Street"
    assert body["timezone"] == "Europe/London"


def test_update_to_taken_slug_is_rejected(client):
    owner = register(client, "owner@example.com", "Owner")
    create_business(client, owner, "First", slug="first-slug")
    second = create_business(client, owner, "Second").json()

    response = client.patch(
        f"/businesses/{second['id']}",
        json={"slug": "first-slug"},
        headers=bearer(owner),
    )

    assert response.status_code == 409


def test_empty_update_is_rejected(client):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner).json()

    response = client.patch(
        f"/businesses/{business['id']}",
        json={},
        headers=bearer(owner),
    )

    assert response.status_code == 422


def test_non_owner_cannot_update_profile(client, db_session: Session):
    owner = register(client, "owner@example.com", "Owner")
    staff = register(client, "staff@example.com", "Staff")
    customer = register(client, "customer@example.com", "Customer")
    outsider = register(client, "outsider@example.com", "Outsider")
    business = create_business(client, owner).json()

    for user, role in ((staff, "STAFF"), (customer, "CUSTOMER")):
        add = client.post(
            f"/businesses/{business['id']}/members",
            json={"email": user.json()["user"]["email"], "role": role},
            headers=bearer(owner),
        )
        assert add.status_code == 201

    staff_response = client.patch(
        f"/businesses/{business['id']}",
        json={"description": "Hijack"},
        headers=bearer(staff),
    )
    customer_response = client.patch(
        f"/businesses/{business['id']}",
        json={"description": "Hijack"},
        headers=bearer(customer),
    )
    outsider_response = client.patch(
        f"/businesses/{business['id']}",
        json={"description": "Hijack"},
        headers=bearer(outsider),
    )

    assert staff_response.status_code == 403
    assert customer_response.status_code == 403
    assert outsider_response.status_code == 404


def test_owner_can_deactivate_and_reactivate_business(client, db_session: Session):
    owner = register(client, "owner@example.com", "Owner")
    business = create_business(client, owner).json()
    business_id = business["id"]

    deactivate = client.patch(
        f"/businesses/{business_id}/status",
        json={"is_active": False},
        headers=bearer(owner),
    )
    assert deactivate.status_code == 200
    assert deactivate.json()["is_active"] is False

    stored = db_session.get(Business, business_id)
    db_session.refresh(stored)
    assert stored.is_active is False

    reactivate = client.patch(
        f"/businesses/{business_id}/status",
        json={"is_active": True},
        headers=bearer(owner),
    )
    assert reactivate.status_code == 200
    assert reactivate.json()["is_active"] is True


def test_staff_cannot_change_business_status(client):
    owner = register(client, "owner@example.com", "Owner")
    staff = register(client, "staff@example.com", "Staff")
    business = create_business(client, owner).json()
    client.post(
        f"/businesses/{business['id']}/members",
        json={"email": "staff@example.com", "role": "STAFF"},
        headers=bearer(owner),
    )

    response = client.patch(
        f"/businesses/{business['id']}/status",
        json={"is_active": False},
        headers=bearer(staff),
    )

    assert response.status_code == 403


def test_profile_lists_are_tenant_scoped(client, db_session: Session):
    owner_a = register(client, "a@example.com", "A")
    owner_b = register(client, "b@example.com", "B")
    business_a = create_business(client, owner_a, "A Biz").json()
    business_b = create_business(client, owner_b, "B Biz").json()

    response = client.get(
        f"/businesses/{business_b['id']}",
        headers=bearer(owner_a),
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Business not found."}
    assert business_a["id"] != business_b["id"]
