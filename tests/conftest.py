"""Shared pytest fixtures for the CampusMart test suite."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

TEST_DB_PATH = os.path.join(tempfile.mkdtemp(prefix="campusmart-test-"), "test.db")
os.environ["CAMPUSMART_DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"
os.environ["CAMPUSMART_JWT_SECRET"] = "test-secret-value-that-is-long-enough-for-hmac-sha256"

from app import models, schemas  # noqa: E402
from app.database import get_engine, get_session_factory, init_db, reset_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402
from app.security import hash_password  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_database() -> Iterator[None]:
    """Drop and recreate the schema so each test starts from a clean state."""
    reset_engine()
    engine = get_engine()
    Base.metadata.drop_all(bind=engine)
    init_db()
    yield
    reset_engine()


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Return a FastAPI test client bound to the test database."""
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db() -> Iterator[Session]:
    """Return a session bound to the test database with data committed."""
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    finally:
        session.close()


def make_user(
    session: Session,
    username: str = "seller",
    email: str | None = None,
    role: models.UserRole = models.UserRole.STUDENT,
    credit: float = 1000.0,
) -> models.User:
    """Insert and return a test user."""
    user = models.User(
        email=email or f"{username}@example.edu",
        username=username,
        full_name=username.title(),
        hashed_password=hash_password("testpass123"),
        campus_id="CS2024",
        role=role,
        credit_balance=credit,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def make_listing(
    session: Session,
    seller: models.User,
    title: str = "Test Listing",
    price: float = 100.0,
    category: models.ListingCategory = models.ListingCategory.BOOKS,
) -> models.Listing:
    """Insert and return a test listing."""
    listing = models.Listing(
        title=title,
        description="A listing created for tests.",
        price=price,
        category=category,
        condition="good",
        seller_id=seller.id,
    )
    session.add(listing)
    session.commit()
    session.refresh(listing)
    return listing


def auth_headers(client: TestClient, username: str, password: str = "testpass123") -> dict[str, str]:
    """Return an Authorization header for the given account."""
    response = client.post(
        "/api/v1/token", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def accounts(db: Session) -> dict[str, models.User]:
    """Create a small set of accounts used across the test suite."""
    return {
        "seller": make_user(db, "seller", "seller@example.edu"),
        "buyer": make_user(db, "buyer", "buyer@example.edu"),
        "admin": make_user(
            db, "admin", "admin@example.edu", role=models.UserRole.ADMIN
        ),
    }


__all__ = [
    "make_user",
    "make_listing",
    "auth_headers",
    "schemas",
]
