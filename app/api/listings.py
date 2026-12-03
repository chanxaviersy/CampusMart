"""Listing endpoints: browse, search, publish, and manage."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status

from app import models, schemas
from app.dependencies import CurrentUser, DbSession
from app.services import (
    ConflictError,
    NotFoundError,
    create_listing,
    delete_listing,
    get_listing,
    page_count,
    record_view,
    search_listings,
    update_listing,
)

router = APIRouter(tags=["listings"])


@router.get("/listings", response_model=schemas.PaginatedListings)
def browse_listings(
    session: DbSession,
    _: CurrentUser,
    keyword: str | None = Query(default=None, max_length=120),
    category: models.ListingCategory | None = None,
    min_price: float | None = Query(default=None, ge=0),
    max_price: float | None = Query(default=None, ge=0),
    sort: str = Query(default="recent", pattern="^(recent|price_asc|price_desc|popular)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> schemas.PaginatedListings:
    """Search active listings with optional filters and pagination."""
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="min_price cannot exceed max_price",
        )

    items, total = search_listings(
        session,
        keyword=keyword,
        category=category,
        min_price=min_price,
        max_price=max_price,
        page=page,
        page_size=page_size,
        sort=sort,
    )
    return schemas.PaginatedListings(
        items=[schemas.ListingRead.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        pages=page_count(total, page_size),
    )


@router.post("/listings", response_model=schemas.ListingRead, status_code=status.HTTP_201_CREATED)
def publish_listing(
    payload: schemas.ListingCreate, session: DbSession, user: CurrentUser
) -> models.Listing:
    """Publish a new listing."""
    listing = create_listing(session, user, payload)
    session.commit()
    return listing


@router.get("/listings/{listing_id}", response_model=schemas.ListingRead)
def read_listing(listing_id: int, session: DbSession, _: CurrentUser) -> models.Listing:
    """Return one listing and increment its view counter."""
    try:
        listing = get_listing(session, listing_id)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    record_view(session, listing)
    session.commit()
    session.refresh(listing)
    return listing


@router.patch("/listings/{listing_id}", response_model=schemas.ListingRead)
def edit_listing(
    listing_id: int,
    payload: schemas.ListingUpdate,
    session: DbSession,
    user: CurrentUser,
) -> models.Listing:
    """Apply a partial update to a listing."""
    try:
        listing = get_listing(session, listing_id)
        update_listing(session, listing, payload, user)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    session.commit()
    session.refresh(listing)
    return listing


@router.delete("/listings/{listing_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_listing(listing_id: int, session: DbSession, user: CurrentUser) -> None:
    """Delete a listing owned by the caller."""
    try:
        listing = get_listing(session, listing_id)
        delete_listing(session, listing, user)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    session.commit()


@router.get("/me/listings", response_model=list[schemas.ListingRead])
def my_listings(session: DbSession, user: CurrentUser) -> list[models.Listing]:
    """Return every listing owned by the caller."""
    from sqlalchemy import select

    listings = session.execute(
        select(models.Listing)
        .where(models.Listing.seller_id == user.id)
        .order_by(models.Listing.created_at.desc())
    ).scalars()
    return list(listings)
