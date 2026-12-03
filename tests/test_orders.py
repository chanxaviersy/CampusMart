"""Tests for checkout, order transitions, credit handling, and reviews."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, make_listing, make_user


def _setup(client: TestClient, db) -> tuple[int, dict[str, str], dict[str, str]]:
    seller = make_user(db, "seller", "seller@example.edu")
    make_user(db, "buyer", "buyer@example.edu", credit=500.0)
    listing = make_listing(db, seller, price=120.0)
    return listing.id, auth_headers(client, "seller"), auth_headers(client, "buyer")


def test_checkout_creates_order_with_shipping(client: TestClient, db) -> None:
    """An order totals the subtotal plus the flat shipping fee."""
    listing_id, _, buyer_headers = _setup(client, db)
    response = client.post(
        "/api/v1/orders",
        json={"items": [{"listing_id": listing_id, "quantity": 1}]},
        headers=buyer_headers,
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["subtotal"] == 120.0
    assert payload["shipping_fee"] == 5.0
    assert payload["total"] == 125.0
    assert payload["status"] == "pending"


def test_free_shipping_above_threshold(client: TestClient, db) -> None:
    """Orders above the threshold ship for free."""
    seller = make_user(db, "seller", "seller@example.edu")
    make_user(db, "buyer", "buyer@example.edu", credit=500.0)
    listing = make_listing(db, seller, price=250.0)
    headers = auth_headers(client, "buyer")

    response = client.post(
        "/api/v1/orders",
        json={"items": [{"listing_id": listing.id, "quantity": 1}]},
        headers=headers,
    )
    assert response.json()["shipping_fee"] == 0.0
    assert response.json()["total"] == 250.0


def test_cannot_buy_own_listing(client: TestClient, db) -> None:
    """A seller cannot purchase their own listing."""
    listing_id, seller_headers, _ = _setup(client, db)
    response = client.post(
        "/api/v1/orders",
        json={"items": [{"listing_id": listing_id, "quantity": 1}]},
        headers=seller_headers,
    )
    assert response.status_code == 409


def test_payment_deducts_credit(client: TestClient, db) -> None:
    """Paying an order reduces the buyer's campus card balance."""
    listing_id, _, buyer_headers = _setup(client, db)
    order = client.post(
        "/api/v1/orders",
        json={"items": [{"listing_id": listing_id, "quantity": 1}]},
        headers=buyer_headers,
    ).json()

    paid = client.patch(
        f"/api/v1/orders/{order['id']}", json={"status": "paid"}, headers=buyer_headers
    )
    assert paid.status_code == 200, paid.text
    assert paid.json()["status"] == "paid"

    profile = client.get("/api/v1/me", headers=buyer_headers).json()
    assert profile["credit_balance"] == 375.0


def test_payment_blocked_without_credit(client: TestClient, db) -> None:
    """Payment fails when the buyer has insufficient credit."""
    seller = make_user(db, "seller", "seller@example.edu")
    make_user(db, "buyer", "buyer@example.edu", credit=10.0)
    listing = make_listing(db, seller, price=300.0)
    buyer_headers = auth_headers(client, "buyer")

    order = client.post(
        "/api/v1/orders",
        json={"items": [{"listing_id": listing.id, "quantity": 1}]},
        headers=buyer_headers,
    ).json()

    paid = client.patch(
        f"/api/v1/orders/{order['id']}", json={"status": "paid"}, headers=buyer_headers
    )
    assert paid.status_code == 409


def test_invalid_status_transition_rejected(client: TestClient, db) -> None:
    """An order cannot skip from pending to completed."""
    listing_id, _, buyer_headers = _setup(client, db)
    order = client.post(
        "/api/v1/orders",
        json={"items": [{"listing_id": listing_id, "quantity": 1}]},
        headers=buyer_headers,
    ).json()

    response = client.patch(
        f"/api/v1/orders/{order['id']}", json={"status": "completed"}, headers=buyer_headers
    )
    assert response.status_code == 409


def test_review_requires_completed_purchase(client: TestClient, db) -> None:
    """Only buyers with a completed order may review a listing."""
    listing_id, _, buyer_headers = _setup(client, db)
    order = client.post(
        "/api/v1/orders",
        json={"items": [{"listing_id": listing_id, "quantity": 1}]},
        headers=buyer_headers,
    ).json()

    too_early = client.post(
        "/api/v1/reviews",
        json={"listing_id": listing_id, "rating": 5, "comment": "Great"},
        headers=buyer_headers,
    )
    assert too_early.status_code == 409

    for status in ("paid", "shipped", "completed"):
        client.patch(
            f"/api/v1/orders/{order['id']}", json={"status": status}, headers=buyer_headers
        )

    allowed = client.post(
        "/api/v1/reviews",
        json={"listing_id": listing_id, "rating": 5, "comment": "Great"},
        headers=buyer_headers,
    )
    assert allowed.status_code == 201, allowed.text

    rating = client.get(f"/api/v1/listings/{listing_id}/rating", headers=buyer_headers)
    assert rating.json()["average_rating"] == 5.0
