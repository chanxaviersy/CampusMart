"""Tests for password hashing and token handling."""

from __future__ import annotations

import pytest

from app.security import (
    TokenError,
    create_access_token,
    decode_access_token,
    generate_order_number,
    hash_password,
    verify_password,
)


def test_password_round_trip() -> None:
    """A password verifies against its own hash."""
    hashed = hash_password("campus2024")
    assert hashed != "campus2024"
    assert verify_password("campus2024", hashed)
    assert not verify_password("wrong-password", hashed)


def test_password_hashes_are_salted() -> None:
    """Two hashes of the same password differ."""
    assert hash_password("same-password") != hash_password("same-password")


def test_malformed_hash_is_rejected() -> None:
    """A malformed stored hash never authenticates."""
    assert not verify_password("anything", "not-a-valid-hash")


def test_token_round_trip() -> None:
    """An issued token decodes back to its subject."""
    token = create_access_token("42")
    payload = decode_access_token(token)
    assert payload["sub"] == "42"


def test_tampered_token_is_rejected() -> None:
    """A modified signature fails validation."""
    token = create_access_token("42")
    with pytest.raises(TokenError):
        decode_access_token(token[:-4] + "aaaa")


def test_order_numbers_are_unique() -> None:
    """Generated order numbers do not collide."""
    numbers = {generate_order_number() for _ in range(200)}
    assert len(numbers) == 200
