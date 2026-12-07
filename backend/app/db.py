"""Połączenie z bazą PostgreSQL (SQLAlchemy 2)."""
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import get_settings

engine = create_engine(get_settings().database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    """Baza dla modeli tabel (users, tracked_products, offers, ... – etap 2)."""


def database_ok() -> bool:
    """Zwraca True, jeśli baza odpowiada na proste zapytanie."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
