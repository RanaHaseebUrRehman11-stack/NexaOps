"""Business profile, membership, and staff endpoints with tenant scoping."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import (
    BusinessContext,
    get_current_user,
    require_business_customer,
    require_business_owner,
    require_business_staff,
)
from app.database import get_db
from app.models.business import Business, BusinessMember
from app.models.user import User
from app.schemas.business import (
    BusinessCreate,
    BusinessMemberCreate,
    BusinessMemberRead,
    BusinessMemberUpdate,
    BusinessRead,
    BusinessStatusUpdate,
    BusinessUpdate,
    BusinessWithRole,
)
from app.services import business_service
from app.services.business_service import (
    BusinessMemberAlreadyExistsError,
    BusinessMemberLastOwnerError,
    BusinessMemberNotFoundError,
    BusinessMemberSelfModificationError,
    BusinessMemberUserNotFoundError,
    BusinessSlugAlreadyExistsError,
)

router = APIRouter(prefix="/businesses", tags=["businesses"])

_SLUG_CONFLICT = "That business slug is already in use."


def _business_with_role(
    business: Business,
    membership: BusinessMember,
) -> BusinessWithRole:
    return BusinessWithRole(
        **BusinessRead.model_validate(business).model_dump(),
        role=membership.role,
        status=membership.status,
    )


@router.post(
    "",
    response_model=BusinessWithRole,
    status_code=status.HTTP_201_CREATED,
)
def create_business(
    payload: BusinessCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BusinessWithRole:
    try:
        business, membership = business_service.create_business(
            db,
            owner=current_user,
            data=payload,
        )
    except BusinessSlugAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_SLUG_CONFLICT,
        )
    return _business_with_role(business, membership)


@router.get("", response_model=list[BusinessWithRole])
def list_my_businesses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BusinessWithRole]:
    rows = business_service.list_businesses_for_user(
        db,
        user_id=current_user.id,
    )
    return [_business_with_role(business, membership) for business, membership in rows]


@router.get("/{business_id}", response_model=BusinessWithRole)
def get_business(
    context: BusinessContext = Depends(require_business_customer),
) -> BusinessWithRole:
    return _business_with_role(context.business, context.membership)


@router.patch("/{business_id}", response_model=BusinessWithRole)
def update_business(
    payload: BusinessUpdate,
    context: BusinessContext = Depends(require_business_owner),
    db: Session = Depends(get_db),
) -> BusinessWithRole:
    try:
        business = business_service.update_business(
            db,
            business=context.business,
            data=payload,
        )
    except BusinessSlugAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_SLUG_CONFLICT,
        )
    return _business_with_role(business, context.membership)


@router.patch("/{business_id}/status", response_model=BusinessWithRole)
def update_business_status(
    payload: BusinessStatusUpdate,
    context: BusinessContext = Depends(require_business_owner),
    db: Session = Depends(get_db),
) -> BusinessWithRole:
    business = business_service.set_business_active(
        db,
        business=context.business,
        is_active=payload.is_active,
    )
    return _business_with_role(business, context.membership)


@router.get(
    "/{business_id}/members",
    response_model=list[BusinessMemberRead],
)
def list_business_members(
    context: BusinessContext = Depends(require_business_staff),
    db: Session = Depends(get_db),
) -> list[BusinessMemberRead]:
    members = business_service.list_business_members(
        db,
        business_id=context.business.id,
    )
    return [BusinessMemberRead.model_validate(member) for member in members]


@router.get(
    "/{business_id}/staff",
    response_model=list[BusinessMemberRead],
)
def list_business_staff(
    context: BusinessContext = Depends(require_business_staff),
    db: Session = Depends(get_db),
) -> list[BusinessMemberRead]:
    members = business_service.list_business_staff(
        db,
        business_id=context.business.id,
    )
    return [BusinessMemberRead.model_validate(member) for member in members]


@router.post(
    "/{business_id}/members",
    response_model=BusinessMemberRead,
    status_code=status.HTTP_201_CREATED,
)
def add_business_member(
    payload: BusinessMemberCreate,
    context: BusinessContext = Depends(require_business_owner),
    db: Session = Depends(get_db),
) -> BusinessMemberRead:
    try:
        membership = business_service.add_business_member(
            db,
            business_id=context.business.id,
            data=payload,
        )
    except BusinessMemberUserNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    except BusinessMemberAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this business.",
        )

    return BusinessMemberRead.model_validate(membership)


@router.patch(
    "/{business_id}/members/{user_id}",
    response_model=BusinessMemberRead,
)
def update_business_member(
    user_id: int,
    payload: BusinessMemberUpdate,
    context: BusinessContext = Depends(require_business_owner),
    db: Session = Depends(get_db),
) -> BusinessMemberRead:
    try:
        membership = business_service.update_business_member(
            db,
            business_id=context.business.id,
            target_user_id=user_id,
            actor_user_id=context.user.id,
            data=payload,
        )
    except BusinessMemberNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found.",
        )
    except BusinessMemberSelfModificationError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot change your own membership.",
        )
    except BusinessMemberLastOwnerError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A business must keep at least one active owner.",
        )
    except BusinessMemberAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Membership conflict.",
        )

    return BusinessMemberRead.model_validate(membership)


@router.delete(
    "/{business_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_business_member(
    user_id: int,
    context: BusinessContext = Depends(require_business_owner),
    db: Session = Depends(get_db),
) -> None:
    try:
        business_service.remove_business_member(
            db,
            business_id=context.business.id,
            target_user_id=user_id,
            actor_user_id=context.user.id,
        )
    except BusinessMemberNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found.",
        )
    except BusinessMemberSelfModificationError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot remove your own membership.",
        )
    except BusinessMemberLastOwnerError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A business must keep at least one active owner.",
        )
