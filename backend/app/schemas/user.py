"""Pydantic schemas for user requests and responses."""

from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.models.user import UserRole


class UserCreate(BaseModel):
    """Fields accepted when creating a user.

    ``role`` and ``is_active`` are intentionally not accepted from clients.
    They are server-controlled and privileged.
    """

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("full_name must not be blank")
        return value


class UserUpdate(BaseModel):
    """Fields a client may update.

    Privileged fields (``role``, ``is_active``) are intentionally excluded;
    they are server-controlled and cannot be changed through the API.
    """

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        value = value.strip()
        if not value:
            raise ValueError("full_name must not be blank")
        return value

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "UserUpdate":
        if self.full_name is None and self.email is None and self.password is None:
            raise ValueError("at least one field must be provided")
        return self


class UserRead(BaseModel):
    """Public representation of a user; never includes the password hash."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: EmailStr
    role: UserRole
    is_active: bool
    created_at: datetime
