"""Tests for the User model and its database constraints."""

from sqlalchemy import inspect, text

from app.database import engine
from app.models import User, UserRole


def test_user_model_columns_and_types():
    columns = User.__table__.columns

    assert set(columns.keys()) == {
        "id",
        "full_name",
        "email",
        "hashed_password",
        "role",
        "is_active",
        "created_at",
    }
    assert columns["id"].primary_key is True
    assert columns["email"].type.length == 255
    assert columns["hashed_password"].type.length == 255
    assert columns["created_at"].type.timezone is True


def test_user_role_values():
    assert {role.value for role in UserRole} == {
        "SUPER_ADMIN",
        "BUSINESS_OWNER",
        "STAFF",
        "CUSTOMER",
    }


def test_model_does_not_declare_redundant_indexes():
    assert len(User.__table__.indexes) == 0


def test_database_schema_has_unique_email_constraint():
    inspector = inspect(engine)
    unique_constraints = inspector.get_unique_constraints("users")
    names = {constraint["name"] for constraint in unique_constraints}

    assert "uq_users_email" in names

    with engine.connect() as connection:
        enum_values = connection.execute(
            text(
                "SELECT enumlabel FROM pg_enum "
                "JOIN pg_type ON pg_type.oid = pg_enum.enumtypid "
                "WHERE pg_type.typname = 'user_role' "
                "ORDER BY enumsortorder"
            )
        ).scalars().all()

    assert enum_values == ["SUPER_ADMIN", "BUSINESS_OWNER", "STAFF", "CUSTOMER"]


def test_database_has_server_defaults():
    with engine.connect() as connection:
        defaults = dict(
            connection.execute(
                text(
                    "SELECT column_name, column_default "
                    "FROM information_schema.columns "
                    "WHERE table_schema = 'public' AND table_name = 'users'"
                )
            ).all()
        )

    assert defaults["role"] is not None
    assert "CUSTOMER" in defaults["role"]
    assert defaults["is_active"] is not None
    assert "true" in defaults["is_active"].lower()
    assert defaults["created_at"] is not None
    assert "now()" in defaults["created_at"].lower()
