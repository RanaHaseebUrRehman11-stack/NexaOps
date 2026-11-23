"""Password hashing, JWT creation/validation, and token hashing helpers."""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

_password_hash = PasswordHash.recommended()

MIN_SECRET_KEY_LENGTH = 32


def get_jwt_secret() -> str:
    """Return the configured JWT signing secret or fail closed."""

    secret = settings.SECRET_KEY
    if not secret or len(secret) < MIN_SECRET_KEY_LENGTH:
        raise RuntimeError(
            "SECRET_KEY must be set to at least "
            f"{MIN_SECRET_KEY_LENGTH} characters before authentication can be used."
        )
    return secret


def hash_password(password: str) -> str:
    """Return a secure, salted hash for the supplied plain-text password."""

    return _password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Return ``True`` when the plain password matches the stored hash."""

    try:
        return _password_hash.verify(plain_password, hashed_password)
    except Exception:
        return False


@lru_cache
def dummy_password_hash() -> str:
    """Return a valid hash used to equalize timing for unknown accounts."""

    return _password_hash.hash("nexaops-dummy-password")


def hash_token(token: str) -> str:
    """Return the SHA-256 hex digest used to store refresh tokens safely."""

    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _base_claims(user_id: int, token_type: str, expires_at: datetime) -> dict:
    now = _utcnow()
    return {
        "sub": str(user_id),
        "type": token_type,
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
    }


def create_access_token(
    user_id: int,
    *,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a short-lived signed access token for a user."""

    expires_at = _utcnow() + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    claims = _base_claims(user_id, "access", expires_at)
    return jwt.encode(claims, get_jwt_secret(), algorithm=settings.JWT_ALGORITHM)


@dataclass(frozen=True)
class RefreshTokenPayload:
    token: str
    expires_at: datetime
    family_id: str
    jti: str


def create_refresh_token(
    user_id: int,
    *,
    family_id: str | None = None,
    expires_delta: timedelta | None = None,
) -> RefreshTokenPayload:
    """Create a signed refresh token and return its metadata."""

    family_id = family_id or uuid.uuid4().hex
    expires_at = _utcnow() + (
        expires_delta
        if expires_delta is not None
        else timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    )
    claims = _base_claims(user_id, "refresh", expires_at)
    claims["family_id"] = family_id
    token = jwt.encode(claims, get_jwt_secret(), algorithm=settings.JWT_ALGORITHM)
    return RefreshTokenPayload(
        token=token,
        expires_at=expires_at,
        family_id=family_id,
        jti=claims["jti"],
    )


def decode_token(
    token: str,
    *,
    expected_type: str,
    verify_exp: bool = True,
) -> dict:
    """Validate a JWT's signature, claims, and token type.

    Raises ``jwt.InvalidTokenError`` (or a subclass such as
    ``jwt.ExpiredSignatureError``) when the token is not acceptable.
    """

    claims = jwt.decode(
        token,
        get_jwt_secret(),
        algorithms=[settings.JWT_ALGORITHM],
        audience=settings.JWT_AUDIENCE,
        issuer=settings.JWT_ISSUER,
        options={
            "verify_exp": verify_exp,
            "require": ["sub", "type", "jti", "iat", "exp", "iss", "aud"],
        },
    )

    if claims.get("type") != expected_type:
        raise jwt.InvalidTokenError("Invalid token type.")

    return claims
