"""Settings, read from environment variables."""

import os
import secrets
from pathlib import Path

from sqlalchemy.pool import NullPool

TRUE_VALUES = {"1", "true", "yes", "on"}


def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in TRUE_VALUES


def is_production() -> bool:
    return bool(os.environ.get("VERCEL")) or os.environ.get("APP_ENV") == "production"


def _local_secret_key(instance_path: Path) -> str:
    """Create a random key once per machine, so local logins survive a restart."""
    key_file = instance_path / "secret_key"
    if not key_file.exists():
        key_file.write_text(secrets.token_hex(32), encoding="utf-8")
    return key_file.read_text(encoding="utf-8").strip()


def _database_url(instance_path: Path) -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        return f"sqlite:///{(instance_path / 'household.db').as_posix()}"
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


def _asset_version() -> str:
    """Changes with each deployment, so browsers can keep style and script files until then."""
    names = ("VERCEL_GIT_COMMIT_SHA", "VERCEL_DEPLOYMENT_ID")
    return next((os.environ[name][-12:] for name in names if os.environ.get(name)), "")


def engine_options(url: str) -> dict:
    """Postgres here sits behind a transaction pooler, so the app keeps no pool of its own
    and does not use named prepared statements, which such poolers may not support."""
    if url.startswith("postgresql"):
        return {"poolclass": NullPool, "connect_args": {"prepare_threshold": None}}
    return {}


def load_config(instance_path: str) -> dict:
    instance = Path(instance_path)
    production = is_production()

    if production:
        missing = [n for n in ("SECRET_KEY", "DATABASE_URL") if not os.environ.get(n, "").strip()]
        if missing:
            raise RuntimeError(f"Set these environment variables first: {', '.join(missing)}")
        secret_key = os.environ["SECRET_KEY"].strip()
    else:
        instance.mkdir(parents=True, exist_ok=True)
        secret_key = os.environ.get("SECRET_KEY", "").strip() or _local_secret_key(instance)

    url = _database_url(instance)
    return {
        "PRODUCTION": production,
        "ASSET_VERSION": _asset_version(),
        "SECRET_KEY": secret_key,
        "SQLALCHEMY_DATABASE_URI": url,
        "SQLALCHEMY_ENGINE_OPTIONS": engine_options(url),
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": production,
        "PERMANENT_SESSION_LIFETIME": 60 * 60 * 12,
        "WTF_CSRF_TIME_LIMIT": None,  # the token lasts as long as the session
        "MAX_CONTENT_LENGTH": 4 * 1024 * 1024,
        "MAX_DOCUMENT_BYTES": 2 * 1024 * 1024,
        "DEMO_MODE": _flag("DEMO_MODE"),
        "DEMO_PASSWORD": os.environ.get("DEMO_PASSWORD", "").strip(),
        "CRON_SECRET": os.environ.get("CRON_SECRET", "").strip(),
    }
