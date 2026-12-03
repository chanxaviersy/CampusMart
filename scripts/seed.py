"""Populate the database with demonstration data.

Usage::

    python -m scripts.seed
"""

from __future__ import annotations

import random
from decimal import Decimal

from sqlalchemy import select

from app import models, services, schemas
from app.database import init_db, session_scope
from app.security import hash_password

SEED_PASSWORD = "campus123"

USERS = [
    ("alice@example.edu", "alice", "Alice Wong", "CS2024"),
    ("bob@example.edu", "bob", "Bob Chan", "EE2023"),
    ("carol@example.edu", "carol", "Carol Lau", "CS2025"),
    ("dave@example.edu", "dave", "Dave Ng", "MATH2022"),
]

LISTINGS = [
    ("Calculus for Engineers, 3rd edition", "books", 120.0, "like new"),
    ("Python Crash Course (2nd edition)", "books", 85.0, "good"),
    ("Sony WH-1000XM4 headphones", "electronics", 1450.0, "good"),
    ("Mechanical keyboard, brown switches", "electronics", 520.0, "like new"),
    ("IKEA study desk with drawers", "furniture", 380.0, "fair"),
    ("Adjustable office chair", "furniture", 650.0, "good"),
    ("Winter jacket, size M", "clothing", 220.0, "like new"),
    ("Running shoes, US 9", "clothing", 300.0, "good"),
    ("Graphene tennis racket", "sports", 780.0, "like new"),
    ("Yoga mat with carrying strap", "sports", 60.0, "good"),
    ("Mini fridge, 50L", "other", 280.0, "fair"),
    ("Graphing calculator (TI-84)", "other", 190.0, "good"),
]


def seed() -> None:
    """Create tables if needed and insert demo users, listings, and orders."""
    init_db()
    random.seed(20240701)

    with session_scope() as session:
        existing = session.execute(select(models.User)).scalars().first()
        if existing is not None:
            print("Database already contains data; nothing to do.")
            return

        created_users = []
        for email, username, full_name, campus_id in USERS:
            user = models.User(
                email=email,
                username=username,
                full_name=full_name,
                hashed_password=hash_password(SEED_PASSWORD),
                campus_id=campus_id,
                role=models.UserRole.STUDENT,
                credit_balance=5000.0,
            )
            session.add(user)
            created_users.append(user)
        session.flush()

        created_listings = []
        for title, category, price, condition in LISTINGS:
            seller = random.choice(created_users)
            listing = models.Listing(
                title=title,
                description=f"{condition.title()} condition, ready for a new owner on campus.",
                price=price,
                category=models.ListingCategory(category),
                condition=condition,
                seller_id=seller.id,
                view_count=random.randint(0, 240),
            )
            session.add(listing)
            created_listings.append(listing)
        session.flush()

        buyer = created_users[0]
        order_payload = schemas.OrderCreate(
            items=[schemas.OrderItemCreate(listing_id=created_listings[0].id, quantity=1)],
            payment_method=models.PaymentMethod.CAMPUS_CARD,
            shipping_address="Flat 3, Block B, North Campus",
        )
        order = services.create_order(session, buyer, order_payload)
        services.update_order_status(
            session, order, models.OrderStatus.PAID, buyer
        )
        services.update_order_status(
            session, order, models.OrderStatus.SHIPPED, buyer
        )
        services.update_order_status(
            session, order, models.OrderStatus.COMPLETED, buyer
        )
        services.add_review(
            session,
            buyer,
            schemas.ReviewCreate(
                listing_id=created_listings[0].id, rating=5, comment="Exactly as described."
            ),
        )

        second_buyer = created_users[2]
        second_order = services.create_order(
            session,
            second_buyer,
            schemas.OrderCreate(
                items=[
                    schemas.OrderItemCreate(listing_id=created_listings[2].id, quantity=1)
                ],
                payment_method=models.PaymentMethod.ALIPAY,
                shipping_address="Room 512, West Residence Hall",
            ),
        )
        for next_status in (
            models.OrderStatus.PAID,
            models.OrderStatus.SHIPPED,
            models.OrderStatus.COMPLETED,
        ):
            services.update_order_status(session, second_order, next_status, second_buyer)

        services.add_review(
            session,
            second_buyer,
            schemas.ReviewCreate(
                listing_id=created_listings[2].id, rating=4, comment="Good condition, minor wear."
            ),
        )

    print(
        f"Seeded {len(USERS)} users, {len(LISTINGS)} listings, and 2 completed orders."
    )
    print(f"Every seeded account uses the password '{SEED_PASSWORD}'.")


if __name__ == "__main__":
    seed()

_ = Decimal
