"""Test MVP na prawdziwym PostgreSQL. Uruchamia się tylko, gdy ustawiono TEST_DATABASE_URL
(baza zostanie WYCZYSZCZONA)."""
import os

import pytest
from sqlalchemy import create_engine, text

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="brak TEST_DATABASE_URL")


@pytest.fixture()
def client(monkeypatch):
    from fastapi.testclient import TestClient
    from app import db
    from app.main import app
    eng = create_engine(URL)
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    monkeypatch.setattr(db, "engine", eng)
    with TestClient(app) as cl:  # uruchamia zakładanie schematu
        yield cl


def test_full_demo_flow(client):
    pid = client.post("/products", json={"nazwa": "Słuchawki XYZ-100"}).json()["id"]

    normal = client.post(f"/products/{pid}/scan").json()
    assert normal["dane_demo"] is True and len(normal["oferty"]) == 3
    assert not any(o["alert"] for o in normal["oferty"])

    promo = client.post(f"/products/{pid}/scan", params={"demo_okazja": True}).json()
    best = max(promo["oferty"], key=lambda o: o["ocena"])
    assert best["sklep"] == "Sklep Demo A" and best["ocena"] >= 60 and best["alert"]
    assert "log" in best["kanaly"]

    hist = client.get(f"/products/{pid}/history").json()
    assert len(hist) == 3 * 30 + 3 + 3
    assert client.get("/products").json()[0]["najnizsza_cena_teraz_zl"] == best["cena_z_dostawa_zl"]
    assert client.get("/deals").json()[0]["ocena"] == best["ocena"]
    assert client.get("/deals", params={"product_id": pid, "limit": 3}).json()[0]["ocena"] == best["ocena"]
    assert client.post("/alerts/test").json()["wyniki"][-1]["channel"] == "log"
    assert client.delete(f"/products/{pid}").status_code == 204
    assert client.post(f"/products/{pid}/scan").status_code == 404


def test_params_and_whatsapp_settings(client, monkeypatch):
    from app.modules.notification_service import sender
    calls = []
    monkeypatch.setattr(sender, "_whatsapp", lambda phone, key, text: calls.append((phone, key, text)))

    pid = client.post("/products", json={"nazwa": "Odkurzacz ABC", "min_rabat_proc": 50}).json()["id"]
    client.post(f"/products/{pid}/scan")
    promo = client.post(f"/products/{pid}/scan", params={"demo_okazja": True}).json()
    best = max(promo["oferty"], key=lambda o: o["ocena"])
    assert best["ocena"] >= 60 and best["rabat_proc"] < 50 and not best["alert"]  # rabat za mały

    assert client.put(f"/products/{pid}", json={"nazwa": "Odkurzacz ABC", "min_rabat_proc": 20,
                                                "pomijaj_slowa": "uszkodzony"}).status_code == 200
    p = client.get("/products").json()[0]
    assert p["min_rabat_proc"] == 20 and p["pomijaj_slowa"] == "uszkodzony"

    s = client.put("/settings", json={"whatsapp_telefon": "+48 600 100 200", "whatsapp_klucz": "123456"}).json()
    assert s == {"whatsapp_telefon": "+48600100200", "whatsapp_klucz_ustawiony": True,
                 "telegram_wlaczony": False, "email_wlaczony": False}
    assert "123456" not in client.get("/settings").text
    promo = client.post(f"/products/{pid}/scan", params={"demo_okazja": True}).json()
    best = max(promo["oferty"], key=lambda o: o["ocena"])
    assert best["alert"] and "whatsapp" in best["kanaly"]
    assert calls and calls[-1][:2] == ("+48600100200", "123456") and "Odkurzacz ABC" in calls[-1][2]

    client.put(f"/products/{pid}", json={"nazwa": "Odkurzacz ABC", "pomijaj_slowa": "odkurzacz"})
    assert client.post(f"/products/{pid}/scan").json()["oferty"] == []  # wszystko pominięte
    assert client.put("/settings", json={"whatsapp_klucz": "-"}).json()["whatsapp_klucz_ustawiony"] is False
