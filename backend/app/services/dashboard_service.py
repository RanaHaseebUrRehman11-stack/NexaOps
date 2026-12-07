"""Business dashboard aggregation queries.

Counts are fetched with correlated scalar subqueries in a single statement to
avoid N+1 queries and to keep per-tenant filtering explicit.
"""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.business import Business, BusinessMember, BusinessRole, MembershipStatus
from app.models.operating_hours import BusinessOperatingHour
from app.models.service import Service, ServiceCategory
from app.schemas.dashboard import BusinessDashboard

_STAFF_ROLES = (BusinessRole.BUSINESS_OWNER, BusinessRole.STAFF)


@dataclass(frozen=True)
class DashboardCounts:
    active_staff: int
    total_staff: int
    active_service_categories: int
    total_service_categories: int
    active_services: int
    total_services: int
    open_days_per_week: int


def get_dashboard_counts(
    db: Session,
    *,
    business_id: int,
) -> DashboardCounts:
    active_staff = (
        select(func.count(BusinessMember.id))
        .where(
            BusinessMember.business_id == business_id,
            BusinessMember.role.in_(_STAFF_ROLES),
            BusinessMember.status == MembershipStatus.ACTIVE,
        )
        .scalar_subquery()
    )
    total_staff = (
        select(func.count(BusinessMember.id))
        .where(
            BusinessMember.business_id == business_id,
            BusinessMember.role.in_(_STAFF_ROLES),
        )
        .scalar_subquery()
    )
    active_categories = (
        select(func.count(ServiceCategory.id))
        .where(
            ServiceCategory.business_id == business_id,
            ServiceCategory.is_active.is_(True),
        )
        .scalar_subquery()
    )
    total_categories = (
        select(func.count(ServiceCategory.id))
        .where(ServiceCategory.business_id == business_id)
        .scalar_subquery()
    )
    active_services = (
        select(func.count(Service.id))
        .where(
            Service.business_id == business_id,
            Service.is_active.is_(True),
        )
        .scalar_subquery()
    )
    total_services = (
        select(func.count(Service.id))
        .where(Service.business_id == business_id)
        .scalar_subquery()
    )
    open_days = (
        select(func.count(BusinessOperatingHour.id))
        .where(
            BusinessOperatingHour.business_id == business_id,
            BusinessOperatingHour.is_closed.is_(False),
        )
        .scalar_subquery()
    )

    row = db.execute(
        select(
            active_staff,
            total_staff,
            active_categories,
            total_categories,
            active_services,
            total_services,
            open_days,
        )
    ).one()

    return DashboardCounts(
        active_staff=int(row[0] or 0),
        total_staff=int(row[1] or 0),
        active_service_categories=int(row[2] or 0),
        total_service_categories=int(row[3] or 0),
        active_services=int(row[4] or 0),
        total_services=int(row[5] or 0),
        open_days_per_week=int(row[6] or 0),
    )


def build_dashboard(business: Business, counts: DashboardCounts) -> BusinessDashboard:
    return BusinessDashboard(
        business=business,
        active_staff=counts.active_staff,
        total_staff=counts.total_staff,
        active_service_categories=counts.active_service_categories,
        total_service_categories=counts.total_service_categories,
        active_services=counts.active_services,
        total_services=counts.total_services,
        open_days_per_week=counts.open_days_per_week,
    )
