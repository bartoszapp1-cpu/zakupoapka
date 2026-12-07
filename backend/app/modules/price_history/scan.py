"""Skan produktu: pobranie ofert ze źródła, zapis obserwacji cen, ocena i alerty.

Na tym etapie jedynym źródłem jest konektor DEMO (jawnie oznaczone dane testowe).
"""
from __future__ import annotations

import json
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.config import Settings
from app.db import get_app_settings
from app.modules.deal_engine.scoring import Observation, Offer, ScoringConfig, score_offer
from app.modules.notification_service import sender
from app.modules.source_connectors import demo

HISTORY_DAYS = 90
HISTORY_STEP_DAYS = 3


def _one(conn: Connection, sql: str, **params):
    return conn.execute(text(sql), params).mappings().first()


def _ensure_demo_source_and_merchants(conn: Connection) -> tuple[int, list[int]]:
    source_id = _one(conn, """
        INSERT INTO sources (code, name, access_method, status)
        VALUES ('demo', 'Dane demonstracyjne', 'demo', 'active')
        ON CONFLICT (code) DO UPDATE SET updated_at = now() RETURNING id""")["id"]
    merchant_ids = []
    for name, domain, trust, _ in demo.DEMO_MERCHANTS:
        merchant_ids.append(_one(conn, """
            INSERT INTO merchants (name, domain, trust_score, trust_note)
            VALUES (:n, :d, :t, 'sklep demonstracyjny')
            ON CONFLICT (domain) DO UPDATE SET updated_at = now() RETURNING id""",
            n=name, d=domain, t=trust)["id"])
    return source_id, merchant_ids


def _insert_observation(conn, offer_id: int, observed_at: datetime, o: demo.DemoOffer) -> int:
    return _one(conn, """
        INSERT INTO price_observations
            (offer_id, observed_at, price_grosze, shipping_grosze, availability, source_url, raw_payload)
        VALUES (:oid, :at, :p, :s, :a, :u, CAST(:raw AS jsonb))
        RETURNING id""", oid=offer_id, at=observed_at, p=o.price_grosze, s=o.shipping_grosze,
        a=o.availability, u=o.url, raw=json.dumps({"demo": True}))["id"]


def scan_product(conn: Connection, settings: Settings, tracked_id: int,
                 now: datetime | None = None, demo_promo: bool = False) -> dict:
    """Skanuje jeden obserwowany produkt. `demo_promo=True` wymusza okazję w Sklepie Demo A."""
    now = now or datetime.now(timezone.utc)
    tp = _one(conn, "SELECT * FROM tracked_products WHERE id = :id AND is_active", id=tracked_id)
    if tp is None:
        raise LookupError("Nie ma takiego aktywnego produktu.")
    query = tp["query_text"] or tp["source_url"] or f"produkt {tracked_id}"

    source_id, merchant_ids = _ensure_demo_source_and_merchants(conn)

    variant_id = tp["variant_id"]
    if variant_id is None:
        variant_id = _one(conn, """
            INSERT INTO product_variants (name_normalized, category) VALUES (:n, 'demo') RETURNING id""",
            n=query.strip().lower())["id"]
        conn.execute(text("UPDATE tracked_products SET variant_id = :v, updated_at = now() WHERE id = :id"),
                     {"v": variant_id, "id": tracked_id})

    today = demo.offers_for_day(tracked_id, query, now.date(), promo=demo_promo)
    offer_ids = []
    for o in today:
        offer_ids.append(_one(conn, """
            INSERT INTO offers (variant_id, merchant_id, source_id, external_id, url, title_raw, match_method)
            VALUES (:v, :m, :s, :e, :u, :t, 'model')
            ON CONFLICT (source_id, external_id) DO UPDATE SET last_seen_at = now(), updated_at = now()
            RETURNING id""", v=variant_id, m=merchant_ids[o.merchant_index], s=source_id,
            e=o.external_id, u=o.url, t=o.title)["id"])

    # Pierwszy skan: dopisz historię demo z ostatnich 90 dni, żeby ocena miała punkt odniesienia.
    has_history = _one(conn, "SELECT 1 FROM price_observations po JOIN offers o ON o.id = po.offer_id "
                             "WHERE o.variant_id = :v LIMIT 1", v=variant_id)
    if not has_history:
        for days_ago in range(HISTORY_DAYS, 0, -HISTORY_STEP_DAYS):
            day = (now - timedelta(days=days_ago)).date()
            at = datetime.combine(day, time(12), tzinfo=timezone.utc)
            for o, oid in zip(demo.offers_for_day(tracked_id, query, day), offer_ids):
                _insert_observation(conn, oid, at, o)

    history_rows = conn.execute(text("""
        SELECT po.observed_at, po.total_grosze FROM price_observations po
        JOIN offers o ON o.id = po.offer_id
        WHERE o.variant_id = :v AND po.observed_at < :now ORDER BY po.observed_at"""),
        {"v": variant_id, "now": now}).all()
    history = [Observation(r.observed_at, int(r.total_grosze)) for r in history_rows]

    trusts = {r.id: (float(r.trust_score) if r.trust_score is not None else None)
              for r in conn.execute(text("SELECT id, trust_score FROM merchants WHERE id = ANY(:ids)"),
                                    {"ids": merchant_ids})}
    cfg = ScoringConfig(level_exceptional=settings.score_exceptional,
                        level_very_good=settings.score_very_good,
                        level_worth_check=settings.alert_threshold)
    threshold = tp["alert_threshold"]
    max_price = tp["max_price_grosze"]
    min_discount = float(tp["min_discount_pct"]) if tp["min_discount_pct"] is not None else None
    excluded = [w.strip().lower() for w in (tp["exclude_words"] or "").split(",") if w.strip()]
    app_settings = get_app_settings(conn)

    results = []
    for o, oid in zip(today, offer_ids):
        if any(w in o.title.lower() for w in excluded):
            continue  # oferta zawiera słowo z listy "pomijaj"
        obs_id = _insert_observation(conn, oid, now, o)
        market = [x.price_grosze + x.shipping_grosze for x in today if x is not o]
        offer = Offer(price_grosze=o.price_grosze, shipping_grosze=o.shipping_grosze, observed_at=now,
                      availability=o.availability, merchant_trust=trusts[merchant_ids[o.merchant_index]],
                      match_method="model")
        r = score_offer(offer, history, market, now, cfg)
        explanation = "\n".join(r.explanation)
        score_id = _one(conn, """
            INSERT INTO deal_scores (observation_id, algorithm_version, status, score, confidence, level,
                                     components, reference_prices, flags, explanation)
            VALUES (:o, :v, :st, :sc, :c, :l, CAST(:comp AS jsonb), CAST(:ref AS jsonb), :f, :e)
            RETURNING id""", o=obs_id, v=r.algorithm_version, st=r.status, sc=r.score,
            c=round(r.confidence, 2), l=r.level, comp=json.dumps(r.components, default=str),
            ref=json.dumps(r.reference_prices, default=str), f=list(r.flags), e=explanation)["id"]

        total = o.price_grosze + o.shipping_grosze
        ref = r.reference_prices.get("baseline_grosze") or r.reference_prices.get("market_median_grosze")
        discount = round((ref - total) / ref * 100, 1) if ref else None
        alert = (r.alert_eligible and r.score >= threshold and (max_price is None or total <= max_price)
                 and (min_discount is None or (discount is not None and discount >= min_discount)))
        sent = []
        if alert:
            msg = (f"[DEMO] Okazja {r.score}/100 ({r.level}): {o.title}\n"
                   f"Cena z dostawą: {total / 100:.2f} zł" + (f" (−{discount:.0f}% od typowej)" if discount else "")
                   + f" – {demo.DEMO_MERCHANTS[o.merchant_index][0]}\n"
                   f"{o.url}\n{explanation}")
            sent = sender.send(settings, msg, app_settings)
            for s in sent:
                conn.execute(text("INSERT INTO alerts (deal_score_id, channel, status, message, error) "
                                  "VALUES (:d, :ch, :st, :m, :e)"),
                             {"d": score_id, "ch": s["channel"], "st": s["status"], "m": msg, "e": s["error"]})
        results.append({
            "sklep": demo.DEMO_MERCHANTS[o.merchant_index][0],
            "cena_z_dostawa_zl": round(total / 100, 2),
            "rabat_proc": discount,
            "ocena": r.score, "poziom": r.level, "pewnosc": round(r.confidence, 2),
            "flagi": r.flags, "uzasadnienie": r.explanation,
            "alert": alert, "kanaly": [s["channel"] for s in sent if s["status"] == "sent"],
        })
    return {"produkt_id": tracked_id, "dane_demo": True, "czas": now.isoformat(), "oferty": results}
