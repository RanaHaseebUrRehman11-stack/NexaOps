"""Business, staff-membership, and profile request/response schemas."""

import re
from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.models.business import BusinessRole, MembershipStatus
from app.schemas.user import UserRead

_SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_PHONE_PATTERN = re.compile(r"^[+0-9()\-\s.]{3,30}$")

DESCRIPTION_MAX_LENGTH = 2000


def _normalize_slug(value: str) -> str:
    slug = value.strip().lower()
    if not slug:
        raise ValueError("slug must not be blank")
    if len(slug) > 160:
        raise ValueError("slug must be at most 160 characters")
    if not _SLUG_PATTERN.match(slug):
        raise ValueError(
            "slug may contain only lowercase letters, numbers, and single hyphens"
        )
    return slug


def _validate_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("timezone must be a valid IANA timezone name") from exc
    return value


def _validate_url(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError("must be a valid http(s) URL")
    if len(value) > 500:
        raise ValueError("URL must be at most 500 characters")
    return value


def _clean(value: str | None, *, max_length: int) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if len(value) > max_length:
        raise ValueError(f"must be at most {max_length} characters")
    return value


class BusinessCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=150)
    slug: str | None = None
    description: str | None = None
    category: str | None = Field(default=None, max_length=80)
    email: EmailStr | None = None
    phone: str | None = None
    website: str | None = None
    address: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    logo_url: str | None = None
    timezone: str = "UTC"

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _normalize_slug(value)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return _clean(value, max_length=DESCRIPTION_MAX_LENGTH)

    @field_validator("category", "address", "city", "country")
    @classmethod
    def validate_short_text(cls, value: str | None) -> str | None:
        return _clean(value, max_length=1000)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if not _PHONE_PATTERN.match(value):
            raise ValueError("phone contains unsupported characters")
        return value

    @field_validator("website", "logo_url")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        return _validate_url(value)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        return _validate_timezone(value)


class BusinessUpdate(BaseModel):
    """Partial update for business profile and contact/address fields."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=150)
    slug: str | None = None
    description: str | None = None
    category: str | None = Field(default=None, max_length=80)
    email: EmailStr | None = None
    phone: str | None = None
    website: str | None = None
    address: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    logo_url: str | None = None
    timezone: str | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _normalize_slug(value)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return _clean(value, max_length=DESCRIPTION_MAX_LENGTH)

    @field_validator("category", "address", "city", "country")
    @classmethod
    def validate_short_text(cls, value: str | None) -> str | None:
        return _clean(value, max_length=1000)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if not _PHONE_PATTERN.match(value):
            raise ValueError("phone contains unsupported characters")
        return value

    @field_validator("website", "logo_url")
    @classmethod
    def validate_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        return _validate_url(value)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_timezone(value)

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "BusinessUpdate":
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        return self


class BusinessStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


class BusinessRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    description: str | None
    category: str | None
    email: EmailStr | None
    phone: str | None
    website: str | None
    address: str | None
    city: str | None
    country: str | None
    logo_url: str | None
    timezone: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class BusinessWithRole(BusinessRead):
    role: BusinessRole
    status: MembershipStatus


class BusinessMemberCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    role: BusinessRole = BusinessRole.CUSTOMER
    status: MembershipStatus = MembershipStatus.ACTIVE

    @field_validator("status")
    @classmethod
    def validate_initial_status(
        cls,
        value: MembershipStatus,
    ) -> MembershipStatus:
        if value not in {MembershipStatus.ACTIVE, MembershipStatus.INVITED}:
            raise ValueError("status must be ACTIVE or INVITED when adding a member")
        return value


class BusinessMemberUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: BusinessRole | None = None
    status: MembershipStatus | None = None

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "BusinessMemberUpdate":
        if self.role is None and self.status is None:
            raise ValueError("at least one field must be provided")
        return self


class BusinessMemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    user_id: int
    role: BusinessRole
    status: MembershipStatus
    created_at: datetime
    updated_at: datetime
    user: UserRead
