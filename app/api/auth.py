"""Authentication endpoints: registration, login, and profile."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app import models, schemas
from app.dependencies import CurrentUser, DbSession
from app.security import create_access_token
from app.services import ConflictError, NotFoundError, register_user, authenticate

router = APIRouter(tags=["auth"])

TOKEN_EXPIRY_MINUTES = 60 * 12


@router.post("/register", response_model=schemas.UserRead, status_code=status.HTTP_201_CREATED)
def register(payload: schemas.UserCreate, session: DbSession) -> models.User:
    """Register a new marketplace member."""
    try:
        user = register_user(session, payload)
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    session.commit()
    return user


@router.post("/token", response_model=schemas.TokenResponse)
def issue_token(payload: schemas.LoginRequest, session: DbSession) -> schemas.TokenResponse:
    """Exchange credentials for an access token."""
    try:
        user = authenticate(session, payload.username, payload.password)
    except NotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password"
        ) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    token = create_access_token(str(user.id), TOKEN_EXPIRY_MINUTES)
    return schemas.TokenResponse(
        access_token=token,
        expires_in=TOKEN_EXPIRY_MINUTES * 60,
        user=schemas.UserRead.model_validate(user),
    )


@router.get("/me", response_model=schemas.UserRead)
def read_profile(user: CurrentUser) -> models.User:
    """Return the authenticated member's profile."""
    return user


@router.get("/users/{user_id}", response_model=schemas.UserRead)
def read_user(user_id: int, session: DbSession, _: CurrentUser) -> models.User:
    """Return a member's public profile."""
    target = session.get(models.User, user_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return target
