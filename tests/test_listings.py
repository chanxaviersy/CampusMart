"""Tests for listing publication, browsing, and ownership rules."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, make_listing, make_user


def test_publish_and_browse_listing(client: TestClient, db) -> None:
    """A published listing appears in search results."""
    make_user(db, "seller", "seller@example.edu")
    headers = auth_headers(client, "seller")

    created = client.post(
        "/api/v1/listings",
        json={
            "title": "Linear Algebra Textbook",
            "description": "Third edition, light highlighting.",
            "price": 95.5,
            "category": "books",
            "condition": "good",
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    listing_id = created.json()["id"]

    browse = client.get("/api/v1/listings", headers=headers)
    assert browse.status_code == 200
    payload = browse.json()
    assert payload["total"] == 1
    assert payload["items"][0]["id"] == listing_id
    assert payload["pages"] == 1


def test_search_filters_by_keyword_and_price(client: TestClient, db) -> None:
    """Keyword and price filters narrow the result set."""
    seller = make_user(db, "seller", "seller@example.edu")
    make_listing(db, seller, title="Graph Theory Notes", price=50.0)
    make_listing(db, seller, title="Mechanical Keyboard", price=400.0)
    headers = auth_headers(client, "seller")

    by_keyword = client.get("/api/v1/listings", params={"keyword": "graph"}, headers=headers)
    assert by_keyword.json()["total"] == 1

    by_price = client.get(
        "/api/v1/listings", params={"min_price": 100}, headers=headers
    )
    assert by_price.json()["total"] == 1
    assert by_price.json()["items"][0]["price"] == 400.0


def test_view_counter_increments(client: TestClient, db) -> None:
    """Reading a listing increments its view counter."""
    seller = make_user(db, "seller", "seller@example.edu")
    listing = make_listing(db, seller)
    headers = auth_headers(client, "seller")

    first = client.get(f"/api/v1/listings/{listing.id}", headers=headers)
    second = client.get(f"/api/v1/listings/{listing.id}", headers=headers)
    assert first.json()["view_count"] == 1
    assert second.json()["view_count"] == 2


def test_cannot_edit_another_users_listing(client: TestClient, db) -> None:
    """Ownership rules prevent editing someone else's listing."""
    seller = make_user(db, "seller", "seller@example.edu")
    make_user(db, "buyer", "buyer@example.edu")
    listing = make_listing(db, seller)

    buyer_headers = auth_headers(client, "buyer")
    response = client.patch(
        f"/api/v1/listings/{listing.id}", json={"price": 1.0}, headers=buyer_headers
    )
    assert response.status_code == 409


def test_inactive_listing_is_hidden_from_search(client: TestClient, db) -> None:
    """Deactivated listings drop out of the browse endpoint."""
    seller = make_user(db, "seller", "seller@example.edu")
    listing = make_listing(db, seller)
    headers = auth_headers(client, "seller")

    client.patch(f"/api/v1/listings/{listing.id}", json={"is_active": False}, headers=headers)
    browse = client.get("/api/v1/listings", headers=headers)
    assert browse.json()["total"] == 0
