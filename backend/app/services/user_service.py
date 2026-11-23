"""User persistence operations.

The service layer owns transaction commits. ``get_db`` only rolls back on
failure and closes the session.
"""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.user import User, UserRole
from app.schemas.user import UserCreate, UserUpdate


class UserAlreadyExistsError(Exception):
    """Raised when an email address is already registered."""


class UserNotFoundError(Exception):
    """Raised when a requested user does not exist."""


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def get_user_by_id(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def get_user_by_email(db: Session, email: str) -> User | None:
    normalized_email = _normalize_email(email)
    statement = select(User).where(func.lower(User.email) == normalized_email)
    return db.scalar(statement)


def list_users(db: Session, skip: int = 0, limit: int = 100) -> list[User]:
    statement = (
        select(User)
        .order_by(User.id)
        .offset(skip)
        .limit(limit)
    )
    return list(db.scalars(statement).all())


def create_user(db: Session, data: UserCreate) -> User:
    email = _normalize_email(data.email)

    if get_user_by_email(db, email) is not None:
        raise UserAlreadyExistsError

    user = User(
        full_name=data.full_name,
        email=email,
        hashed_password=hash_password(data.password),
        role=UserRole.CUSTOMER,
    )
    db.add(user)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise UserAlreadyExistsError from exc

    db.refresh(user)
    return user


def update_user(db: Session, user_id: int, data: UserUpdate) -> User:
    user = get_user_by_id(db, user_id)
    if user is None:
        raise UserNotFoundError

    if data.email is not None:
        email = _normalize_email(data.email)
        existing = get_user_by_email(db, email)
        if existing is not None and existing.id != user_id:
            raise UserAlreadyExistsError
        user.email = email

    if data.full_name is not None:
        user.full_name = data.full_name

    if data.password is not None:
        user.hashed_password = hash_password(data.password)

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise UserAlreadyExistsError from exc

    db.refresh(user)
    return user
