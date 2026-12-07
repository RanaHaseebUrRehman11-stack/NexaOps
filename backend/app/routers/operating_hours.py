"""Business operating-hours endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import (
    BusinessContext,
    require_business_customer,
    require_business_staff,
)
from app.database import get_db
from app.schemas.operating_hours import OperatingHourRead, OperatingHoursUpdate
from app.services import operating_hours_service

router = APIRouter(
    prefix="/businesses/{business_id}/operating-hours",
    tags=["operating-hours"],
)


@router.get("", response_model=list[OperatingHourRead])
def list_operating_hours(
    context: BusinessContext = Depends(require_business_customer),
    db: Session = Depends(get_db),
) -> list[OperatingHourRead]:
    rows = operating_hours_service.list_operating_hours(
        db,
        business_id=context.business.id,
    )
    return [OperatingHourRead.model_validate(row) for row in rows]


@router.put("", response_model=list[OperatingHourRead])
def replace_operating_hours(
    payload: OperatingHoursUpdate,
    context: BusinessContext = Depends(require_business_staff),
    db: Session = Depends(get_db),
) -> list[OperatingHourRead]:
    rows = operating_hours_service.replace_operating_hours(
        db,
        business_id=context.business.id,
        entries=payload.hours,
    )
    return [OperatingHourRead.model_validate(row) for row in rows]
