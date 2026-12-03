"""Aggregator and dashboard endpoints for sellers and staff."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import func, select

from app import models
from app.dependencies import AdminUser, CurrentUser, DbSession, StaffUser
from app.services import seller_stats

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/seller")
def seller_dashboard(session: DbSession, user: CurrentUser) -> dict[str, float]:
    """Return aggregate listing and revenue figures for the caller."""
    return seller_stats(session, user.id)


@router.get("/dashboard/admin")
def admin_dashboard(session: DbSession, _: AdminUser) -> dict[str, float]:
    """Return platform-wide counters for administrators."""
    users = session.execute(select(func.count()).select_from(models.User)).scalar_one()
    listings = session.execute(select(func.count()).select_from(models.Listing)).scalar_one()
    orders = session.execute(select(func.count()).select_from(models.Order)).scalar_one()
    revenue = session.execute(
        select(func.coalesce(func.sum(models.Order.total), 0.0)).where(
            models.Order.status.in_(
                [models.OrderStatus.PAID, models.OrderStatus.SHIPPED, models.OrderStatus.COMPLETED]
            )
        )
    ).scalar_one()
    return {
        "users": float(users),
        "listings": float(listings),
        "orders": float(orders),
        "gross_revenue": round(float(revenue), 2),
    }


@router.get("/dashboard/categories")
def category_breakdown(session: DbSession, _: StaffUser) -> list[dict[str, object]]:
    """Return listing counts grouped by category."""
    rows = session.execute(
        select(models.Listing.category, func.count(models.Listing.id))
        .group_by(models.Listing.category)
    ).all()
    return [{"category": category.value, "listing_count": count} for category, count in rows]
