from fastapi.testclient import TestClient

from app import db
from app.main import app

client = TestClient(app)


def test_root_returns_app_info():
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["nazwa"] == "AI Deal Hunter"


def test_health_ok_when_db_up(monkeypatch):
    monkeypatch.setattr(db, "database_ok", lambda: True)
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_health_503_when_db_down(monkeypatch):
    monkeypatch.setattr(db, "database_ok", lambda: False)
    r = client.get("/health")
    assert r.status_code == 503
    assert r.json()["status"] == "error"


def test_panel_served():
    r = client.get("/panel")
    assert r.status_code == 200
    assert "AI Deal Hunter" in r.text and "text/html" in r.headers["content-type"]
