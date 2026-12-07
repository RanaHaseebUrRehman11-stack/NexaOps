"""Business dashboard response schema."""

from pydantic import BaseModel

from app.schemas.business import BusinessRead


class BusinessDashboard(BaseModel):
    business: BusinessRead
    active_staff: int
    total_staff: int
    active_service_categories: int
    total_service_categories: int
    active_services: int
    total_services: int
    open_days_per_week: int
