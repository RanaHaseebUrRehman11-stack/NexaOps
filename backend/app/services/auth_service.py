"""Authentication, token issuance, rotation, and revocation."""

import logging
from datetime import datetime, timedelta, timezone

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    dummy_password_hash,
    hash_token,
    verify_password,
)
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.auth import RegisterRequest, TokenPair
from app.services import user_service
from app.services.user_service import get_user_by_email

logger = logging.getLogger(__name__)


class InvalidCredentialsError(Exception):
    """Raised when login credentials are not valid."""


class InvalidAccessTokenError(Exception):
    """Raised when an access token cannot be trusted."""


class InvalidRefreshTokenError(Exception):
    """Raised when a refresh token cannot be trusted or has been reused."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def register_user(db: Session, data: RegisterRequest) -> User:
    """Register a public user. Platform role is always CUSTOMER."""

    return user_service.create_user(db, data)


def authenticate_user(db: Session, email: str, password: str) -> User:
    """Verify credentials with a generic failure for every invalid case."""

    user = get_user_by_email(db, email)

    if user is None:
        verify_password(password, dummy_password_hash())
        raise InvalidCredentialsError

    if not verify_password(password, user.hashed_password):
        raise InvalidCredentialsError

    if not user.is_active:
        raise InvalidCredentialsError

    return user


def _new_refresh_row(
    user_id: int,
    *,
    family_id: str | None = None,
    expires_delta: timedelta | None = None,
) -> tuple[RefreshToken, str]:
    payload = create_refresh_token(
        user_id,
        family_id=family_id,
        expires_delta=expires_delta,
    )
    row = RefreshToken(
        user_id=user_id,
        token_hash=hash_token(payload.token),
        jti=payload.jti,
        family_id=payload.family_id,
        expires_at=payload.expires_at,
    )
    return row, payload.token


def issue_token_pair(
    db: Session,
    user: User,
    *,
    access_expires_delta: timedelta | None = None,
    refresh_expires_delta: timedelta | None = None,
) -> TokenPair:
    """Create an access token and a persisted, rotating refresh token."""

    access_delta = access_expires_delta or timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    refresh_delta = refresh_expires_delta or timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )

    access_token = create_access_token(user.id, expires_delta=access_delta)
    row, refresh_token = _new_refresh_row(
        user.id,
        expires_delta=refresh_delta,
    )

    db.add(row)
    db.commit()

    return TokenPair(
        access_token=access_token,
        refresh_token=refresh_token,
        access_token_expires_in=max(0, int(access_delta.total_seconds())),
        refresh_token_expires_in=max(0, int(refresh_delta.total_seconds())),
    )


def _revoke_family(db: Session, family_id: str, revoked_at: datetime) -> None:
    statement = select(RefreshToken).where(
        RefreshToken.family_id == family_id,
        RefreshToken.revoked_at.is_(None),
    )
    for token in db.scalars(statement):
        token.revoked_at = revoked_at


def rotate_refresh_token(db: Session, raw_token: str) -> tuple[User, TokenPair]:
    """Validate and rotate a refresh token, detecting reuse.

    A reused (already revoked) token revokes every active token in its family.
    """

    try:
        claims = decode_token(raw_token, expected_type="refresh")
    except jwt.InvalidTokenError as exc:
        raise InvalidRefreshTokenError from exc

    token_row = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(raw_token))
        .with_for_update()
    )
    if token_row is None:
        raise InvalidRefreshTokenError

    try:
        subject_id = int(claims["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidRefreshTokenError from exc

    if (
        subject_id != token_row.user_id
        or claims.get("family_id") != token_row.family_id
    ):
        raise InvalidRefreshTokenError

    now = _utcnow()

    if token_row.revoked_at is not None:
        _revoke_family(db, token_row.family_id, now)
        db.commit()
        logger.warning(
            "Refresh token reuse detected; revoked family for user_id=%s",
            token_row.user_id,
        )
        raise InvalidRefreshTokenError

    if token_row.expires_at <= now:
        token_row.revoked_at = now
        db.commit()
        raise InvalidRefreshTokenError

    user = db.get(User, token_row.user_id)
    if user is None or not user.is_active:
        _revoke_family(db, token_row.family_id, now)
        db.commit()
        raise InvalidRefreshTokenError

    new_row, new_raw_token = _new_refresh_row(
        user.id,
        family_id=token_row.family_id,
    )
    db.add(new_row)
    db.flush()

    token_row.revoked_at = now
    token_row.replaced_by_id = new_row.id
    db.commit()

    access_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    refresh_delta = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    tokens = TokenPair(
        access_token=create_access_token(user.id, expires_delta=access_delta),
        refresh_token=new_raw_token,
        access_token_expires_in=int(access_delta.total_seconds()),
        refresh_token_expires_in=int(refresh_delta.total_seconds()),
    )
    return user, tokens


def revoke_refresh_token(db: Session, raw_token: str, user_id: int) -> None:
    """Revoke the refresh-token family for the current user.

    Invalid, expired, unknown, or foreign tokens are ignored so logout does not
    become an oracle for token validity.
    """

    try:
        claims = decode_token(
            raw_token,
            expected_type="refresh",
            verify_exp=False,
        )
    except jwt.InvalidTokenError:
        return

    try:
        subject_id = int(claims["sub"])
    except (KeyError, TypeError, ValueError):
        return

    if subject_id != user_id:
        return

    token_row = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(raw_token))
        .with_for_update()
    )
    if token_row is None or token_row.user_id != user_id:
        return

    _revoke_family(db, token_row.family_id, _utcnow())
    db.commit()


def user_from_access_token(db: Session, raw_token: str) -> User:
    """Validate an access token and return its active user."""

    try:
        claims = decode_token(raw_token, expected_type="access")
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError) as exc:
        raise InvalidAccessTokenError from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise InvalidAccessTokenError

    return user
