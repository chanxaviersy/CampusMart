"""Order endpoints: checkout, listing, and status transitions."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from app import models, schemas
from app.dependencies import CurrentUser, DbSession
from app.services import (
    ConflictError,
    NotFoundError,
    create_order,
    quote_shipping,
    update_order_status,
)

router = APIRouter(tags=["orders"])


@router.get("/shipping-quote")
def shipping_quote(subtotal: float = Query(..., ge=0)) -> dict[str, float]:
    """Quote shipping cost for a given subtotal."""
    quote = quote_shipping(subtotal)
    return {
        "subtotal": quote.subtotal,
        "shipping_fee": quote.shipping_fee,
        "total": quote.total,
    }


@router.post("/orders", response_model=schemas.OrderRead, status_code=status.HTTP_201_CREATED)
def place_order(
    payload: schemas.OrderCreate, session: DbSession, user: CurrentUser
) -> models.Order:
    """Place an order for one or more listings."""
    try:
        order = create_order(session, user, payload)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    session.commit()
    session.refresh(order)
    return order


@router.get("/orders", response_model=list[schemas.OrderRead])
def my_orders(session: DbSession, user: CurrentUser) -> list[models.Order]:
    """Return every order placed by the caller, newest first."""
    orders = session.execute(
        select(models.Order)
        .where(models.Order.buyer_id == user.id)
        .order_by(models.Order.created_at.desc())
    ).scalars()
    return list(orders)


@router.get("/orders/{order_id}", response_model=schemas.OrderRead)
def read_order(order_id: int, session: DbSession, user: CurrentUser) -> models.Order:
    """Return one order."""
    order = session.get(models.Order, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.buyer_id != user.id and user.role != models.UserRole.ADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your order")
    return order


@router.patch("/orders/{order_id}", response_model=schemas.OrderRead)
def transition_order(
    order_id: int,
    payload: schemas.OrderStatusUpdate,
    session: DbSession,
    user: CurrentUser,
) -> models.Order:
    """Move an order through its lifecycle."""
    order = session.get(models.Order, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    try:
        update_order_status(session, order, payload.status, user)
    except ConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    session.commit()
    session.refresh(order)
    return order


@router.get("/seller/orders", response_model=list[schemas.OrderRead])
def sales_orders(session: DbSession, user: CurrentUser) -> list[models.Order]:
    """Return orders that include the caller's listings."""
    seller_listing_ids = select(models.Listing.id).where(models.Listing.seller_id == user.id)
    orders = session.execute(
        select(models.Order)
        .join(models.OrderItem)
        .where(models.OrderItem.listing_id.in_(seller_listing_ids))
        .distinct()
        .order_by(models.Order.created_at.desc())
    ).scalars()
    return list(orders)
