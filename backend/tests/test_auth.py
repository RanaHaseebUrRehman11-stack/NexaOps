"""Authentication, JWT, refresh rotation, and revocation tests."""

from datetime import timedelta

import jwt
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, decode_token, hash_token
from app.models import RefreshToken, User
from app.services import auth_service

REGISTER_PAYLOAD = {
    "full_name": "Alice Example",
    "email": "alice@example.com",
    "password": "securepass123",
}


def register(client, **overrides):
    payload = {**REGISTER_PAYLOAD, **overrides}
    return client.post("/auth/register", json=payload)


def login(client, email=REGISTER_PAYLOAD["email"], password=REGISTER_PAYLOAD["password"]):
    return client.post("/auth/login", json={"email": email, "password": password})


def tokens(response):
    return response.json()["tokens"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_register_success(client, db_session: Session):
    response = register(client)

    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "alice@example.com"
    assert body["user"]["role"] == "CUSTOMER"
    assert "hashed_password" not in body["user"]
    assert body["tokens"]["access_token"]
    assert body["tokens"]["refresh_token"]
    assert body["tokens"]["token_type"] == "bearer"

    stored = db_session.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_token(body["tokens"]["refresh_token"])
        )
    )
    assert stored is not None
    assert stored.token_hash != body["tokens"]["refresh_token"]
    assert len(stored.token_hash) == 64


def test_register_duplicate_email(client):
    register(client)

    response = register(client)

    assert response.status_code == 409


def test_register_duplicate_email_case_insensitive(client):
    register(client)

    response = register(client, email="ALICE@EXAMPLE.COM")

    assert response.status_code == 409


def test_register_cannot_assign_privileged_fields(client):
    response = register(client, role="SUPER_ADMIN")

    assert response.status_code == 422


def test_login_success(client):
    registered = register(client)

    response = login(client)

    assert response.status_code == 200
    assert response.json()["user"]["id"] == registered.json()["user"]["id"]
    assert tokens(response)["access_token"]


def test_login_invalid_password(client):
    register(client)

    response = login(client, password="wrong-password")

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid email or password."}


def test_login_unknown_email_has_same_error(client):
    response = login(client, email="missing@example.com")

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid email or password."}


def test_login_inactive_user_rejected(client, db_session: Session):
    registered = register(client)
    user = db_session.get(User, registered.json()["user"]["id"])
    user.is_active = False
    db_session.commit()

    response = login(client)

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid email or password."}


def test_me_requires_token(client):
    response = client.get("/auth/me")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_me_rejects_invalid_token(client):
    response = client.get("/auth/me", headers=bearer("not-a-jwt"))

    assert response.status_code == 401
    assert response.json() == {"detail": "Could not validate credentials."}


def test_me_rejects_tampered_token(client):
    registered = register(client)
    token = tokens(registered)["access_token"]
    tampered = token[:-1] + ("a" if token[-1] != "a" else "b")

    response = client.get("/auth/me", headers=bearer(tampered))

    assert response.status_code == 401


def test_me_rejects_expired_access_token(client):
    registered = register(client)
    user_id = registered.json()["user"]["id"]
    expired = create_access_token(user_id, expires_delta=timedelta(seconds=-1))

    response = client.get("/auth/me", headers=bearer(expired))

    assert response.status_code == 401


def test_refresh_token_cannot_be_used_as_access_token(client):
    registered = register(client)
    refresh_token = tokens(registered)["refresh_token"]

    response = client.get("/auth/me", headers=bearer(refresh_token))

    assert response.status_code == 401


def test_me_returns_current_user(client):
    registered = register(client)
    access_token = tokens(registered)["access_token"]

    response = client.get("/auth/me", headers=bearer(access_token))

    assert response.status_code == 200
    assert response.json()["email"] == "alice@example.com"
    assert "hashed_password" not in response.json()


def test_access_token_claims(client):
    registered = register(client)
    claims = decode_token(
        tokens(registered)["access_token"],
        expected_type="access",
    )

    assert claims["sub"] == str(registered.json()["user"]["id"])
    assert claims["type"] == "access"
    assert claims["iss"] == settings.JWT_ISSUER
    assert claims["aud"] == settings.JWT_AUDIENCE
    assert claims["jti"]
    assert claims["iat"] < claims["exp"]


def test_refresh_rotates_and_detects_reuse(client, db_session: Session):
    registered = register(client)
    original_refresh = tokens(registered)["refresh_token"]

    rotated = client.post(
        "/auth/refresh",
        json={"refresh_token": original_refresh},
    )

    assert rotated.status_code == 200
    new_refresh = tokens(rotated)["refresh_token"]
    assert new_refresh != original_refresh

    old_row = db_session.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_token(original_refresh)
        )
    )
    db_session.refresh(old_row)
    assert old_row.revoked_at is not None
    assert old_row.replaced_by_id is not None

    reused = client.post(
        "/auth/refresh",
        json={"refresh_token": original_refresh},
    )
    assert reused.status_code == 401

    family_revoked = client.post(
        "/auth/refresh",
        json={"refresh_token": new_refresh},
    )
    assert family_revoked.status_code == 401


def test_refresh_rejects_invalid_token(client):
    response = client.post(
        "/auth/refresh",
        json={"refresh_token": "not-a-jwt"},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or expired refresh token."}


def test_refresh_rejects_expired_token(client, db_session: Session):
    registered = register(client)
    user = db_session.get(User, registered.json()["user"]["id"])
    expired_pair = auth_service.issue_token_pair(
        db_session,
        user,
        refresh_expires_delta=timedelta(seconds=-1),
    )

    response = client.post(
        "/auth/refresh",
        json={"refresh_token": expired_pair.refresh_token},
    )

    assert response.status_code == 401


def test_logout_revokes_refresh_token(client):
    registered = register(client)
    access_token = tokens(registered)["access_token"]
    refresh_token = tokens(registered)["refresh_token"]

    response = client.post(
        "/auth/logout",
        json={"refresh_token": refresh_token},
        headers=bearer(access_token),
    )

    assert response.status_code == 204

    refresh_response = client.post(
        "/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refresh_response.status_code == 401


def test_logout_requires_access_token(client):
    registered = register(client)

    response = client.post(
        "/auth/logout",
        json={"refresh_token": tokens(registered)["refresh_token"]},
    )

    assert response.status_code == 401


def test_logout_only_revokes_its_own_token_family(client):
    first = register(client)
    second = login(client)

    logout_response = client.post(
        "/auth/logout",
        json={"refresh_token": tokens(first)["refresh_token"]},
        headers=bearer(tokens(first)["access_token"]),
    )
    assert logout_response.status_code == 204

    still_valid = client.post(
        "/auth/refresh",
        json={"refresh_token": tokens(second)["refresh_token"]},
    )
    assert still_valid.status_code == 200


def test_logout_cannot_revoke_another_users_token(client):
    alice = register(client, email="alice@example.com")
    bob = register(client, email="bob@example.com", full_name="Bob")

    response = client.post(
        "/auth/logout",
        json={"refresh_token": tokens(bob)["refresh_token"]},
        headers=bearer(tokens(alice)["access_token"]),
    )

    assert response.status_code == 204

    still_valid = client.post(
        "/auth/refresh",
        json={"refresh_token": tokens(bob)["refresh_token"]},
    )
    assert still_valid.status_code == 200


def test_access_token_rejected_after_deactivation(client, db_session: Session):
    registered = register(client)
    access_token = tokens(registered)["access_token"]
    user = db_session.get(User, registered.json()["user"]["id"])
    user.is_active = False
    db_session.commit()

    response = client.get("/auth/me", headers=bearer(access_token))

    assert response.status_code == 401


def test_refresh_token_rejected_after_deactivation(client, db_session: Session):
    registered = register(client)
    refresh_token = tokens(registered)["refresh_token"]
    user = db_session.get(User, registered.json()["user"]["id"])
    user.is_active = False
    db_session.commit()

    response = client.post(
        "/auth/refresh",
        json={"refresh_token": refresh_token},
    )

    assert response.status_code == 401


def test_refresh_tokens_are_never_stored_plaintext(client, db_session: Session):
    registered = register(client)
    raw_refresh = tokens(registered)["refresh_token"]

    stored_hashes = list(db_session.scalars(select(RefreshToken.token_hash)).all())

    assert stored_hashes
    assert raw_refresh not in stored_hashes
    for stored_hash in stored_hashes:
        assert len(stored_hash) == 64


def test_expired_access_token_has_expired_signature_error():
    token = create_access_token(1, expires_delta=timedelta(seconds=-1))

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_token(token, expected_type="access")
