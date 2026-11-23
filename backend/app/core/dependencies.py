"""Reusable authentication and authorization dependencies."""

from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.business import Business, BusinessMember, BusinessRole
from app.models.user import User, UserRole
from app.services import auth_service, business_service
from app.services.auth_service import InvalidAccessTokenError

bearer_scheme = HTTPBearer(auto_error=False)

_UNAUTHORIZED_HEADERS = {"WWW-Authenticate": "Bearer"}


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers=_UNAUTHORIZED_HEADERS,
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Return the authenticated, active user for a valid access token."""

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()

    try:
        return auth_service.user_from_access_token(db, credentials.credentials)
    except InvalidAccessTokenError:
        raise _unauthorized()


def require_super_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """Allow only platform-level Super Admins."""

    if current_user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions.",
        )
    return current_user


@dataclass(frozen=True)
class BusinessContext:
    """Authenticated user plus their active membership in one business."""

    user: User
    business: Business
    membership: BusinessMember


def get_business_context(
    business_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BusinessContext:
    """Resolve a business only through an active membership.

    A missing business and a missing membership deliberately return the same
    404 response so cross-tenant resource existence is not disclosed.
    """

    result = business_service.get_business_membership(
        db,
        business_id=business_id,
        user_id=current_user.id,
    )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business not found.",
        )

    business, membership = result
    return BusinessContext(
        user=current_user,
        business=business,
        membership=membership,
    )


def require_business_role(*allowed_roles: BusinessRole):
    """Build a dependency that requires one of the supplied business roles."""

    def dependency(
        context: BusinessContext = Depends(get_business_context),
    ) -> BusinessContext:
        if context.membership.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions.",
            )
        return context

    return dependency


require_business_membership = get_business_context
require_business_owner = require_business_role(BusinessRole.BUSINESS_OWNER)
require_business_staff = require_business_role(
    BusinessRole.BUSINESS_OWNER,
    BusinessRole.STAFF,
)
require_business_customer = require_business_role(
    BusinessRole.BUSINESS_OWNER,
    BusinessRole.STAFF,
    BusinessRole.CUSTOMER,
)


def ensure_self_or_super_admin(current_user: User, user_id: int) -> None:
    """Hide other users from non-admin callers instead of leaking existence."""

    if current_user.id != user_id and current_user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
