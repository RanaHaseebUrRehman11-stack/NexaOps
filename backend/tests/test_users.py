"""Tests for user registration, administration, and self-service endpoints."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.models import User

VALID_PAYLOAD = {
    "full_name": "Alice Example",
    "email": "alice@example.com",
    "password": "securepass123",
}


def create_user(client, **overrides):
    payload = {**VALID_PAYLOAD, **overrides}
    return client.post("/auth/register", json=payload)


def user_body(response):
    return response.json()["user"]


def auth_headers(response):
    return {"Authorization": f"Bearer {response.json()['tokens']['access_token']}"}


def test_create_user(client, db_session: Session):
    response = create_user(client)

    assert response.status_code == 201
    body = user_body(response)
    assert body["id"] > 0
    assert body["full_name"] == "Alice Example"
    assert body["email"] == "alice@example.com"
    assert body["role"] == "CUSTOMER"
    assert body["is_active"] is True
    assert "created_at" in body
    assert "hashed_password" not in body
    assert "password" not in body

    tokens = response.json()["tokens"]
    assert tokens["access_token"]
    assert tokens["refresh_token"]
    assert tokens["token_type"] == "bearer"

    stored_user = db_session.get(User, body["id"])
    assert stored_user is not None
    assert stored_user.hashed_password != VALID_PAYLOAD["password"]
    assert verify_password(VALID_PAYLOAD["password"], stored_user.hashed_password)


def test_create_user_normalizes_email(client):
    response = create_user(client, email="Alice@Example.COM")

    assert response.status_code == 201
    assert user_body(response)["email"] == "alice@example.com"


def test_get_user_by_id(client):
    created = create_user(client)
    user = user_body(created)

    response = client.get(f"/users/{user['id']}", headers=auth_headers(created))

    assert response.status_code == 200
    assert response.json()["id"] == user["id"]
    assert "hashed_password" not in response.json()


def test_get_user_by_email(client, super_admin_headers):
    created = create_user(client)
    user = user_body(created)

    response = client.get(
        "/users/by-email",
        params={"email": "alice@example.com"},
        headers=super_admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == user["id"]
    assert "hashed_password" not in response.json()


def test_get_user_by_email_not_found(client, super_admin_headers):
    response = client.get(
        "/users/by-email",
        params={"email": "missing@example.com"},
        headers=super_admin_headers,
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "User not found."}


def test_get_user_not_found(client):
    created = create_user(client)

    response = client.get("/users/999999", headers=auth_headers(created))

    assert response.status_code == 404
    assert response.json() == {"detail": "User not found."}


def test_list_users_with_pagination(client, super_admin_headers):
    for index in range(3):
        create_user(
            client,
            email=f"user{index}@example.com",
            full_name=f"User {index}",
        )

    all_users = client.get(
        "/users",
        params={"limit": 100},
        headers=super_admin_headers,
    ).json()
    target_index = next(
        index
        for index, user in enumerate(all_users)
        if user["email"] == "user1@example.com"
    )

    response = client.get(
        "/users",
        params={"skip": target_index, "limit": 1},
        headers=super_admin_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["email"] == "user1@example.com"


def test_update_user_fields(client, db_session: Session):
    created = create_user(client)
    user = user_body(created)

    response = client.patch(
        f"/users/{user['id']}",
        json={"full_name": "Alice Updated", "email": "updated@example.com"},
        headers=auth_headers(created),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["full_name"] == "Alice Updated"
    assert body["email"] == "updated@example.com"

    db_session.expire_all()
    stored_user = db_session.get(User, user["id"])
    assert stored_user.full_name == "Alice Updated"


def test_update_user_password_hashes_it(client, db_session: Session):
    created = create_user(client)
    user = user_body(created)
    original_hash = db_session.get(User, user["id"]).hashed_password

    response = client.patch(
        f"/users/{user['id']}",
        json={"password": "brandnewpass123"},
        headers=auth_headers(created),
    )

    assert response.status_code == 200
    assert "hashed_password" not in response.json()

    db_session.expire_all()
    updated_user = db_session.get(User, user["id"])
    assert updated_user.hashed_password != original_hash
    assert verify_password("brandnewpass123", updated_user.hashed_password)


def test_update_missing_user(client):
    created = create_user(client)

    response = client.patch(
        "/users/999999",
        json={"full_name": "Nobody"},
        headers=auth_headers(created),
    )

    assert response.status_code == 404


def test_update_requires_at_least_one_field(client):
    created = create_user(client)
    user = user_body(created)

    response = client.patch(
        f"/users/{user['id']}",
        json={},
        headers=auth_headers(created),
    )

    assert response.status_code == 422


def test_duplicate_email_is_rejected(client):
    create_user(client)

    response = create_user(client)

    assert response.status_code == 409
    assert response.json() == {
        "detail": "A user with this email already exists."
    }


def test_duplicate_email_is_case_insensitive(client):
    create_user(client)

    response = create_user(client, email="ALICE@EXAMPLE.COM")

    assert response.status_code == 409


def test_update_to_existing_email_is_rejected(client):
    first = create_user(client)
    first_user = user_body(first)
    create_user(client, email="second@example.com")

    response = client.patch(
        f"/users/{first_user['id']}",
        json={"email": "second@example.com"},
        headers=auth_headers(first),
    )

    assert response.status_code == 409


@pytest.mark.parametrize(
    "payload",
    [
        {"full_name": "No Email", "password": "securepass123"},
        {"full_name": "Bad Email", "email": "not-an-email", "password": "securepass123"},
        {"full_name": "Short Password", "email": "short@example.com", "password": "short"},
        {"email": "noname@example.com", "password": "securepass123"},
        {"full_name": "   ", "email": "blank@example.com", "password": "securepass123"},
    ],
)
def test_invalid_user_payloads_are_rejected(client, payload):
    response = client.post("/auth/register", json=payload)

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("role", "SUPER_ADMIN"),
        ("is_active", False),
    ],
)
def test_privileged_fields_cannot_be_set_by_clients(client, field, value):
    response = create_user(client, **{field: value})

    assert response.status_code == 422


def test_privileged_fields_cannot_be_updated_by_clients(client):
    created = create_user(client)
    user = user_body(created)

    response = client.patch(
        f"/users/{user['id']}",
        json={"role": "SUPER_ADMIN"},
        headers=auth_headers(created),
    )

    assert response.status_code == 422


def test_database_unique_constraint_blocks_duplicate_email(db_session: Session):
    first = User(
        full_name="First",
        email="constraint@example.com",
        hashed_password="hash-one",
    )
    second = User(
        full_name="Second",
        email="constraint@example.com",
        hashed_password="hash-two",
    )

    db_session.add(first)
    db_session.flush()

    db_session.add(second)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_list_users_never_returns_password(client, super_admin_headers):
    create_user(client)

    response = client.get("/users", headers=super_admin_headers)

    assert response.status_code == 200
    for user in response.json():
        assert "hashed_password" not in user
        assert "password" not in user


def test_email_filter_is_case_insensitive_in_database(db_session: Session):
    db_session.add(
        User(
            full_name="Case User",
            email="case@example.com",
            hashed_password="hash",
        )
    )
    db_session.commit()

    count = db_session.scalar(
        select(func.count()).select_from(User).where(
            func.lower(User.email) == "case@example.com"
        )
    )
    assert count == 1
