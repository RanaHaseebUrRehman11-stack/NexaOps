"""Service-category and service persistence operations.

Every query is scoped by ``business_id`` so a guessed id from another tenant is
indistinguishable from a missing resource.
"""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.service import Service, ServiceCategory
from app.schemas.service import (
    ServiceCategoryCreate,
    ServiceCategoryUpdate,
    ServiceCreate,
    ServiceUpdate,
)


class ServiceCategoryNotFoundError(Exception):
    """Raised when a category is missing in the scoped business."""


class ServiceCategoryNameConflictError(Exception):
    """Raised when a category name is already used in the business."""


class ServiceCategoryHasServicesError(Exception):
    """Raised when deleting a category that still has services."""


class ServiceNotFoundError(Exception):
    """Raised when a service is missing in the scoped business."""


class ServiceNameConflictError(Exception):
    """Raised when a service name is already used in the business."""


class ServiceCategoryMismatchError(Exception):
    """Raised when a category does not belong to the scoped business."""


def _category_name_conflict(
    db: Session,
    *,
    business_id: int,
    name: str,
    exclude_id: int | None = None,
) -> bool:
    statement = select(ServiceCategory.id).where(
        ServiceCategory.business_id == business_id,
        func.lower(ServiceCategory.name) == name.lower(),
    )
    if exclude_id is not None:
        statement = statement.where(ServiceCategory.id != exclude_id)
    return db.scalar(statement) is not None


def _service_name_conflict(
    db: Session,
    *,
    business_id: int,
    name: str,
    exclude_id: int | None = None,
) -> bool:
    statement = select(Service.id).where(
        Service.business_id == business_id,
        func.lower(Service.name) == name.lower(),
    )
    if exclude_id is not None:
        statement = statement.where(Service.id != exclude_id)
    return db.scalar(statement) is not None


def _get_category(
    db: Session,
    *,
    business_id: int,
    category_id: int,
) -> ServiceCategory | None:
    return db.scalar(
        select(ServiceCategory).where(
            ServiceCategory.id == category_id,
            ServiceCategory.business_id == business_id,
        )
    )


def create_category(
    db: Session,
    *,
    business_id: int,
    data: ServiceCategoryCreate,
) -> ServiceCategory:
    if _category_name_conflict(db, business_id=business_id, name=data.name):
        raise ServiceCategoryNameConflictError

    category = ServiceCategory(
        business_id=business_id,
        name=data.name,
        description=data.description,
        is_active=data.is_active,
    )
    db.add(category)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ServiceCategoryNameConflictError from exc

    db.refresh(category)
    return category


def list_categories(
    db: Session,
    *,
    business_id: int,
    is_active: bool | None = None,
) -> list[ServiceCategory]:
    statement = select(ServiceCategory).where(
        ServiceCategory.business_id == business_id
    )
    if is_active is not None:
        statement = statement.where(ServiceCategory.is_active.is_(is_active))
    statement = statement.order_by(ServiceCategory.name)
    return list(db.scalars(statement).all())


def get_category_or_raise(
    db: Session,
    *,
    business_id: int,
    category_id: int,
) -> ServiceCategory:
    category = _get_category(
        db,
        business_id=business_id,
        category_id=category_id,
    )
    if category is None:
        raise ServiceCategoryNotFoundError
    return category


def update_category(
    db: Session,
    *,
    business_id: int,
    category_id: int,
    data: ServiceCategoryUpdate,
) -> ServiceCategory:
    category = get_category_or_raise(
        db,
        business_id=business_id,
        category_id=category_id,
    )

    payload = data.model_dump(exclude_unset=True)

    if "name" in payload and payload["name"] is not None:
        if _category_name_conflict(
            db,
            business_id=business_id,
            name=payload["name"],
            exclude_id=category.id,
        ):
            raise ServiceCategoryNameConflictError

    for field, value in payload.items():
        if field == "name" and value is None:
            continue
        if field == "is_active" and value is None:
            continue
        setattr(category, field, value)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ServiceCategoryNameConflictError from exc

    db.refresh(category)
    return category


def delete_category(
    db: Session,
    *,
    business_id: int,
    category_id: int,
) -> None:
    category = get_category_or_raise(
        db,
        business_id=business_id,
        category_id=category_id,
    )

    service_count = db.scalar(
        select(func.count(Service.id)).where(Service.category_id == category.id)
    )
    if (service_count or 0) > 0:
        raise ServiceCategoryHasServicesError

    db.delete(category)
    db.commit()


def _ensure_category_in_business(
    db: Session,
    *,
    business_id: int,
    category_id: int,
) -> None:
    if _get_category(db, business_id=business_id, category_id=category_id) is None:
        raise ServiceCategoryMismatchError


def create_service(
    db: Session,
    *,
    business_id: int,
    data: ServiceCreate,
) -> Service:
    _ensure_category_in_business(
        db,
        business_id=business_id,
        category_id=data.category_id,
    )
    if _service_name_conflict(db, business_id=business_id, name=data.name):
        raise ServiceNameConflictError

    service = Service(
        business_id=business_id,
        category_id=data.category_id,
        name=data.name,
        description=data.description,
        duration_minutes=data.duration_minutes,
        price=data.price,
        currency=data.currency,
        is_active=data.is_active,
    )
    db.add(service)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ServiceNameConflictError from exc

    db.refresh(service)
    return service


def list_services(
    db: Session,
    *,
    business_id: int,
    category_id: int | None = None,
    is_active: bool | None = None,
) -> list[Service]:
    statement = (
        select(Service)
        .options(joinedload(Service.category))
        .where(Service.business_id == business_id)
    )
    if category_id is not None:
        statement = statement.where(Service.category_id == category_id)
    if is_active is not None:
        statement = statement.where(Service.is_active.is_(is_active))
    statement = statement.order_by(Service.name)
    return list(db.scalars(statement).all())


def get_service_or_raise(
    db: Session,
    *,
    business_id: int,
    service_id: int,
) -> Service:
    service = db.scalar(
        select(Service)
        .options(joinedload(Service.category))
        .where(
            Service.id == service_id,
            Service.business_id == business_id,
        )
    )
    if service is None:
        raise ServiceNotFoundError
    return service


def update_service(
    db: Session,
    *,
    business_id: int,
    service_id: int,
    data: ServiceUpdate,
) -> Service:
    service = get_service_or_raise(
        db,
        business_id=business_id,
        service_id=service_id,
    )

    payload = data.model_dump(exclude_unset=True)

    if payload.get("category_id") is not None:
        _ensure_category_in_business(
            db,
            business_id=business_id,
            category_id=payload["category_id"],
        )

    if "name" in payload and payload["name"] is not None:
        if _service_name_conflict(
            db,
            business_id=business_id,
            name=payload["name"],
            exclude_id=service.id,
        ):
            raise ServiceNameConflictError

    for field, value in payload.items():
        if value is None and field in {
            "category_id",
            "name",
            "duration_minutes",
            "price",
            "currency",
            "is_active",
        }:
            continue
        setattr(service, field, value)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ServiceNameConflictError from exc

    db.refresh(service)
    return service


def update_service_price(
    db: Session,
    *,
    business_id: int,
    service_id: int,
    price: Decimal,
) -> Service:
    service = get_service_or_raise(
        db,
        business_id=business_id,
        service_id=service_id,
    )
    service.price = price
    db.commit()
    db.refresh(service)
    return service


def update_service_duration(
    db: Session,
    *,
    business_id: int,
    service_id: int,
    duration_minutes: int,
) -> Service:
    service = get_service_or_raise(
        db,
        business_id=business_id,
        service_id=service_id,
    )
    service.duration_minutes = duration_minutes
    db.commit()
    db.refresh(service)
    return service


def delete_service(
    db: Session,
    *,
    business_id: int,
    service_id: int,
) -> None:
    service = get_service_or_raise(
        db,
        business_id=business_id,
        service_id=service_id,
    )
    db.delete(service)
    db.commit()
