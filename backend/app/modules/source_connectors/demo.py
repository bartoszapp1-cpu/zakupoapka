"""Konektor DEMO: jawnie oznaczone, sztuczne oferty do testowania aplikacji bez prawdziwych sklepów.

Ceny są deterministyczne (zależą od id produktu i dnia), więc testy są powtarzalne.
Żadne dane stąd nie pochodzą z prawdziwego sklepu.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date

SOURCE_CODE = "demo"
DEMO_MERCHANTS = [
    # (nazwa, domena, zaufanie 0..1, koszt dostawy w groszach)
    ("Sklep Demo A", "demo-a.invalid", 0.90, 0),
    ("Sklep Demo B", "demo-b.invalid", 0.75, 1499),
    ("Sklep Demo C", "demo-c.invalid", None, 999),
]


@dataclass(frozen=True)
class DemoOffer:
    merchant_index: int
    external_id: str
    url: str
    title: str
    price_grosze: int
    shipping_grosze: int
    availability: str


def _noise(*parts: object) -> float:
    """Liczba 0..1 wyliczona z danych wejściowych (zamiast losowania)."""
    h = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(h[:4], "big") / 2**32


def base_price_grosze(tracked_id: int, query: str) -> int:
    """Cena bazowa produktu demo: 200–3000 zł."""
    return int(20000 + _noise("base", tracked_id, query) * 280000) // 100 * 100


def offers_for_day(tracked_id: int, query: str, day: date, promo: bool = False) -> list[DemoOffer]:
    base = base_price_grosze(tracked_id, query)
    result = []
    for i, (_, domain, _, shipping) in enumerate(DEMO_MERCHANTS):
        factor = 0.95 + _noise(tracked_id, i, day.isoformat()) * 0.10   # ±5%
        if promo and i == 0:
            factor = 0.72                                              # okazja demo: −28%
        price = max(100, int(base * factor) // 100 * 100 - 1)          # np. 1299,99 → 129999
        result.append(DemoOffer(
            merchant_index=i,
            external_id=f"demo-{tracked_id}-{i}",
            url=f"https://{domain}/produkt/{tracked_id}",
            title=f"[DEMO] {query}",
            price_grosze=price,
            shipping_grosze=shipping,
            availability="in_stock" if i != 2 else "limited",
        ))
    return result
