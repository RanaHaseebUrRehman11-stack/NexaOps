"""Business operating-hours ORM model.

Opening hours are stored as local wall-clock times in the owning business's
``timezone``. Booking/availability logic is intentionally out of scope for
Phase 3.
"""

from datetime import datetime, time

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class BusinessOperatingHour(Base):
    __tablename__ = "business_operating_hours"
    __table_args__ = (
        UniqueConstraint(
            "business_id",
            "day_of_week",
            name="uq_business_operating_hours_business_day",
        ),
        CheckConstraint(
            "day_of_week >= 0 AND day_of_week <= 6",
            name="ck_business_operating_hours_day_of_week",
        ),
        CheckConstraint(
            "is_closed OR (open_time IS NOT NULL "
            "AND close_time IS NOT NULL AND open_time < close_time)",
            name="ck_business_operating_hours_time_range",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    business_id: Mapped[int] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )

    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)

    open_time: Mapped[time | None] = mapped_column(Time, nullable=True)

    close_time: Mapped[time | None] = mapped_column(Time, nullable=True)

    is_closed: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    business: Mapped["Business"] = relationship()  # noqa: F821
