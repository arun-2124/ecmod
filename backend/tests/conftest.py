"""Shared Pytest fixtures providing isolated SQLite test databases."""

from __future__ import annotations

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    db_file = tmp_path / "oculatch_test.db"
    settings = Settings(
        env="local",
        db_path=db_file,
        admin_key=None,
        log_level="WARNING",
    )
    app = create_app(settings=settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def protected_client(tmp_path: Path) -> TestClient:
    db_file = tmp_path / "oculatch_prod_test.db"
    settings = Settings(
        env="production",
        db_path=db_file,
        admin_key="super-secret-oculatch-key",
        log_level="WARNING",
    )
    app = create_app(settings=settings)
    with TestClient(app) as test_client:
        yield test_client
