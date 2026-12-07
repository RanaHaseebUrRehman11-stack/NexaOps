"""Business dashboard endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import BusinessContext, require_business_staff
from app.database import get_db
from app.schemas.dashboard import BusinessDashboard
from app.services import dashboard_service

router = APIRouter(
    prefix="/businesses/{business_id}/dashboard",
    tags=["dashboard"],
)


@router.get("", response_model=BusinessDashboard)
def get_business_dashboard(
    context: BusinessContext = Depends(require_business_staff),
    db: Session = Depends(get_db),
) -> BusinessDashboard:
    counts = dashboard_service.get_dashboard_counts(
        db,
        business_id=context.business.id,
    )
    return dashboard_service.build_dashboard(context.business, counts)
