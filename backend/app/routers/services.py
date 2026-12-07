"""Service endpoints scoped to one business."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import (
    BusinessContext,
    require_business_customer,
    require_business_staff,
)
from app.database import get_db
from app.schemas.service import (
    ServiceCreate,
    ServiceDurationUpdate,
    ServicePriceUpdate,
    ServiceRead,
    ServiceUpdate,
)
from app.services import service_catalog_service
from app.services.service_catalog_service import (
    ServiceCategoryMismatchError,
    ServiceNameConflictError,
    ServiceNotFoundError,
)

router = APIRouter(
    prefix="/businesses/{business_id}/services",
    tags=["services"],
)

_NOT_FOUND = "Service not found."
_NAME_CONFLICT = "A service with this name already exists."
_CATEGORY_MISMATCH = "Category does not belong to this business."


@router.post("", response_model=ServiceRead, status_code=status.HTTP_201_CREATED)
def create_service(
    payload: ServiceCreate,
    context: BusinessContext = Depends(require_business_staff),
    db: Session = Depends(get_db),
) -> ServiceRead:
    try:
        service = service_catalog_service.create_service(
            db,
            business_id=context.business.id,
            data=payload,
        )
    except ServiceCategoryMismatchError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=_CATEGORY_MISMATCH,
        )
    except ServiceNameConflictError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_NAME_CONFLICT,
        )
    return ServiceRead.model_validate(service)


@router.get("", response_model=list[ServiceRead])
def list_services(
    category_id: int | None = Query(default=None, ge=1),
    is_active: bool | None = Query(default=None),
    context: BusinessContext = Depends(require_business_customer),
    db: Session = Depends(get_db),
) -> list[ServiceRead]:
    services = service_catalog_service.list_services(
        db,
        business_id=context.business.id,
        category_id=category_id,
        is_active=is_active,
    )
    return [ServiceRead.model_validate(service) for service in services]


@router.get("/{service_id}", response_model=ServiceRead)
def get_service(
    service_id: int,
    context: BusinessContext = Depends(require_business_customer),
    db: Session = Depends(get_db),
) -> ServiceRead:
    try:
        service = service_catalog_service.get_service_or_raise(
            db,
            business_id=context.business.id,
            service_id=service_id,
        )
    except ServiceNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=_NOT_FOUND,
        )
    return ServiceRead.model_validate(service)


@router.patch("/{service_id}", response_model=ServiceRead)
def update_service(
    service_id: int,
    payload: ServiceUpdate,
    context: BusinessContext = Depends(require_business_staff),
    db: Session = Depends(get_db),
) -> ServiceRead:
    try:
        service = service_catalog_service.update_service(
            db,
            business_id=context.business.id,
            service_id=service_id,
            data=payload,
        )
    except ServiceNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=_NOT_FOUND,
        )
    except ServiceCategoryMismatchError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=_CATEGORY_MISMATCH,
        )
    except ServiceNameConflictError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_NAME_CONFLICT,
        )
    return ServiceRead.model_validate(service)


@router.delete("/{service_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_service(
    service_id: int,
    context: BusinessContext = Depends(require_business_staff),
    db: Session = Depends(get_db),
) -> None:
    try:
        service_catalog_service.delete_service(
            db,
            business_id=context.business.id,
            service_id=service_id,
        )
    except ServiceNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=_NOT_FOUND,
        )


@router.patch("/{service_id}/price", response_model=ServiceRead)
def update_service_price(
    service_id: int,
    payload: ServicePriceUpdate,
    context: BusinessContext = Depends(require_business_staff),
    db: Session = Depends(get_db),
) -> ServiceRead:
    try:
        service = service_catalog_service.update_service_price(
            db,
            business_id=context.business.id,
            service_id=service_id,
            price=payload.price,
        )
    except ServiceNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=_NOT_FOUND,
        )
    return ServiceRead.model_validate(service)


@router.patch("/{service_id}/duration", response_model=ServiceRead)
def update_service_duration(
    service_id: int,
    payload: ServiceDurationUpdate,
    context: BusinessContext = Depends(require_business_staff),
    db: Session = Depends(get_db),
) -> ServiceRead:
    try:
        service = service_catalog_service.update_service_duration(
            db,
            business_id=context.business.id,
            service_id=service_id,
            duration_minutes=payload.duration_minutes,
        )
    except ServiceNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=_NOT_FOUND,
        )
    return ServiceRead.model_validate(service)
