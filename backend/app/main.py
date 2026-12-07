"""Punkt wejścia API (FastAPI)."""
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app import db
from app.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description="Osobisty asystent zakupowy: monitoring ofert, historia cen i ocena okazji.",
    version="0.1.0",
)


@app.get("/")
def root() -> dict:
    return {
        "nazwa": settings.app_name,
        "wersja": app.version,
        "tryb_demo": settings.demo_mode,
        "dokumentacja": "/docs",
    }


@app.get("/health")
def health() -> JSONResponse:
    """Health check używany przez Docker i monitoring."""
    db_ok = db.database_ok()
    body = {
        "status": "ok" if db_ok else "error",
        "baza_danych": "ok" if db_ok else "brak połączenia",
    }
    return JSONResponse(body, status_code=200 if db_ok else 503)
