"""Platform RBAC and privilege-escalation tests."""

from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models import User, UserRole


def register(client, email="alice@example.com", full_name="Alice Example"):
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


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def access_token(response) -> str:
    return response.json()["tokens"]["access_token"]


def test_users_list_requires_authentication(client):
    response = client.get("/users")

    assert response.status_code == 401


def test_normal_user_cannot_list_users(client):
    user = register(client)

    response = client.get("/users", headers=bearer(access_token(user)))

    assert response.status_code == 403
    assert response.json() == {"detail": "Insufficient permissions."}


def test_normal_user_cannot_search_users_by_email(client):
    user = register(client)

    response = client.get(
        "/users/by-email",
        params={"email": "alice@example.com"},
        headers=bearer(access_token(user)),
    )

    assert response.status_code == 403


def test_normal_user_cannot_read_another_user(client):
    alice = register(client, email="alice@example.com")
    bob = register(client, email="bob@example.com", full_name="Bob")

    response = client.get(
        f"/users/{bob.json()['user']['id']}",
        headers=bearer(access_token(alice)),
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "User not found."}


def test_normal_user_cannot_update_another_user(client):
    alice = register(client, email="alice@example.com")
    bob = register(client, email="bob@example.com", full_name="Bob")

    response = client.patch(
        f"/users/{bob.json()['user']['id']}",
        json={"full_name": "Hijacked"},
        headers=bearer(access_token(alice)),
    )

    assert response.status_code == 404


def test_super_admin_can_list_users(client, super_admin_headers):
    register(client)

    response = client.get("/users", headers=super_admin_headers)

    assert response.status_code == 200
    assert len(response.json()) >= 2


def test_super_admin_can_read_any_user(client, super_admin_headers):
    user = register(client)

    response = client.get(
        f"/users/{user.json()['user']['id']}",
        headers=super_admin_headers,
    )

    assert response.status_code == 200


def test_super_admin_can_search_by_email(client, super_admin_headers):
    register(client)

    response = client.get(
        "/users/by-email",
        params={"email": "alice@example.com"},
        headers=super_admin_headers,
    )

    assert response.status_code == 200


def test_super_admin_can_create_user_via_admin_endpoint(
    client,
    super_admin_headers,
):
    response = client.post(
        "/users",
        json={
            "full_name": "Admin Created",
            "email": "admin-created@example.com",
            "password": "securepass123",
        },
        headers=super_admin_headers,
    )

    assert response.status_code == 201
    assert response.json()["role"] == "CUSTOMER"


def test_normal_user_cannot_create_user_via_admin_endpoint(client):
    user = register(client)

    response = client.post(
        "/users",
        json={
            "full_name": "Should Fail",
            "email": "should-fail@example.com",
            "password": "securepass123",
        },
        headers=bearer(access_token(user)),
    )

    assert response.status_code == 403


def test_super_admin_cannot_assign_platform_role_on_create(
    client,
    super_admin_headers,
):
    response = client.post(
        "/users",
        json={
            "full_name": "Would Be Admin",
            "email": "would-be-admin@example.com",
            "password": "securepass123",
            "role": "SUPER_ADMIN",
        },
        headers=super_admin_headers,
    )

    assert response.status_code == 422


def test_super_admin_can_update_any_user(client, super_admin_headers):
    user = register(client)

    response = client.patch(
        f"/users/{user.json()['user']['id']}",
        json={"full_name": "Renamed By Admin"},
        headers=super_admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["full_name"] == "Renamed By Admin"


def test_super_admin_cannot_bypass_business_membership(
    client,
    super_admin_headers,
):
    owner = register(client, email="owner@example.com", full_name="Owner")
    business = client.post(
        "/businesses",
        json={"name": "Owner Gym"},
        headers=bearer(access_token(owner)),
    )
    assert business.status_code == 201

    response = client.get(
        f"/businesses/{business.json()['id']}",
        headers=super_admin_headers,
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Business not found."}


def test_super_admin_me(client, super_admin):
    response = client.get(
        "/auth/me",
        headers=bearer(create_access_token(super_admin.id)),
    )

    assert response.status_code == 200
    assert response.json()["role"] == "SUPER_ADMIN"


def test_legacy_platform_business_role_grants_nothing(
    client,
    db_session: Session,
):
    owner = register(client, email="owner@example.com", full_name="Owner")
    business = client.post(
        "/businesses",
        json={"name": "Owner Gym"},
        headers=bearer(access_token(owner)),
    )
    assert business.status_code == 201

    legacy = register(client, email="legacy@example.com", full_name="Legacy")
    user = db_session.get(User, legacy.json()["user"]["id"])
    user.role = UserRole.BUSINESS_OWNER
    db_session.commit()

    headers = bearer(access_token(legacy))
    business_response = client.get(
        f"/businesses/{business.json()['id']}",
        headers=headers,
    )
    users_response = client.get("/users", headers=headers)

    assert business_response.status_code == 404
    assert users_response.status_code == 403
