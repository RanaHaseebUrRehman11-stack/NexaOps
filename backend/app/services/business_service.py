"""Business, membership, and staff persistence operations."""

import re

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.business import (
    Business,
    BusinessMember,
    BusinessRole,
    MembershipStatus,
)
from app.models.user import User
from app.schemas.business import (
    BusinessCreate,
    BusinessMemberCreate,
    BusinessMemberUpdate,
    BusinessUpdate,
)
from app.services.user_service import get_user_by_email

_SLUG_PATTERN = re.compile(r"[^a-z0-9]+")
_STAFF_ROLES = (BusinessRole.BUSINESS_OWNER, BusinessRole.STAFF)
_NON_NULLABLE_FIELDS = {"name", "slug", "timezone"}


class BusinessMemberAlreadyExistsError(Exception):
    """Raised when a user is already a member of the business."""


class BusinessMemberUserNotFoundError(Exception):
    """Raised when the invited user does not exist."""


class BusinessSlugAlreadyExistsError(Exception):
    """Raised when a requested business slug is already taken."""


class BusinessMemberNotFoundError(Exception):
    """Raised when a membership does not exist in the business."""


class BusinessMemberSelfModificationError(Exception):
    """Raised when an owner attempts to change their own membership."""


class BusinessMemberLastOwnerError(Exception):
    """Raised when an action would leave a business without an active owner."""


def _slugify(value: str) -> str:
    slug = _SLUG_PATTERN.sub("-", value.strip().lower()).strip("-")
    return slug[:150] or "business"


def _slug_exists(db: Session, slug: str, *, exclude_id: int | None = None) -> bool:
    statement = select(Business.id).where(Business.slug == slug)
    if exclude_id is not None:
        statement = statement.where(Business.id != exclude_id)
    return db.scalar(statement) is not None


def _unique_slug(db: Session, base: str) -> str:
    candidate = _slugify(base)
    root = candidate
    suffix = 2
    while _slug_exists(db, candidate):
        suffix_text = f"-{suffix}"
        candidate = f"{root[: 160 - len(suffix_text)]}{suffix_text}"
        suffix += 1
    return candidate


def get_business_membership(
    db: Session,
    *,
    business_id: int,
    user_id: int,
) -> tuple[Business, BusinessMember] | None:
    """Return a business and the user's active membership, if any."""

    statement = (
        select(Business, BusinessMember)
        .join(BusinessMember, BusinessMember.business_id == Business.id)
        .where(
            Business.id == business_id,
            BusinessMember.user_id == user_id,
            BusinessMember.status == MembershipStatus.ACTIVE,
        )
    )
    row = db.execute(statement).first()
    if row is None:
        return None
    return row[0], row[1]


def list_businesses_for_user(
    db: Session,
    *,
    user_id: int,
) -> list[tuple[Business, BusinessMember]]:
    """List every business where the user has an active membership."""

    statement = (
        select(Business, BusinessMember)
        .join(BusinessMember, BusinessMember.business_id == Business.id)
        .where(
            BusinessMember.user_id == user_id,
            BusinessMember.status == MembershipStatus.ACTIVE,
        )
        .order_by(Business.id)
    )
    return [(row[0], row[1]) for row in db.execute(statement).all()]


def create_business(
    db: Session,
    *,
    owner: User,
    data: BusinessCreate,
) -> tuple[Business, BusinessMember]:
    """Create a business and its first active owner membership atomically."""

    if data.slug is not None:
        if _slug_exists(db, data.slug):
            raise BusinessSlugAlreadyExistsError
        slug = data.slug
    else:
        slug = _unique_slug(db, data.name)

    business = Business(
        name=data.name,
        slug=slug,
        description=data.description,
        category=data.category,
        email=str(data.email).lower() if data.email is not None else None,
        phone=data.phone,
        website=data.website,
        address=data.address,
        city=data.city,
        country=data.country,
        logo_url=data.logo_url,
        timezone=data.timezone,
        is_active=True,
    )
    db.add(business)
    db.flush()

    membership = BusinessMember(
        business_id=business.id,
        user_id=owner.id,
        role=BusinessRole.BUSINESS_OWNER,
        status=MembershipStatus.ACTIVE,
    )
    db.add(membership)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise BusinessSlugAlreadyExistsError

    db.refresh(business)
    db.refresh(membership)
    return business, membership


def update_business(
    db: Session,
    *,
    business: Business,
    data: BusinessUpdate,
) -> Business:
    """Apply a partial profile update to a business."""

    payload = data.model_dump(exclude_unset=True)

    if "slug" in payload and payload["slug"] is not None:
        slug = payload["slug"]
        if _slug_exists(db, slug, exclude_id=business.id):
            raise BusinessSlugAlreadyExistsError

    for field, value in payload.items():
        if field in _NON_NULLABLE_FIELDS and value is None:
            continue
        if field == "email" and value is not None:
            value = str(value).lower()
        setattr(business, field, value)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise BusinessSlugAlreadyExistsError from exc

    db.refresh(business)
    return business


def set_business_active(
    db: Session,
    *,
    business: Business,
    is_active: bool,
) -> Business:
    business.is_active = is_active
    db.commit()
    db.refresh(business)
    return business


def list_business_members(
    db: Session,
    *,
    business_id: int,
) -> list[BusinessMember]:
    statement = (
        select(BusinessMember)
        .options(joinedload(BusinessMember.user))
        .where(BusinessMember.business_id == business_id)
        .order_by(BusinessMember.id)
    )
    return list(db.scalars(statement).all())


def list_business_staff(
    db: Session,
    *,
    business_id: int,
) -> list[BusinessMember]:
    """List owner/staff memberships (excludes customers)."""

    statement = (
        select(BusinessMember)
        .options(joinedload(BusinessMember.user))
        .where(
            BusinessMember.business_id == business_id,
            BusinessMember.role.in_(_STAFF_ROLES),
        )
        .order_by(BusinessMember.id)
    )
    return list(db.scalars(statement).all())


def get_business_member(
    db: Session,
    *,
    business_id: int,
    user_id: int,
) -> BusinessMember | None:
    statement = (
        select(BusinessMember)
        .options(joinedload(BusinessMember.user))
        .where(
            BusinessMember.business_id == business_id,
            BusinessMember.user_id == user_id,
        )
    )
    return db.scalar(statement)


def count_active_owners(
    db: Session,
    *,
    business_id: int,
    exclude_user_id: int | None = None,
) -> int:
    statement = select(func.count(BusinessMember.id)).where(
        BusinessMember.business_id == business_id,
        BusinessMember.role == BusinessRole.BUSINESS_OWNER,
        BusinessMember.status == MembershipStatus.ACTIVE,
    )
    if exclude_user_id is not None:
        statement = statement.where(BusinessMember.user_id != exclude_user_id)
    return int(db.scalar(statement) or 0)


def add_business_member(
    db: Session,
    *,
    business_id: int,
    data: BusinessMemberCreate,
) -> BusinessMember:
    """Add an existing user to a business with a business-scoped role."""

    user = get_user_by_email(db, str(data.email))
    if user is None:
        raise BusinessMemberUserNotFoundError()

    existing = db.scalar(
        select(BusinessMember).where(
            BusinessMember.business_id == business_id,
            BusinessMember.user_id == user.id,
        )
    )
    if existing is not None:
        raise BusinessMemberAlreadyExistsError()

    membership = BusinessMember(
        business_id=business_id,
        user_id=user.id,
        role=data.role,
        status=data.status,
    )
    db.add(membership)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise BusinessMemberAlreadyExistsError from exc

    db.refresh(membership)
    membership.user = user
    return membership


def update_business_member(
    db: Session,
    *,
    business_id: int,
    target_user_id: int,
    actor_user_id: int,
    data: BusinessMemberUpdate,
) -> BusinessMember:
    """Change a member's role or status without allowing self-escalation."""

    membership = get_business_member(
        db,
        business_id=business_id,
        user_id=target_user_id,
    )
    if membership is None:
        raise BusinessMemberNotFoundError

    if target_user_id == actor_user_id:
        raise BusinessMemberSelfModificationError

    new_role = data.role if data.role is not None else membership.role
    new_status = data.status if data.status is not None else membership.status

    was_active_owner = (
        membership.role == BusinessRole.BUSINESS_OWNER
        and membership.status == MembershipStatus.ACTIVE
    )
    remains_active_owner = (
        new_role == BusinessRole.BUSINESS_OWNER
        and new_status == MembershipStatus.ACTIVE
    )
    if was_active_owner and not remains_active_owner:
        if count_active_owners(
            db,
            business_id=business_id,
            exclude_user_id=target_user_id,
        ) == 0:
            raise BusinessMemberLastOwnerError

    membership.role = new_role
    membership.status = new_status

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise BusinessMemberAlreadyExistsError from exc

    db.refresh(membership)
    return membership


def remove_business_member(
    db: Session,
    *,
    business_id: int,
    target_user_id: int,
    actor_user_id: int,
) -> None:
    """Delete a membership only. The user account itself is preserved."""

    membership = get_business_member(
        db,
        business_id=business_id,
        user_id=target_user_id,
    )
    if membership is None:
        raise BusinessMemberNotFoundError

    if target_user_id == actor_user_id:
        raise BusinessMemberSelfModificationError

    if (
        membership.role == BusinessRole.BUSINESS_OWNER
        and membership.status == MembershipStatus.ACTIVE
        and count_active_owners(
            db,
            business_id=business_id,
            exclude_user_id=target_user_id,
        )
        == 0
    ):
        raise BusinessMemberLastOwnerError

    db.delete(membership)
    db.commit()
