"""Schema and constraint tests for Phase 2 models."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import engine
from app.models import (
    Business,
    BusinessMember,
    BusinessRole,
    MembershipStatus,
    RefreshToken,
    User,
)


def test_business_model_columns():
    columns = Business.__table__.columns

    assert set(columns.keys()) == {
        "id",
        "name",
        "slug",
        "description",
        "category",
        "email",
        "phone",
        "website",
        "address",
        "city",
        "country",
        "logo_url",
        "timezone",
        "is_active",
        "created_at",
        "updated_at",
    }
    assert columns["id"].primary_key is True
    assert columns["name"].type.length == 150
    assert columns["slug"].type.length == 160


def test_business_member_model_columns():
    columns = BusinessMember.__table__.columns

    assert set(columns.keys()) == {
        "id",
        "business_id",
        "user_id",
        "role",
        "status",
        "created_at",
        "updated_at",
    }
    assert columns["business_id"].primary_key is False
    assert columns["user_id"].primary_key is False


def test_refresh_token_model_columns():
    columns = RefreshToken.__table__.columns

    assert set(columns.keys()) == {
        "id",
        "user_id",
        "token_hash",
        "jti",
        "family_id",
        "expires_at",
        "revoked_at",
        "replaced_by_id",
        "created_at",
        "updated_at",
    }
    assert columns["token_hash"].type.length == 64


def test_phase2_enum_values():
    assert {role.value for role in BusinessRole} == {
        "BUSINESS_OWNER",
        "STAFF",
        "CUSTOMER",
    }
    assert {status.value for status in MembershipStatus} == {
        "ACTIVE",
        "INVITED",
        "SUSPENDED",
    }


def test_business_member_database_constraints():
    inspector = inspect(engine)
    unique_constraints = inspector.get_unique_constraints("business_members")
    unique_names = {constraint["name"] for constraint in unique_constraints}
    indexes = inspector.get_indexes("business_members")
    index_names = {index["name"] for index in indexes}

    assert "uq_business_members_business_user" in unique_names
    assert "ix_business_members_user_id" in index_names
    assert "ix_business_members_business_id_status" in index_names


def test_refresh_token_database_constraints():
    inspector = inspect(engine)
    unique_constraints = inspector.get_unique_constraints("refresh_tokens")
    unique_names = {constraint["name"] for constraint in unique_constraints}
    indexes = inspector.get_indexes("refresh_tokens")
    index_names = {index["name"] for index in indexes}

    assert "uq_refresh_tokens_token_hash" in unique_names
    assert "uq_refresh_tokens_jti" in unique_names
    assert "ix_refresh_tokens_user_id" in index_names
    assert "ix_refresh_tokens_family_id" in index_names


def test_phase2_foreign_keys_cascade():
    inspector = inspect(engine)

    member_fks = {
        fk["constrained_columns"][0]: fk
        for fk in inspector.get_foreign_keys("business_members")
    }
    token_fks = {
        fk["constrained_columns"][0]: fk
        for fk in inspector.get_foreign_keys("refresh_tokens")
    }

    assert member_fks["business_id"]["referred_table"] == "businesses"
    assert member_fks["business_id"]["options"].get("ondelete") == "CASCADE"
    assert member_fks["user_id"]["referred_table"] == "users"
    assert member_fks["user_id"]["options"].get("ondelete") == "CASCADE"
    assert token_fks["user_id"]["referred_table"] == "users"
    assert token_fks["user_id"]["options"].get("ondelete") == "CASCADE"


def test_phase2_tables_have_timestamps():
    with engine.connect() as connection:
        defaults = dict(
            connection.execute(
                text(
                    "SELECT table_name || '.' || column_name, column_default "
                    "FROM information_schema.columns "
                    "WHERE table_schema = 'public' "
                    "AND table_name IN ('businesses', 'business_members', 'refresh_tokens') "
                    "AND column_name IN ('created_at', 'updated_at')"
                )
            ).all()
        )

    for table in ("businesses", "business_members", "refresh_tokens"):
        assert defaults[f"{table}.created_at"] is not None
        assert defaults[f"{table}.updated_at"] is not None
        assert "now()" in defaults[f"{table}.created_at"].lower()
        assert "now()" in defaults[f"{table}.updated_at"].lower()


def test_duplicate_membership_is_blocked_by_database(db_session: Session):
    user = User(
        full_name="Member",
        email="member@example.com",
        hashed_password="hash",
    )
    business = Business(name="Constraint Biz")
    db_session.add_all([user, business])
    db_session.flush()

    db_session.add(
        BusinessMember(
            business_id=business.id,
            user_id=user.id,
            role=BusinessRole.STAFF,
        )
    )
    db_session.flush()

    db_session.add(
        BusinessMember(
            business_id=business.id,
            user_id=user.id,
            role=BusinessRole.CUSTOMER,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_duplicate_refresh_token_hash_is_blocked_by_database(db_session: Session):
    user = User(
        full_name="Token User",
        email="token@example.com",
        hashed_password="hash",
    )
    db_session.add(user)
    db_session.flush()

    expires_at = datetime.now(timezone.utc) + timedelta(days=1)
    first = RefreshToken(
        user_id=user.id,
        token_hash="a" * 64,
        jti="jti-one",
        family_id="family-one",
        expires_at=expires_at,
    )
    second = RefreshToken(
        user_id=user.id,
        token_hash="a" * 64,
        jti="jti-two",
        family_id="family-two",
        expires_at=expires_at,
    )

    db_session.add(first)
    db_session.flush()
    db_session.add(second)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
