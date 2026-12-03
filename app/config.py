"""Centralized configuration for the UMBB Information & Announcement Portal."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus

APP_DIR = Path(__file__).resolve().parent
BASE_DIR = APP_DIR.parent
DB_DIR = BASE_DIR / "db"
TEMPLATES_DIR = APP_DIR / "templates"
STATIC_DIR = APP_DIR / "static"

CATEGORIES: tuple[str, ...] = (
    "Academic",
    "Event",
    "Research",
    "Administrative",
)

SESSION_COOKIE_NAME = "umbb_admin_session"
FLASH_COOKIE_NAME = "umbb_flash"


def normalize_database_url(url: str) -> str:
    """Normalize Render-style postgres:// URLs for psycopg compatibility."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql://" + cleaned[len("postgres://") :]
    return cleaned


def build_database_url_from_env() -> str:
    """Resolve DATABASE_URL or construct a PostgreSQL DSN from discrete DB_* variables."""
    raw_url = os.getenv("DATABASE_URL", "").strip()
    if raw_url:
        return normalize_database_url(raw_url)

    host = os.getenv("DB_HOST", "localhost").strip() or "localhost"
    port = os.getenv("DB_PORT", "5432").strip() or "5432"
    name = os.getenv("DB_NAME", "umbb_portal").strip() or "umbb_portal"
    user = os.getenv("DB_USER", "umbb_user").strip() or "umbb_user"
    password = os.getenv("DB_PASSWORD", "umbb_pass")

    encoded_user = quote_plus(user)
    encoded_password = quote_plus(password)
    encoded_name = quote_plus(name)
    return f"postgresql://{encoded_user}:{encoded_password}@{host}:{port}/{encoded_name}"


@dataclass(frozen=True)
class Settings:
    database_url: str
    admin_username: str
    admin_password: str
    session_secret: str
    session_max_age: int
    app_env_label: str
    db_init_max_retries: int
    db_init_retry_delay: float


def get_settings() -> Settings:
    """Load current runtime settings from environment variables."""
    try:
        session_max_age = int(os.getenv("SESSION_MAX_AGE", "28800"))
    except ValueError:
        session_max_age = 28800

    try:
        db_init_max_retries = max(1, int(os.getenv("DB_INIT_MAX_RETRIES", "15")))
    except ValueError:
        db_init_max_retries = 15

    try:
        db_init_retry_delay = max(0.1, float(os.getenv("DB_INIT_RETRY_DELAY", "1.5")))
    except ValueError:
        db_init_retry_delay = 1.5

    return Settings(
        database_url=build_database_url_from_env(),
        admin_username=os.getenv("ADMIN_USERNAME", "admin"),
        admin_password=os.getenv("ADMIN_PASSWORD", "umbb-admin-2026"),
        session_secret=os.getenv(
            "SESSION_SECRET",
            "umbb-dev-session-secret-change-in-production",
        ),
        session_max_age=session_max_age,
        app_env_label=os.getenv("APP_ENV_LABEL", "Local Development").strip()
        or "Local Development",
        db_init_max_retries=db_init_max_retries,
        db_init_retry_delay=db_init_retry_delay,
    )
