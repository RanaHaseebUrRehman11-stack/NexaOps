"""Operating-hours request and response schemas."""

from datetime import datetime, time

from pydantic import BaseModel, ConfigDict, Field, model_validator


class OperatingHourEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day_of_week: int = Field(ge=0, le=6)
    open_time: time | None = None
    close_time: time | None = None
    is_closed: bool = False

    @model_validator(mode="after")
    def validate_times(self) -> "OperatingHourEntry":
        if self.is_closed:
            self.open_time = None
            self.close_time = None
            return self

        if self.open_time is None or self.close_time is None:
            raise ValueError(
                "open_time and close_time are required for open days"
            )
        if self.open_time >= self.close_time:
            raise ValueError("open_time must be earlier than close_time")
        return self


class OperatingHoursUpdate(BaseModel):
    """Replace the full weekly schedule in one request."""

    model_config = ConfigDict(extra="forbid")

    hours: list[OperatingHourEntry]

    @model_validator(mode="after")
    def validate_week(self) -> "OperatingHoursUpdate":
        days = [entry.day_of_week for entry in self.hours]
        if sorted(days) != list(range(7)):
            raise ValueError(
                "hours must contain exactly one entry for each day 0-6"
            )
        return self


class OperatingHourRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    day_of_week: int
    open_time: time | None
    close_time: time | None
    is_closed: bool
    created_at: datetime
    updated_at: datetime
