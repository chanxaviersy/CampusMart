"""Authentication dependencies and route guards."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app import models, services
from app.database import get_db
from app.security import TokenError, decode_access_token

CREDENTIALS_ERROR = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


def current_user(
    authorization: Annotated[str | None, Header()] = None,
    session: Session = Depends(get_db),
) -> models.User:
    """Resolve the authenticated user from the bearer token."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise CREDENTIALS_ERROR

    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = decode_access_token(token)
    except TokenError as exc:
        raise CREDENTIALS_ERROR from exc

    subject = payload.get("sub")
    if subject is None:
        raise CREDENTIALS_ERROR

    try:
        user_id = int(subject)
    except (TypeError, ValueError) as exc:
        raise CREDENTIALS_ERROR from exc

    user = session.get(models.User, user_id)
    if user is None or not user.is_active:
        raise CREDENTIALS_ERROR
    return user


def require_staff(user: Annotated[models.User, Depends(current_user)]) -> models.User:
    """Require the caller to hold the staff role."""
    if user.role not in (models.UserRole.STAFF, models.UserRole.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Staff privileges are required"
        )
    return user


def require_admin(user: Annotated[models.User, Depends(current_user)]) -> models.User:
    """Require the caller to hold the admin role."""
    if user.role != models.UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Administrator privileges are required"
        )
    return user


CurrentUser = Annotated[models.User, Depends(current_user)]
StaffUser = Annotated[models.User, Depends(require_staff)]
AdminUser = Annotated[models.User, Depends(require_admin)]
DbSession = Annotated[Session, Depends(get_db)]

__all__ = ["CurrentUser", "StaffUser", "AdminUser", "DbSession", "services"]
