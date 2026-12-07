"""Business operating-hours persistence operations."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.operating_hours import BusinessOperatingHour
from app.schemas.operating_hours import OperatingHourEntry


def list_operating_hours(
    db: Session,
    *,
    business_id: int,
) -> list[BusinessOperatingHour]:
    statement = (
        select(BusinessOperatingHour)
        .where(BusinessOperatingHour.business_id == business_id)
        .order_by(BusinessOperatingHour.day_of_week)
    )
    return list(db.scalars(statement).all())


def replace_operating_hours(
    db: Session,
    *,
    business_id: int,
    entries: list[OperatingHourEntry],
) -> list[BusinessOperatingHour]:
    """Upsert the complete weekly schedule for a business."""

    existing = {
        row.day_of_week: row
        for row in db.scalars(
            select(BusinessOperatingHour).where(
                BusinessOperatingHour.business_id == business_id
            )
        ).all()
    }

    for entry in entries:
        row = existing.get(entry.day_of_week)
        if row is None:
            row = BusinessOperatingHour(
                business_id=business_id,
                day_of_week=entry.day_of_week,
            )
            db.add(row)
            existing[entry.day_of_week] = row

        row.is_closed = entry.is_closed
        row.open_time = entry.open_time
        row.close_time = entry.close_time

    db.commit()

    return list_operating_hours(db, business_id=business_id)
