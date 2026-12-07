"""Service-category and service request/response schemas."""

import re
from datetime import datetime
from decimal import Decimal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

_CURRENCY_PATTERN = re.compile(r"^[A-Z]{3}$")
DESCRIPTION_MAX_LENGTH = 2000
MAX_DURATION_MINUTES = 1440


class ServiceCategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    description: str | None = None
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if len(value) > DESCRIPTION_MAX_LENGTH:
            raise ValueError(
                f"description must be at most {DESCRIPTION_MAX_LENGTH} characters"
            )
        return value


class ServiceCategoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if len(value) > DESCRIPTION_MAX_LENGTH:
            raise ValueError(
                f"description must be at most {DESCRIPTION_MAX_LENGTH} characters"
            )
        return value

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "ServiceCategoryUpdate":
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        return self


class ServiceCategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


def _validate_currency(value: str) -> str:
    value = value.strip().upper()
    if not _CURRENCY_PATTERN.match(value):
        raise ValueError("currency must be a 3-letter ISO 4217 code")
    return value


def _validate_service_name(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("name must not be blank")
    return value


def _validate_description(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if len(value) > DESCRIPTION_MAX_LENGTH:
        raise ValueError(
            f"description must be at most {DESCRIPTION_MAX_LENGTH} characters"
        )
    return value


class ServiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None
    duration_minutes: int = Field(gt=0, le=MAX_DURATION_MINUTES)
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    currency: str = "USD"
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _validate_service_name(value)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return _validate_description(value)

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        return _validate_currency(value)


class ServiceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: int | None = Field(default=None, gt=0)
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = None
    duration_minutes: int | None = Field(
        default=None,
        gt=0,
        le=MAX_DURATION_MINUTES,
    )
    price: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
    )
    currency: str | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_service_name(value)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        return _validate_description(value)

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_currency(value)

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "ServiceUpdate":
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        return self


class ServicePriceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)


class ServiceDurationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    duration_minutes: int = Field(gt=0, le=MAX_DURATION_MINUTES)


class ServiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    business_id: int
    category_id: int
    name: str
    description: str | None
    duration_minutes: int
    price: Decimal
    currency: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
    category: ServiceCategoryRead
