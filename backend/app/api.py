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
    min_rabat_proc: Optional[float] = Field(default=None, ge=0, le=100,
                                            description="Alert tylko, gdy cena jest niższa od typowej o tyle %")
    pomijaj_slowa: Optional[str] = Field(default=None, max_length=500,
                                         description="Słowa oddzielone przecinkami, np. uszkodzony, etui")


class Settings(BaseModel):
    whatsapp_telefon: Optional[str] = Field(default=None, max_length=20, pattern=r"^\+?[0-9 ]{9,16}$|^$")
    whatsapp_klucz: Optional[str] = Field(default=None, max_length=100,
                                          description="Puste = bez zmian; '-' = usuń klucz")


def _product_params(p: NewProduct, default_threshold: int) -> dict:
    return {"q": p.nazwa.strip(),
            "m": None if p.cena_maks_zl is None else round(p.cena_maks_zl * 100),
            "t": p.prog_alertu if p.prog_alertu is not None else default_threshold,
            "d": p.min_rabat_proc,
            "x": (p.pomijaj_slowa or "").strip() or None}


def _zl(grosze):
    return None if grosze is None else round(grosze / 100, 2)


@router.post("/products", status_code=201)
def add_product(p: NewProduct) -> dict:
    s = get_settings()
    with db.engine.begin() as conn:
        row = conn.execute(text("""
            INSERT INTO tracked_products (user_id, query_text, max_price_grosze, alert_threshold,
                                          min_discount_pct, exclude_words)
            VALUES (:u, :q, :m, :t, :d, :x) RETURNING id"""),
            {"u": DEMO_USER_ID, **_product_params(p, s.alert_threshold)}).first()
    return {"id": row.id, "nazwa": p.nazwa.strip()}


@router.put("/products/{product_id}")
def edit_product(product_id: int, p: NewProduct) -> dict:
    """Zmiana parametrów wyszukiwania i alertów."""
    with db.engine.begin() as conn:
        n = conn.execute(text("""
            UPDATE tracked_products SET query_text = :q, max_price_grosze = :m, alert_threshold = :t,
                   min_discount_pct = :d, exclude_words = :x, updated_at = now()
            WHERE id = :id AND is_active"""),
            {"id": product_id, **_product_params(p, get_settings().alert_threshold)}).rowcount
    if not n:
        raise HTTPException(404, "Nie ma takiego produktu.")
    return {"id": product_id, "zapisano": True}


@router.get("/products")
def list_products() -> list[dict]:
    with db.engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT tp.id, tp.query_text, tp.max_price_grosze, tp.alert_threshold, tp.min_discount_pct,
                   tp.exclude_words,
                   (SELECT min(po.total_grosze) FROM price_observations po JOIN offers o ON o.id = po.offer_id
                     WHERE o.variant_id = tp.variant_id
                       AND po.observed_at = (SELECT max(observed_at) FROM price_observations po2
                                              JOIN offers o2 ON o2.id = po2.offer_id
                                             WHERE o2.variant_id = tp.variant_id)) AS best_now
            FROM tracked_products tp WHERE tp.is_active ORDER BY tp.id""")).all()
    return [{"id": r.id, "nazwa": r.query_text, "cena_maks_zl": _zl(r.max_price_grosze),
             "prog_alertu": r.alert_threshold,
             "min_rabat_proc": None if r.min_discount_pct is None else float(r.min_discount_pct),
             "pomijaj_slowa": r.exclude_words or "", "najnizsza_cena_teraz_zl": _zl(r.best_now)} for r in rows]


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


def _settings_view(a: dict) -> dict:
    s = get_settings()
    return {"whatsapp_telefon": a.get("whatsapp_phone", ""),
            "whatsapp_klucz_ustawiony": bool(a.get("whatsapp_apikey")),
            "telegram_wlaczony": bool(s.telegram_bot_token and s.telegram_chat_id),
            "email_wlaczony": bool(s.smtp_host and s.alert_email_to)}


@router.get("/settings")
def read_settings() -> dict:
    """Ustawienia powiadomień. Klucz WhatsApp nigdy nie jest zwracany."""
    with db.engine.connect() as conn:
        return _settings_view(db.get_app_settings(conn))


@router.put("/settings")
def save_settings(body: Settings) -> dict:
    with db.engine.begin() as conn:
        def put(k, v):
            if v:
                conn.execute(text("""INSERT INTO app_settings (key, value) VALUES (:k, :v)
                    ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()"""),
                             {"k": k, "v": v})
            else:
                conn.execute(text("DELETE FROM app_settings WHERE key = :k"), {"k": k})
        if body.whatsapp_telefon is not None:
            put("whatsapp_phone", body.whatsapp_telefon.replace(" ", ""))
        if body.whatsapp_klucz == "-":
            put("whatsapp_apikey", None)
        elif body.whatsapp_klucz:
            put("whatsapp_apikey", body.whatsapp_klucz.strip())
        return _settings_view(db.get_app_settings(conn))


@router.post("/alerts/test")
def test_alert() -> dict:
    """Wysyła wiadomość testową wszystkimi skonfigurowanymi kanałami."""
    msg = "AI Deal Hunter: alert testowy. Jeśli to widzisz, powiadomienia działają."
    with db.engine.connect() as conn:
        a = db.get_app_settings(conn)
    results = sender.send(get_settings(), msg, a)
    with db.engine.begin() as conn:
        for r in results:
            conn.execute(text("INSERT INTO alerts (channel, status, message, error) VALUES (:c, :s, :m, :e)"),
                         {"c": r["channel"], "s": r["status"], "m": msg, "e": r["error"]})
    return {"wyniki": results}


# --- Ocena zakupu pod odsprzedaż -------------------------------------------------------------

class ResaleRequest(BaseModel):
    cena_zakupu_zl: float = Field(gt=0)
    ceny_porownawcze: str = Field(max_length=2000, description="Ceny podobnych ogłoszeń, np. '1500, 1550 zł; 1600'")
    platforma: str = "olx"
    koszt_dojazdu_zl: float = Field(default=0, ge=0)
    koszt_wysylki_sprzedazy_zl: float = Field(default=0, ge=0)
    stan: str = "uzywany_sprawny"
    tempo_sprzedazy: str = "srednio"
    ryzyka: list[str] = []
    sprzedaz_przed_6_mies: bool = True
    prowizja_proc: Optional[float] = Field(default=None, ge=0, le=50)


def parse_prices(txt: str) -> list[int]:
    """'1 500 zł, 1550,50; 1600' -> [150000, 155050, 160000]"""
    import re
    out = []
    for part in re.split(r"[;\n]|,(?!\d{1,2}(?:\D|$))", txt):
        digits = re.sub(r"[^\d,.]", "", part).replace(",", ".")
        if digits.count(".") > 1:
            digits = digits.replace(".", "", digits.count(".") - 1)
        try:
            v = float(digits)
        except ValueError:
            continue
        if v > 0:
            out.append(round(v * 100))
    return out


@router.get("/resale/options")
def resale_options() -> dict:
    from app.modules.deal_engine import resale
    return {"platformy": resale.PLATFORMS, "ryzyka": {k: v[2] for k, v in resale.RISKS.items()}}


@router.post("/resale/evaluate")
def resale_evaluate(req: ResaleRequest) -> dict:
    """Krytyczna ocena, czy zakup pod odsprzedaż się opłaca."""
    from app.modules.deal_engine.resale import ResaleInput, evaluate
    g = lambda x: round(x * 100)  # noqa: E731
    r = evaluate(ResaleInput(
        cena_zakupu_grosze=g(req.cena_zakupu_zl), ceny_porownawcze_grosze=parse_prices(req.ceny_porownawcze),
        platforma=req.platforma, koszt_dojazdu_grosze=g(req.koszt_dojazdu_zl),
        koszt_wysylki_sprzedazy_grosze=g(req.koszt_wysylki_sprzedazy_zl), stan=req.stan,
        tempo_sprzedazy=req.tempo_sprzedazy, ryzyka=req.ryzyka,
        sprzedaz_przed_6_mies=req.sprzedaz_przed_6_mies, prowizja_proc=req.prowizja_proc))
    return {"werdykt": r.werdykt, "zysk_zl": _zl(r.zysk_grosze), "roi_proc": r.roi_proc,
            "zysk_pesymistyczny_zl": _zl(r.zysk_pesymistyczny_grosze),
            "maks_cena_zakupu_zl": _zl(r.maks_cena_zakupu_grosze),
            "spodziewana_cena_sprzedazy_zl": _zl(r.spodziewana_cena_sprzedazy_grosze),
            "koszty_zl": {k: _zl(v) for k, v in r.koszty.items()},
            "czerwone_flagi": r.czerwone_flagi, "uzasadnienie": r.uzasadnienie}
