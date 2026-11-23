"""Business and membership persistence operations."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.business import (
    Business,
    BusinessMember,
    BusinessRole,
    MembershipStatus,
)
from app.models.user import User
from app.schemas.business import BusinessCreate, BusinessMemberCreate
from app.services.user_service import get_user_by_email


class BusinessMemberAlreadyExistsError(Exception):
    """Raised when a user is already a member of the business."""


class BusinessMemberUserNotFoundError(Exception):
    """Raised when the invited user does not exist."""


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

    business = Business(name=data.name)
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
        raise

    db.refresh(business)
    db.refresh(membership)
    return business, membership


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
        status=MembershipStatus.ACTIVE,
    )
    db.add(membership)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise BusinessMemberAlreadyExistsError from exc

    db.refresh(membership)
    return membership
