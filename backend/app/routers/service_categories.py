"""Service-category endpoints scoped to one business."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import (
    BusinessContext,
    require_business_customer,
    require_business_staff,
)
from app.database import get_db
from app.schemas.service import (
    ServiceCategoryCreate,
    ServiceCategoryRead,
    ServiceCategoryUpdate,
)
from app.services import service_catalog_service
from app.services.service_catalog_service import (
    ServiceCategoryHasServicesError,
    ServiceCategoryNameConflictError,
    ServiceCategoryNotFoundError,
)

router = APIRouter(
    prefix="/businesses/{business_id}/service-categories",
    tags=["service-categories"],
)


@router.post("", response_model=ServiceCategoryRead, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: ServiceCategoryCreate,
    context: BusinessContext = Depends(require_business_staff),
    db: Session = Depends(get_db),
) -> ServiceCategoryRead:
    try:
        category = service_catalog_service.create_category(
            db,
            business_id=context.business.id,
            data=payload,
        )
    except ServiceCategoryNameConflictError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A category with this name already exists.",
        )
    return ServiceCategoryRead.model_validate(category)


@router.get("", response_model=list[ServiceCategoryRead])
def list_categories(
    is_active: bool | None = Query(default=None),
    context: BusinessContext = Depends(require_business_customer),
    db: Session = Depends(get_db),
) -> list[ServiceCategoryRead]:
    categories = service_catalog_service.list_categories(
        db,
        business_id=context.business.id,
        is_active=is_active,
    )
    return [ServiceCategoryRead.model_validate(category) for category in categories]


@router.get("/{category_id}", response_model=ServiceCategoryRead)
def get_category(
    category_id: int,
    context: BusinessContext = Depends(require_business_customer),
    db: Session = Depends(get_db),
) -> ServiceCategoryRead:
    try:
        category = service_catalog_service.get_category_or_raise(
            db,
            business_id=context.business.id,
            category_id=category_id,
        )
    except ServiceCategoryNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service category not found.",
        )
    return ServiceCategoryRead.model_validate(category)


@router.patch("/{category_id}", response_model=ServiceCategoryRead)
def update_category(
    category_id: int,
    payload: ServiceCategoryUpdate,
    context: BusinessContext = Depends(require_business_staff),
    db: Session = Depends(get_db),
) -> ServiceCategoryRead:
    try:
        category = service_catalog_service.update_category(
            db,
            business_id=context.business.id,
            category_id=category_id,
            data=payload,
        )
    except ServiceCategoryNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service category not found.",
        )
    except ServiceCategoryNameConflictError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A category with this name already exists.",
        )
    return ServiceCategoryRead.model_validate(category)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(
    category_id: int,
    context: BusinessContext = Depends(require_business_staff),
    db: Session = Depends(get_db),
) -> None:
    try:
        service_catalog_service.delete_category(
            db,
            business_id=context.business.id,
            category_id=category_id,
        )
    except ServiceCategoryNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Service category not found.",
        )
    except ServiceCategoryHasServicesError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Category still has services. Deactivate it instead.",
        )
