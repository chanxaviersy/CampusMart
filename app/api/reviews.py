"""Review endpoints: create a review and read listing feedback."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app import models, schemas
from app.dependencies import CurrentUser, DbSession
from app.services import (
    ConflictError,
    NotFoundError,
    add_review,
    average_rating,
    get_listing,
    listing_reviews,
)

router = APIRouter(tags=["reviews"])


@router.post("/reviews", response_model=schemas.ReviewRead, status_code=status.HTTP_201_CREATED)
def create_review(
    payload: schemas.ReviewCreate, session: DbSession, user: CurrentUser
) -> models.Review:
    """Leave a review on a purchased listing."""
    try:
        review = add_review(session, user, payload)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    session.commit()
    return review


@router.get("/listings/{listing_id}/reviews", response_model=list[schemas.ReviewRead])
def read_reviews(listing_id: int, session: DbSession, _: CurrentUser) -> list[models.Review]:
    """Return every review left on a listing."""
    try:
        get_listing(session, listing_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return listing_reviews(session, listing_id)


@router.get("/listings/{listing_id}/rating")
def read_rating(listing_id: int, session: DbSession, _: CurrentUser) -> dict[str, float | None]:
    """Return the average rating for a listing."""
    try:
        get_listing(session, listing_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"listing_id": listing_id, "average_rating": average_rating(session, listing_id)}
