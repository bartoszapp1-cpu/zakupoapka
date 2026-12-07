"""Połączenie z bazą PostgreSQL (SQLAlchemy 2) i zakładanie schematu."""
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import get_settings

SCHEMA_FILE = Path(__file__).resolve().parent.parent / "db" / "schema.sql"

engine = create_engine(get_settings().database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    """Baza dla przyszłych modeli ORM."""


def database_ok() -> bool:
    """Zwraca True, jeśli baza odpowiada na proste zapytanie."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


# Zmiany dla baz założonych wcześniejszą wersją (bezpieczne do wielokrotnego uruchomienia).
MIGRATIONS = [
    "ALTER TABLE tracked_products ADD COLUMN IF NOT EXISTS exclude_words TEXT",
    """CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL,
       updated_at TIMESTAMPTZ NOT NULL DEFAULT now())""",
]


def get_app_settings(conn) -> dict:
    return {r.key: r.value for r in conn.execute(text("SELECT key, value FROM app_settings"))}


def init_schema(eng=None) -> bool:
    """Zakłada tabele z db/schema.sql, jeśli baza jest pusta. Zwraca True, gdy założono."""
    eng = eng or engine
    with eng.begin() as conn:
        exists = conn.execute(text("SELECT to_regclass('public.sources')")).scalar()
        if exists:
            for m in MIGRATIONS:
                conn.exec_driver_sql(m)
            return False
        conn.exec_driver_sql(SCHEMA_FILE.read_text(encoding="utf-8"))
    return True
