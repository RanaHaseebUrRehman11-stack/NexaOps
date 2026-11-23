"""User administration and self-service endpoints.

Phase 1 exposed these routes without authentication. Phase 2 requires a valid
access token. Listing/searching all users is restricted to platform Super
Admins; normal users may read and update only their own record.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import EmailStr
from sqlalchemy.orm import Session

from app.core.dependencies import (
    ensure_self_or_super_admin,
    get_current_user,
    require_super_admin,
)
from app.database import get_db
from app.models.user import User
from app.schemas.user import UserCreate, UserRead, UserUpdate
from app.services import user_service
from app.services.user_service import (
    UserAlreadyExistsError,
    UserNotFoundError,
)

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    _: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> UserRead:
    try:
        return user_service.create_user(db, payload)
    except UserAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists.",
        )


@router.get("/by-email", response_model=UserRead)
def get_user_by_email(
    email: EmailStr = Query(...),
    _: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> UserRead:
    user = user_service.get_user_by_email(db, str(email))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    return user


@router.get("", response_model=list[UserRead])
def list_users(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    _: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> list[UserRead]:
    return user_service.list_users(db, skip=skip, limit=limit)


@router.get("/{user_id}", response_model=UserRead)
def get_user(
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserRead:
    ensure_self_or_super_admin(current_user, user_id)

    user = user_service.get_user_by_id(db, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    return user


@router.patch("/{user_id}", response_model=UserRead)
def update_user(
    user_id: int,
    payload: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserRead:
    ensure_self_or_super_admin(current_user, user_id)

    try:
        return user_service.update_user(db, user_id, payload)
    except UserNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    except UserAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists.",
        )
