"""Business and membership request and response schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.business import BusinessRole, MembershipStatus
from app.schemas.user import UserRead


class BusinessCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=150)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value


class BusinessRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    created_at: datetime
    updated_at: datetime


class BusinessWithRole(BusinessRead):
    role: BusinessRole
    status: MembershipStatus


class BusinessMemberCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    role: BusinessRole = BusinessRole.CUSTOMER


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
