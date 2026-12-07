"""Punkt wejścia API (FastAPI)."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pathlib import Path

from fastapi.responses import FileResponse, JSONResponse

from app import db
from app.api import router
from app.config import get_settings

settings = get_settings()
logging.basicConfig(level=settings.log_level)
log = logging.getLogger("deal_hunter")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        if db.init_schema():
            log.info("Założono tabele bazy danych.")
    except Exception as e:  # API ma wstać nawet bez bazy; /health pokaże problem
        log.error("Nie udało się przygotować bazy: %s", e)
    yield

app = FastAPI(
    title=settings.app_name,
    description="Osobisty asystent zakupowy: monitoring ofert, historia cen i ocena okazji.",
    version="0.2.0",
    lifespan=lifespan,
)
app.include_router(router)


@app.get("/")
def root() -> dict:
    return {
        "nazwa": settings.app_name,
        "wersja": app.version,
        "tryb_demo": settings.demo_mode,
        "panel": "/panel",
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


PANEL_FILE = Path(__file__).resolve().parent / "static" / "panel.html"


@app.get("/panel", include_in_schema=False)
def panel() -> FileResponse:
    """Panel w przeglądarce (komputer i telefon)."""
    return FileResponse(PANEL_FILE, media_type="text/html; charset=utf-8")
