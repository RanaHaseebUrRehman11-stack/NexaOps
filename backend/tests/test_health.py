"""Tests for application startup and health endpoints."""

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.database import get_db
from app.main import app


def test_root_endpoint(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {"message": "NexaOps API is running"}


def test_database_health_endpoint(client):
    response = client.get("/health/db")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "database": "connected",
    }


def test_database_health_hides_internal_errors():
    class BrokenSession:
        def execute(self, *args, **kwargs):
            raise SQLAlchemyError("internal connection secret")

    app.dependency_overrides[get_db] = lambda: BrokenSession()
    try:
        with TestClient(app) as test_client:
            response = test_client.get("/health/db")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {"detail": "Database is unavailable."}
    assert "internal connection secret" not in response.text
