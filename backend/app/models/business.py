"""Business and business-membership ORM models."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


def _temporary_slug() -> str:
    """Return a unique placeholder slug for ORM-created businesses.

    The service layer normally supplies a human-readable slug derived from the
    business name; this default keeps direct model construction (tests, seeds)
    valid without weakening the NOT NULL/unique database constraints.
    """

    return f"business-{uuid.uuid4().hex[:16]}"


class BusinessRole(str, enum.Enum):
    """Business-scoped membership role."""

    BUSINESS_OWNER = "BUSINESS_OWNER"
    STAFF = "STAFF"
    CUSTOMER = "CUSTOMER"


class MembershipStatus(str, enum.Enum):
    """Lifecycle status of a business membership."""

    ACTIVE = "ACTIVE"
    INVITED = "INVITED"
    SUSPENDED = "SUSPENDED"


class Business(Base):
    __tablename__ = "businesses"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_businesses_slug"),
        Index("ix_businesses_is_active", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    name: Mapped[str] = mapped_column(String(150), nullable=False)

    slug: Mapped[str] = mapped_column(
        String(160),
        default=_temporary_slug,
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    category: Mapped[str | None] = mapped_column(String(80), nullable=True)

    email: Mapped[str | None] = mapped_column(String(255), nullable=True)

    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)

    website: Mapped[str | None] = mapped_column(String(255), nullable=True)

    address: Mapped[str | None] = mapped_column(String(255), nullable=True)

    city: Mapped[str | None] = mapped_column(String(100), nullable=True)

    country: Mapped[str | None] = mapped_column(String(100), nullable=True)

    logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    timezone: Mapped[str] = mapped_column(
        String(64),
        default="UTC",
        server_default=text("'UTC'"),
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=text("true"),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    members: Mapped[list["BusinessMember"]] = relationship(
        back_populates="business",
        cascade="all, delete-orphan",
    )


class BusinessMember(Base):
    __tablename__ = "business_members"
    __table_args__ = (
        UniqueConstraint(
            "business_id",
            "user_id",
            name="uq_business_members_business_user",
        ),
        Index("ix_business_members_user_id", "user_id"),
        Index("ix_business_members_business_id_status", "business_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    business_id: Mapped[int] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    role: Mapped[BusinessRole] = mapped_column(
        Enum(BusinessRole, name="business_role"),
        nullable=False,
    )

    status: Mapped[MembershipStatus] = mapped_column(
        Enum(MembershipStatus, name="membership_status"),
        default=MembershipStatus.ACTIVE,
        server_default=text("'ACTIVE'"),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    business: Mapped[Business] = relationship(back_populates="members")
    user: Mapped["User"] = relationship()  # noqa: F821
