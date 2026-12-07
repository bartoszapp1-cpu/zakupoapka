"""Endpointy MVP: obserwowane produkty, ręczny skan, historia cen, okazje i alert testowy."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from app import db
from app.config import get_settings
from app.modules.notification_service import sender
from app.modules.price_history.scan import scan_product

router = APIRouter()
DEMO_USER_ID = 1  # konta użytkowników dojdą w kolejnym etapie


class NewProduct(BaseModel):
    nazwa: str = Field(min_length=2, max_length=300, description="Nazwa, model lub słowa kluczowe")
    cena_maks_zl: Optional[float] = Field(default=None, gt=0, description="Alert tylko poniżej tej ceny")
    prog_alertu: Optional[int] = Field(default=None, ge=0, le=100)


def _zl(grosze):
    return None if grosze is None else round(grosze / 100, 2)


@router.post("/products", status_code=201)
def add_product(p: NewProduct) -> dict:
    s = get_settings()
    with db.engine.begin() as conn:
        row = conn.execute(text("""
            INSERT INTO tracked_products (user_id, query_text, max_price_grosze, alert_threshold)
            VALUES (:u, :q, :m, :t) RETURNING id"""),
            {"u": DEMO_USER_ID, "q": p.nazwa.strip(),
             "m": None if p.cena_maks_zl is None else round(p.cena_maks_zl * 100),
             "t": p.prog_alertu if p.prog_alertu is not None else s.alert_threshold}).first()
    return {"id": row.id, "nazwa": p.nazwa.strip()}


@router.get("/products")
def list_products() -> list[dict]:
    with db.engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT tp.id, tp.query_text, tp.max_price_grosze, tp.alert_threshold,
                   (SELECT min(po.total_grosze) FROM price_observations po JOIN offers o ON o.id = po.offer_id
                     WHERE o.variant_id = tp.variant_id
                       AND po.observed_at = (SELECT max(observed_at) FROM price_observations po2
                                              JOIN offers o2 ON o2.id = po2.offer_id
                                             WHERE o2.variant_id = tp.variant_id)) AS best_now
            FROM tracked_products tp WHERE tp.is_active ORDER BY tp.id""")).all()
    return [{"id": r.id, "nazwa": r.query_text, "cena_maks_zl": _zl(r.max_price_grosze),
             "prog_alertu": r.alert_threshold, "najnizsza_cena_teraz_zl": _zl(r.best_now)} for r in rows]


@router.delete("/products/{product_id}", status_code=204)
def remove_product(product_id: int) -> None:
    with db.engine.begin() as conn:
        n = conn.execute(text("UPDATE tracked_products SET is_active = false, updated_at = now() "
                              "WHERE id = :id AND is_active"), {"id": product_id}).rowcount
    if not n:
        raise HTTPException(404, "Nie ma takiego produktu.")


@router.post("/products/{product_id}/scan")
def scan(product_id: int, demo_okazja: bool = False) -> dict:
    """Ręczny skan. `demo_okazja=true` symuluje dużą obniżkę w Sklepie Demo A (do testu alertów)."""
    try:
        with db.engine.begin() as conn:
            return scan_product(conn, get_settings(), product_id, demo_promo=demo_okazja)
    except LookupError as e:
        raise HTTPException(404, str(e))


@router.get("/products/{product_id}/history")
def history(product_id: int) -> list[dict]:
    with db.engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT po.observed_at, m.name AS sklep, po.price_grosze, po.shipping_grosze, po.total_grosze,
                   po.availability
            FROM tracked_products tp JOIN offers o ON o.variant_id = tp.variant_id
            JOIN merchants m ON m.id = o.merchant_id JOIN price_observations po ON po.offer_id = o.id
            WHERE tp.id = :id ORDER BY po.observed_at, m.name"""), {"id": product_id}).all()
    return [{"czas": r.observed_at.isoformat(), "sklep": r.sklep, "cena_zl": _zl(r.price_grosze),
             "dostawa_zl": _zl(r.shipping_grosze), "razem_zl": _zl(r.total_grosze),
             "dostepnosc": r.availability} for r in rows]


@router.get("/deals")
def deals(limit: int = 20, product_id: Optional[int] = None) -> list[dict]:
    """Ostatnie oceny (najnowsze, w ramach skanu najwyższy wynik najpierw)."""
    with db.engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT ds.score, ds.level, ds.confidence, ds.flags, ds.explanation, ds.computed_at,
                   o.title_raw, o.url, m.name AS sklep, po.total_grosze
            FROM deal_scores ds JOIN price_observations po ON po.id = ds.observation_id
            JOIN offers o ON o.id = po.offer_id JOIN merchants m ON m.id = o.merchant_id
            WHERE CAST(:p AS bigint) IS NULL
               OR o.variant_id = (SELECT variant_id FROM tracked_products WHERE id = CAST(:p AS bigint))
            ORDER BY ds.computed_at DESC, ds.score DESC LIMIT :l"""),
            {"l": min(max(limit, 1), 100), "p": product_id}).all()
    return [{"ocena": r.score, "poziom": r.level, "pewnosc": float(r.confidence), "produkt": r.title_raw,
             "sklep": r.sklep, "razem_zl": _zl(r.total_grosze), "link": r.url, "flagi": list(r.flags),
             "uzasadnienie": r.explanation.split("\n"), "czas": r.computed_at.isoformat()} for r in rows]


@router.post("/alerts/test")
def test_alert() -> dict:
    """Wysyła wiadomość testową wszystkimi skonfigurowanymi kanałami."""
    msg = "AI Deal Hunter: alert testowy. Jeśli to widzisz, powiadomienia działają."
    results = sender.send(get_settings(), msg)
    with db.engine.begin() as conn:
        for r in results:
            conn.execute(text("INSERT INTO alerts (channel, status, message, error) VALUES (:c, :s, :m, :e)"),
                         {"c": r["channel"], "s": r["status"], "m": msg, "e": r["error"]})
    return {"wyniki": results}
