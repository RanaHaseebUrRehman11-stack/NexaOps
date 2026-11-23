"""Pytest configuration and database fixtures.

Tests run against a dedicated PostgreSQL database named ``nexaops_test``.
The URL is derived from the existing ``DATABASE_URL`` so no credentials are
duplicated in the repository.
"""

import os
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import pytest
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DATABASE_NAME = "nexaops_test"


def _read_database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        url = dotenv_values(BACKEND_DIR / ".env").get("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Create backend/.env before running tests."
        )
    return url


def _with_database(url: str, database: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, f"/{database}", parts.query, parts.fragment))


_ORIGINAL_DATABASE_URL = _read_database_url()
_SOURCE_DATABASE = urlsplit(_ORIGINAL_DATABASE_URL).path.lstrip("/")

if _SOURCE_DATABASE == TEST_DATABASE_NAME:
    raise RuntimeError("Refusing to use the test database as the source database.")

# Must be set before importing app.database/app.main.
os.environ["DATABASE_URL"] = _with_database(_ORIGINAL_DATABASE_URL, TEST_DATABASE_NAME)
# Test-only signing secret. Never use this value outside the test suite.
os.environ["SECRET_KEY"] = "test-only-secret-key-with-at-least-32-characters"

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.database import SessionLocal, engine, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, User, UserRole  # noqa: E402


def _ensure_test_database() -> None:
    admin_engine = create_engine(
        _with_database(_ORIGINAL_DATABASE_URL, "postgres"),
        isolation_level="AUTOCOMMIT",
    )
    try:
        with admin_engine.connect() as connection:
            exists = connection.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": TEST_DATABASE_NAME},
            ).scalar()
            if not exists:
                connection.execute(text(f'CREATE DATABASE "{TEST_DATABASE_NAME}"'))
    finally:
        admin_engine.dispose()


def _reset_schema() -> None:
    database_name = urlsplit(str(engine.url)).path.lstrip("/")
    if not database_name.endswith("_test"):
        raise RuntimeError(
            f"Refusing to reset schema for non-test database: {database_name}"
        )

    Base.metadata.drop_all(bind=engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TYPE IF EXISTS membership_status"))
        connection.execute(text("DROP TYPE IF EXISTS business_role"))
        connection.execute(text("DROP TYPE IF EXISTS user_role"))
    Base.metadata.create_all(bind=engine)


@pytest.fixture(scope="session", autouse=True)
def prepare_database():
    _ensure_test_database()
    _reset_schema()
    yield
    Base.metadata.drop_all(bind=engine)
    with engine.begin() as connection:
        connection.execute(text("DROP TYPE IF EXISTS membership_status"))
        connection.execute(text("DROP TYPE IF EXISTS business_role"))
        connection.execute(text("DROP TYPE IF EXISTS user_role"))


@pytest.fixture()
def db_session() -> Session:
    connection = engine.connect()
    transaction = connection.begin()
    session = SessionLocal(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def client(db_session: Session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture()
def super_admin(db_session: Session) -> User:
    user = User(
        full_name="Super Admin",
        email="superadmin@example.com",
        hashed_password=hash_password("superadminpass123"),
        role=UserRole.SUPER_ADMIN,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def super_admin_headers(super_admin: User) -> dict[str, str]:
    token = create_access_token(super_admin.id)
    return {"Authorization": f"Bearer {token}"}
