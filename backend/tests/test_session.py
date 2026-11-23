"""Tests for database session lifecycle and rollback behavior."""

import pytest
from sqlalchemy import func, select

from app.database import SessionLocal, get_db
from app.models import User


def test_get_db_rolls_back_on_exception():
    generator = get_db()
    session = next(generator)

    session.add(
        User(
            full_name="Rollback User",
            email="rollback@example.com",
            hashed_password="hash",
        )
    )
    session.flush()

    with pytest.raises(RuntimeError, match="boom"):
        generator.throw(RuntimeError("boom"))

    with SessionLocal() as check_session:
        count = check_session.scalar(
            select(func.count())
            .select_from(User)
            .where(User.email == "rollback@example.com")
        )

    assert count == 0
