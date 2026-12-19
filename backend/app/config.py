"""Configuration management for the Oculatch backend."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_ROOT / "data"


def _parse_csv_env(value: str | None, default: list[str]) -> list[str]:
    if not value:
        return list(default)
    items = [item.strip() for item in value.split(",") if item.strip()]
    return items or list(default)


def _resolve_db_path(raw_path: str) -> Path:
    if raw_path == ":memory:":
        return Path(":memory:")
    candidate = Path(raw_path)
    if candidate.is_absolute():
        return candidate
    return (BACKEND_ROOT / candidate).resolve()


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings loaded from environment variables."""

    app_name: str = "Oculatch"
    app_version: str = "1.0.0"
    env: str = field(default_factory=lambda: os.getenv("OCULATCH_ENV", "local").strip().lower())
    db_path: Path = field(
        default_factory=lambda: _resolve_db_path(os.getenv("OCULATCH_DB_PATH", "data/oculatch.db"))
    )
    host: str = field(default_factory=lambda: os.getenv("OCULATCH_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.getenv("OCULATCH_PORT", "8000")))
    cors_origins: list[str] = field(
        default_factory=lambda: _parse_csv_env(
            os.getenv("OCULATCH_CORS_ORIGINS"),
            [
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://localhost:3000",
                "http://127.0.0.1:3000",
            ],
        )
    )
    admin_key: str | None = field(
        default_factory=lambda: (os.getenv("OCULATCH_ADMIN_KEY") or "").strip() or None
    )
    log_level: str = field(default_factory=lambda: os.getenv("OCULATCH_LOG_LEVEL", "INFO").upper())

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def admin_auth_required(self) -> bool:
        return bool(self.admin_key) or self.is_production


def get_settings() -> Settings:
    """Build fresh settings from current environment variables."""
    return Settings()
