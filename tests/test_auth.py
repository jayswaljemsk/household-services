"""Registering, signing in and staying signed in."""

import pytest

from household import create_app


def test_production_refuses_to_start_without_a_secret_key(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "")
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/x")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app()
