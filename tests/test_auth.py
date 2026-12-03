"""Tests for registration, login, and profile access."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_headers

REGISTRATION = {
    "email": "new.student@example.edu",
    "username": "newstudent",
    "full_name": "New Student",
    "password": "campus2024",
    "campus_id": "CS2026",
}


def test_register_and_fetch_profile(client: TestClient) -> None:
    """A new member can register and read their own profile."""
    response = client.post("/api/v1/register", json=REGISTRATION)
    assert response.status_code == 201, response.text
    assert response.json()["username"] == "newstudent"

    headers = auth_headers(client, "newstudent", "campus2024")
    profile = client.get("/api/v1/me", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["email"] == "new.student@example.edu"


def test_register_rejects_duplicate_username(client: TestClient) -> None:
    """Registering twice with the same username fails."""
    assert client.post("/api/v1/register", json=REGISTRATION).status_code == 201
    duplicate = client.post("/api/v1/register", json={**REGISTRATION, "email": "other@example.edu"})
    assert duplicate.status_code == 409


def test_register_rejects_weak_password(client: TestClient) -> None:
    """A password without digits is refused."""
    response = client.post(
        "/api/v1/register", json={**REGISTRATION, "password": "abcdefgh"}
    )
    assert response.status_code == 422


def test_login_rejects_bad_credentials(client: TestClient) -> None:
    """Wrong credentials do not issue a token."""
    client.post("/api/v1/register", json=REGISTRATION)
    response = client.post(
        "/api/v1/token", json={"username": "newstudent", "password": "wrongpass1"}
    )
    assert response.status_code == 401


def test_protected_route_requires_token(client: TestClient) -> None:
    """Browsing listings without a token is refused."""
    assert client.get("/api/v1/listings").status_code == 401


def test_invalid_token_is_rejected(client: TestClient) -> None:
    """A forged token is refused."""
    response = client.get(
        "/api/v1/listings", headers={"Authorization": "Bearer not-a-real-token"}
    )
    assert response.status_code == 401
