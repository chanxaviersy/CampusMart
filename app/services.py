"""Business logic for listings, checkout, reviews, and accounts."""

from __future__ import annotations

import math
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import models, schemas
from app.config import get_settings
from app.security import generate_order_number, hash_password


class ServiceError(Exception):
    """Raised when a business rule rejects an operation."""


class NotFoundError(ServiceError):
    """Raised when a referenced record does not exist."""


class ConflictError(ServiceError):
    """Raised when an operation conflicts with the current state."""


@dataclass(frozen=True)
class ShippingQuote:
    """Shipping cost breakdown for an order."""

    subtotal: float
    shipping_fee: float
    total: float


def register_user(session: Session, payload: schemas.UserCreate) -> models.User:
    """Create a new member, rejecting duplicate email or username."""
    existing = session.execute(
        select(models.User).where(
            (models.User.email == payload.email)
            | (models.User.username == payload.username)
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictError("Email or username is already registered")

    user = models.User(
        email=payload.email,
        username=payload.username,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        campus_id=payload.campus_id,
        role=models.UserRole.STUDENT,
    )
    session.add(user)
    session.flush()
    return user


def authenticate(session: Session, username: str, password: str) -> models.User:
    """Look up a member and verify their password."""
    from app.security import verify_password

    user = session.execute(
        select(models.User).where(models.User.username == username)
    ).scalar_one_or_none()
    if user is None or not verify_password(password, user.hashed_password):
        raise NotFoundError("Invalid username or password")
    if not user.is_active:
        raise ConflictError("This account has been deactivated")
    return user


def get_listing(session: Session, listing_id: int) -> models.Listing:
    """Fetch a listing or raise :class:`NotFoundError`."""
    listing = session.get(models.Listing, listing_id)
    if listing is None:
        raise NotFoundError(f"Listing {listing_id} was not found")
    return listing


def create_listing(
    session: Session, seller: models.User, payload: schemas.ListingCreate
) -> models.Listing:
    """Publish a new listing owned by ``seller``."""
    listing = models.Listing(
        title=payload.title,
        description=payload.description,
        price=payload.price,
        category=payload.category,
        condition=payload.condition,
        seller_id=seller.id,
    )
    session.add(listing)
    session.flush()
    return listing


def update_listing(
    session: Session,
    listing: models.Listing,
    payload: schemas.ListingUpdate,
    actor: models.User,
) -> models.Listing:
    """Apply a partial update, enforcing ownership or admin rights."""
    if listing.seller_id != actor.id and actor.role != models.UserRole.ADMIN:
        raise ConflictError("You can only edit your own listings")

    data = payload.model_dump(exclude_unset=True)
    if data.get("is_active") is False and listing.order_items:
        raise ConflictError("A listing with active orders cannot be deactivated")
    for key, value in data.items():
        setattr(listing, key, value)
    session.flush()
    return listing


def delete_listing(session: Session, listing: models.Listing, actor: models.User) -> None:
    """Remove a listing, enforcing ownership or admin rights."""
    if listing.seller_id != actor.id and actor.role != models.UserRole.ADMIN:
        raise ConflictError("You can only delete your own listings")
    if listing.order_items:
        raise ConflictError("A listing with order history cannot be deleted")
    session.delete(listing)
    session.flush()


def record_view(session: Session, listing: models.Listing) -> int:
    """Increment and return the view counter for a listing."""
    listing.view_count += 1
    session.flush()
    return listing.view_count


def quote_shipping(subtotal: float) -> ShippingQuote:
    """Compute shipping fee and order total for a subtotal.

    Orders at or above the free-shipping threshold ship free; otherwise a flat
    fee applies.
    """
    from app.schemas import FREE_SHIPPING_THRESHOLD, SHIPPING_FLAT_FEE

    if subtotal <= 0:
        return ShippingQuote(subtotal=subtotal, shipping_fee=0.0, total=subtotal)
    shipping_fee = 0.0 if subtotal >= FREE_SHIPPING_THRESHOLD else SHIPPING_FLAT_FEE
    return ShippingQuote(
        subtotal=round(subtotal, 2),
        shipping_fee=shipping_fee,
        total=round(subtotal + shipping_fee, 2),
    )


def create_order(
    session: Session, buyer: models.User, payload: schemas.OrderCreate
) -> models.Order:
    """Place an order, validating listings and availability."""
    listings: list[models.Listing] = []
    for item in payload.items:
        listing = get_listing(session, item.listing_id)
        if not listing.is_active:
            raise ConflictError(f"Listing {listing.id} is no longer available")
        if listing.seller_id == buyer.id:
            raise ConflictError("You cannot purchase your own listing")
        listings.append(listing)

    subtotal = sum(listing.price * item.quantity for listing, item in zip(listings, payload.items))
    quote = quote_shipping(subtotal)

    order = models.Order(
        order_number=generate_order_number(),
        buyer_id=buyer.id,
        status=models.OrderStatus.PENDING,
        payment_method=payload.payment_method,
        subtotal=quote.subtotal,
        shipping_fee=quote.shipping_fee,
        total=quote.total,
        shipping_address=payload.shipping_address,
    )
    session.add(order)
    session.flush()

    for listing, item in zip(listings, payload.items):
        session.add(
            models.OrderItem(
                order_id=order.id,
                listing_id=listing.id,
                quantity=item.quantity,
                unit_price=listing.price,
                line_total=round(listing.price * item.quantity, 2),
            )
        )
    session.flush()
    return order


_ALLOWED_TRANSITIONS: dict[models.OrderStatus, set[models.OrderStatus]] = {
    models.OrderStatus.PENDING: {models.OrderStatus.PAID, models.OrderStatus.CANCELLED},
    models.OrderStatus.PAID: {models.OrderStatus.SHIPPED, models.OrderStatus.CANCELLED},
    models.OrderStatus.SHIPPED: {models.OrderStatus.COMPLETED},
    models.OrderStatus.COMPLETED: set(),
    models.OrderStatus.CANCELLED: set(),
}


def update_order_status(
    session: Session, order: models.Order, new_status: models.OrderStatus, actor: models.User
) -> models.Order:
    """Transition an order, enforcing the allowed state machine."""
    if order.buyer_id != actor.id and actor.role != models.UserRole.ADMIN:
        raise ConflictError("You can only update your own orders")
    if new_status == order.status:
        return order
    if new_status not in _ALLOWED_TRANSITIONS[order.status]:
        raise ConflictError(
            f"Cannot move an order from {order.status.value} to {new_status.value}"
        )

    if new_status == models.OrderStatus.CANCELLED and order.status == models.OrderStatus.PAID:
        refund = order.total
        order.buyer.credit_balance = round(order.buyer.credit_balance + refund, 2)
        order.status = models.OrderStatus.CANCELLED
        session.flush()
        return order

    if new_status == models.OrderStatus.PAID:
        buyer = order.buyer
        if buyer.credit_balance < order.total:
            raise ConflictError("Insufficient campus card credit to complete this order")
        buyer.credit_balance = round(buyer.credit_balance - order.total, 2)

    order.status = new_status
    session.flush()
    return order


def add_review(
    session: Session, reviewer: models.User, payload: schemas.ReviewCreate
) -> models.Review:
    """Leave a review, requiring a completed purchase of the listing."""
    listing = get_listing(session, payload.listing_id)
    completed = session.execute(
        select(models.OrderItem)
        .join(models.Order)
        .where(
            models.Order.buyer_id == reviewer.id,
            models.Order.status == models.OrderStatus.COMPLETED,
            models.OrderItem.listing_id == listing.id,
        )
    ).scalars().first()
    if completed is None:
        raise ConflictError("You can only review listings you have purchased")

    existing = session.execute(
        select(models.Review).where(
            models.Review.listing_id == listing.id,
            models.Review.reviewer_id == reviewer.id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ConflictError("You have already reviewed this listing")

    review = models.Review(
        listing_id=listing.id,
        reviewer_id=reviewer.id,
        rating=payload.rating,
        comment=payload.comment,
    )
    session.add(review)
    session.flush()
    return review


def listing_reviews(session: Session, listing_id: int) -> list[models.Review]:
    """Return all reviews for a listing, newest first."""
    return list(
        session.execute(
            select(models.Review)
            .where(models.Review.listing_id == listing_id)
            .order_by(models.Review.created_at.desc())
        ).scalars()
    )


def average_rating(session: Session, listing_id: int) -> float | None:
    """Return the mean review rating for a listing, or ``None`` when unrated."""
    value = session.execute(
        select(func.avg(models.Review.rating)).where(models.Review.listing_id == listing_id)
    ).scalar()
    return round(float(value), 2) if value is not None else None


def search_listings(
    session: Session,
    *,
    keyword: str | None = None,
    category: models.ListingCategory | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    page: int = 1,
    page_size: int = 20,
    sort: str = "recent",
) -> tuple[list[models.Listing], int]:
    """Search active listings with filters, sorting, and pagination."""
    settings = get_settings()
    page = max(1, page)
    page_size = min(max(1, page_size), settings.pagination_max)

    query = select(models.Listing).where(models.Listing.is_active.is_(True))

    if keyword:
        pattern = f"%{keyword.strip()}%"
        query = query.where(
            models.Listing.title.ilike(pattern) | models.Listing.description.ilike(pattern)
        )
    if category is not None:
        query = query.where(models.Listing.category == category)
    if min_price is not None:
        query = query.where(models.Listing.price >= min_price)
    if max_price is not None:
        query = query.where(models.Listing.price <= max_price)

    if sort == "price_asc":
        query = query.order_by(models.Listing.price.asc())
    elif sort == "price_desc":
        query = query.order_by(models.Listing.price.desc())
    elif sort == "popular":
        query = query.order_by(models.Listing.view_count.desc())
    else:
        query = query.order_by(models.Listing.created_at.desc())

    total = session.execute(
        select(func.count()).select_from(query.subquery())
    ).scalar_one()
    items = list(
        session.execute(query.limit(page_size).offset((page - 1) * page_size)).scalars()
    )
    return items, total


def seller_stats(session: Session, seller_id: int) -> dict[str, float]:
    """Aggregate listing and revenue statistics for a seller."""
    listing_count = session.execute(
        select(func.count())
        .select_from(models.Listing)
        .where(models.Listing.seller_id == seller_id)
    ).scalar_one()
    sold_value = session.execute(
        select(func.coalesce(func.sum(models.OrderItem.line_total), 0.0))
        .join(models.Order)
        .where(
            models.Order.status == models.OrderStatus.COMPLETED,
            models.OrderItem.listing_id.in_(
                select(models.Listing.id).where(models.Listing.seller_id == seller_id)
            ),
        )
    ).scalar_one()
    total_views = session.execute(
        select(func.coalesce(func.sum(models.Listing.view_count), 0))
        .where(models.Listing.seller_id == seller_id)
    ).scalar_one()
    return {
        "active_listings": float(listing_count),
        "completed_revenue": round(float(sold_value), 2),
        "total_views": float(total_views),
    }


def page_count(total: int, page_size: int) -> int:
    """Return the number of pages for a result set."""
    return max(1, math.ceil(total / page_size)) if page_size else 1
