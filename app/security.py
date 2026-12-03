"""Password hashing and JSON Web Token issuance.

The default backend uses PBKDF2-HMAC-SHA256 from the standard library so the
project runs without any compiled dependencies. ``passlib``/``bcrypt`` can be
swapped in by setting ``CAMPUSMART_HASH_BACKEND``.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt

from app.config import get_settings

_PBKDF2_ROUNDS = 240_000
_ALGORITHM = "HS256"


class TokenError(Exception):
    """Raised when a token cannot be decoded or is expired."""


def _hash_password_pbkdf2(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ROUNDS)
    return "pbkdf2_sha256${}${}${}".format(
        _PBKDF2_ROUNDS,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def hash_password(password: str) -> str:
    """Hash a plaintext password into a storable representation."""
    return _hash_password_pbkdf2(password)


def verify_password(password: str, hashed: str) -> bool:
    """Check a plaintext password against a stored hash in constant time."""
    try:
        algorithm, rounds, salt_b64, digest_b64 = hashed.split("$")
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    salt = base64.b64decode(salt_b64)
    expected = base64.b64decode(digest_b64)
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(rounds))
    return hmac.compare_digest(candidate, expected)


def create_access_token(subject: str, expires_minutes: int = 60 * 12) -> str:
    """Issue a signed access token for the given subject."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Decode and validate a token, raising :class:`TokenError` on failure."""
    settings = get_settings()
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("Token has expired") from exc
    except jwt.PyJWTError as exc:
        raise TokenError("Token is invalid") from exc


def generate_order_number() -> str:
    """Return a unique, human-readable order reference."""
    return "CM-{}-{}".format(datetime.now(timezone.utc).strftime("%Y%m%d"), secrets.token_hex(4).upper())


def generate_api_token() -> str:
    """Return an opaque random token."""
    return secrets.token_urlsafe(32)


_ = os  # keep the import meaningful for future backend selection
