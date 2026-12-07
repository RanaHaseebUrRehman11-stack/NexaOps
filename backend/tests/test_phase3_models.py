"""Schema and constraint tests for Phase 3 models."""

from datetime import time

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import engine
from app.models import (
    Business,
    BusinessOperatingHour,
    Service,
    ServiceCategory,
)


def test_operating_hour_model_columns():
    columns = BusinessOperatingHour.__table__.columns

    assert set(columns.keys()) == {
        "id",
        "business_id",
        "day_of_week",
        "open_time",
        "close_time",
        "is_closed",
        "created_at",
        "updated_at",
    }
    assert columns["id"].primary_key is True


def test_service_category_model_columns():
    columns = ServiceCategory.__table__.columns

    assert set(columns.keys()) == {
        "id",
        "business_id",
        "name",
        "description",
        "is_active",
        "created_at",
        "updated_at",
    }
    assert columns["name"].type.length == 120


def test_service_model_columns():
    columns = Service.__table__.columns

    assert set(columns.keys()) == {
        "id",
        "business_id",
        "category_id",
        "name",
        "description",
        "duration_minutes",
        "price",
        "currency",
        "is_active",
        "created_at",
        "updated_at",
    }
    assert columns["currency"].type.length == 3
    assert columns["price"].type.precision == 10
    assert columns["price"].type.scale == 2


def test_phase3_unique_constraints_and_indexes():
    inspector = inspect(engine)

    business_uniques = {
        c["name"] for c in inspector.get_unique_constraints("businesses")
    }
    category_uniques = {
        c["name"] for c in inspector.get_unique_constraints("service_categories")
    }
    service_uniques = {
        c["name"] for c in inspector.get_unique_constraints("services")
    }
    hour_uniques = {
        c["name"]
        for c in inspector.get_unique_constraints("business_operating_hours")
    }

    assert "uq_businesses_slug" in business_uniques
    assert "uq_service_categories_business_name" in category_uniques
    assert "uq_services_business_name" in service_uniques
    assert "uq_business_operating_hours_business_day" in hour_uniques

    business_indexes = {
        i["name"] for i in inspector.get_indexes("businesses")
    }
    service_indexes = {
        i["name"] for i in inspector.get_indexes("services")
    }
    assert "ix_businesses_is_active" in business_indexes
    assert "ix_services_business_id_active" in service_indexes
    assert "ix_services_category_id" in service_indexes


def test_phase3_foreign_keys():
    inspector = inspect(engine)

    hour_fks = {
        fk["constrained_columns"][0]: fk
        for fk in inspector.get_foreign_keys("business_operating_hours")
    }
    category_fks = {
        fk["constrained_columns"][0]: fk
        for fk in inspector.get_foreign_keys("service_categories")
    }
    service_fks = {
        fk["constrained_columns"][0]: fk
        for fk in inspector.get_foreign_keys("services")
    }

    assert hour_fks["business_id"]["options"].get("ondelete") == "CASCADE"
    assert category_fks["business_id"]["options"].get("ondelete") == "CASCADE"
    assert service_fks["business_id"]["options"].get("ondelete") == "CASCADE"
    assert service_fks["category_id"]["options"].get("ondelete") == "RESTRICT"


def test_phase3_check_constraints_exist():
    inspector = inspect(engine)

    hour_checks = {
        c["name"]
        for c in inspector.get_check_constraints("business_operating_hours")
    }
    service_checks = {
        c["name"] for c in inspector.get_check_constraints("services")
    }

    assert "ck_business_operating_hours_day_of_week" in hour_checks
    assert "ck_business_operating_hours_time_range" in hour_checks
    assert "ck_services_duration_minutes" in service_checks
    assert "ck_services_price_non_negative" in service_checks


def test_phase3_tables_have_timestamps():
    with engine.connect() as connection:
        defaults = dict(
            connection.execute(
                text(
                    "SELECT table_name || '.' || column_name, column_default "
                    "FROM information_schema.columns "
                    "WHERE table_schema = 'public' "
                    "AND table_name IN "
                    "('business_operating_hours', 'service_categories', 'services') "
                    "AND column_name IN ('created_at', 'updated_at')"
                )
            ).all()
        )

    for table in (
        "business_operating_hours",
        "service_categories",
        "services",
    ):
        assert "now()" in defaults[f"{table}.created_at"].lower()
        assert "now()" in defaults[f"{table}.updated_at"].lower()


def _business(db_session: Session, name: str) -> Business:
    business = Business(name=name)
    db_session.add(business)
    db_session.flush()
    return business


def test_duplicate_category_name_blocked_by_database(db_session: Session):
    business = _business(db_session, "Constraint Cat Biz")
    db_session.add(
        ServiceCategory(business_id=business.id, name="Haircuts")
    )
    db_session.flush()

    db_session.add(
        ServiceCategory(business_id=business.id, name="Haircuts")
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_duplicate_operating_hour_day_blocked_by_database(db_session: Session):
    business = _business(db_session, "Constraint Hour Biz")
    db_session.add(
        BusinessOperatingHour(
            business_id=business.id,
            day_of_week=0,
            is_closed=True,
        )
    )
    db_session.flush()

    db_session.add(
        BusinessOperatingHour(
            business_id=business.id,
            day_of_week=0,
            is_closed=True,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_negative_price_blocked_by_database(db_session: Session):
    business = _business(db_session, "Constraint Price Biz")
    category = ServiceCategory(business_id=business.id, name="Cat")
    db_session.add(category)
    db_session.flush()

    db_session.add(
        Service(
            business_id=business.id,
            category_id=category.id,
            name="Negative",
            duration_minutes=30,
            price=-1,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_invalid_duration_blocked_by_database(db_session: Session):
    business = _business(db_session, "Constraint Duration Biz")
    category = ServiceCategory(business_id=business.id, name="Cat")
    db_session.add(category)
    db_session.flush()

    db_session.add(
        Service(
            business_id=business.id,
            category_id=category.id,
            name="Zero duration",
            duration_minutes=0,
            price=10,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_invalid_operating_hour_range_blocked_by_database(db_session: Session):
    business = _business(db_session, "Constraint Range Biz")
    db_session.add(
        BusinessOperatingHour(
            business_id=business.id,
            day_of_week=1,
            is_closed=False,
            open_time=time(18, 0),
            close_time=time(9, 0),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
