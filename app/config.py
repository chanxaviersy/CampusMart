"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@dataclass(frozen=True)
class Settings:
    """Runtime settings for the CampusMart service."""

    database_url: str = field(
        default_factory=lambda: os.getenv(
            "CAMPUSMART_DATABASE_URL",
            f"sqlite:///{DEFAULT_DATA_DIR / 'campusmart.db'}",
        )
    )
    jwt_secret: str = field(
        default_factory=lambda: os.getenv(
            "CAMPUSMART_JWT_SECRET",
            "dev-only-secret-change-me-in-production",
        )
    )
    jwt_algorithm: str = "HS256"
    app_name: str = "CampusMart"
    app_version: str = "1.0.0"
    api_prefix: str = "/api/v1"
    pagination_default: int = 20
    pagination_max: int = 100

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


def get_settings() -> Settings:
    """Return the active settings instance."""
    return Settings()
