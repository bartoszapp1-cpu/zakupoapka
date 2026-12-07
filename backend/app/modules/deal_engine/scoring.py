"""Ocena okazji 0–100 dla AI Deal Hunter.

Zasady:
- wynik jest deterministyczny: te same dane wejściowe i ta sama wersja => ten sam wynik,
- cena przekreślona (list_price) NIGDY nie podnosi wyniku; służy tylko do wykrywania
  pozornych promocji,
- brak historii lub danych z innych sklepów nie daje punktów i obniża pewność,
- każdy wynik zawiera składniki, ceny odniesienia, flagi i uzasadnienie po polsku.

Kwoty są w groszach (int).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from statistics import median
from typing import Optional

ALGORITHM_VERSION = "1.0.0"

AVAILABILITY_VALUES = {"in_stock", "limited", "preorder", "out_of_stock", "unknown"}
MATCH_VALUES = {"gtin", "mpn", "model", "fuzzy"}


@dataclass(frozen=True)
class Observation:
    """Historyczny odczyt ceny łącznej (cena + dostawa) tego samego wariantu."""
    observed_at: datetime
    total_grosze: int


@dataclass(frozen=True)
class Offer:
    price_grosze: Optional[int]
    shipping_grosze: Optional[int]          # None = koszt dostawy nieznany
    observed_at: datetime
    availability: str = "unknown"
    merchant_trust: Optional[float] = None  # 0..1, None = nieznana
    match_method: str = "fuzzy"
    currency: str = "PLN"
    list_price_grosze: Optional[int] = None  # cena przekreślona ze sklepu

    @property
    def total_grosze(self) -> int:
        return (self.price_grosze or 0) + (self.shipping_grosze or 0)


@dataclass(frozen=True)
class ScoringConfig:
    # Wagi składników (suma 100).
    w_market: int = 30
    w_history: int = 25
    w_merchant: int = 15
    w_delivery: int = 10
    w_availability: int = 10
    w_variant: int = 10
    max_fake_promo_penalty: int = 25
    # Rabat, przy którym składnik cenowy osiąga maksimum.
    full_discount: float = 0.25
    history_days: int = 90
    long_baseline_from_days: int = 31       # okno "przed promocją": 31–90 dni temu
    max_observation_age_h: int = 48
    max_market_age_h: int = 48
    price_error_ratio: float = 0.30         # cena < 30% odniesienia => podejrzany błąd
    # Poziomy (konfigurowalne).
    level_exceptional: int = 90
    level_very_good: int = 75
    level_worth_check: int = 60
    min_confidence_for_alert: float = 0.40


@dataclass
class ScoreResult:
    algorithm_version: str
    status: str                 # scored | needs_review | invalid
    score: int
    confidence: float
    level: str
    alert_eligible: bool
    components: dict = field(default_factory=dict)
    reference_prices: dict = field(default_factory=dict)
    flags: list = field(default_factory=list)
    explanation: list = field(default_factory=list)


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _pln(grosze: float) -> str:
    return f"{grosze / 100:,.2f} zł".replace(",", " ").replace(".", ",")


def _invalid(reason_flag: str, text: str) -> ScoreResult:
    return ScoreResult(ALGORITHM_VERSION, "invalid", 0, 0.0, "brak oceny", False,
                       flags=[reason_flag], explanation=[text])


def _level(score: int, cfg: ScoringConfig) -> str:
    if score >= cfg.level_exceptional:
        return "wyjątkowa okazja"
    if score >= cfg.level_very_good:
        return "bardzo dobra"
    if score >= cfg.level_worth_check:
        return "warta sprawdzenia"
    return "bez alertu"


def score_offer(
    offer: Offer,
    history: list[Observation],
    market_totals: list[int],
    now: datetime,
    cfg: ScoringConfig = ScoringConfig(),
) -> ScoreResult:
    """Ocenia ofertę.

    history       – wcześniejsze odczyty ceny łącznej tego wariantu (dowolny sklep),
    market_totals – aktualne (≤ max_market_age_h) ceny łączne tego wariantu w INNYCH sklepach.
    """
    # 1. Walidacja – błędne dane nie dostają oceny.
    if offer.price_grosze is None or offer.price_grosze <= 0:
        return _invalid("invalid_price", "Brak ceny lub cena niedodatnia – oferta pominięta.")
    if offer.shipping_grosze is not None and offer.shipping_grosze < 0:
        return _invalid("invalid_shipping", "Ujemny koszt dostawy – oferta pominięta.")
    if offer.currency != "PLN":
        return _invalid("unsupported_currency", f"Waluta {offer.currency} nie jest obsługiwana.")
    if offer.availability not in AVAILABILITY_VALUES or offer.match_method not in MATCH_VALUES:
        return _invalid("invalid_enum", "Nieznana dostępność lub metoda dopasowania.")
    if offer.merchant_trust is not None and not 0 <= offer.merchant_trust <= 1:
        return _invalid("invalid_trust", "Wiarygodność sklepu poza zakresem 0–1.")
    if offer.observed_at > now + timedelta(minutes=5):
        return _invalid("future_timestamp", "Czas odczytu jest w przyszłości.")
    if now - offer.observed_at > timedelta(hours=cfg.max_observation_age_h):
        return _invalid("stale_observation", "Odczyt ceny jest nieaktualny.")
    if offer.availability == "out_of_stock":
        return _invalid("out_of_stock", "Produkt niedostępny – brak alertu.")

    total = offer.total_grosze
    flags: list[str] = []
    why: list[str] = []
    comp: dict = {}
    refs: dict = {"total_grosze": total}

    # Odfiltruj śmieci z historii i rynku (niedodatnie, z przyszłości, spoza okna).
    window_start = now - timedelta(days=cfg.history_days)
    hist = sorted(
        (o for o in history if o.total_grosze > 0 and window_start <= o.observed_at < offer.observed_at),
        key=lambda o: o.observed_at,
    )
    market = [t for t in market_totals if t > 0]

    # 2. Rynek: porównanie z medianą innych sklepów.
    market_sub = 0.0
    if market:
        m_med = median(market)
        refs["market_median_grosze"] = round(m_med)
        refs["market_offers"] = len(market)
        d = (m_med - total) / m_med
        market_sub = _clamp(d / cfg.full_discount)
        why.append(f"Cena łączna {_pln(total)} vs mediana {len(market)} innych ofert {_pln(m_med)} "
                   f"({-d * 100:+.0f}%).")
    else:
        flags.append("no_market_data")
        why.append("Brak ofert z innych sklepów do porównania – 0 pkt za rynek.")
    comp["market"] = round(market_sub * cfg.w_market, 2)

    # 3. Historia własna: odniesienie odporne na podniesienie ceny tuż przed "promocją".
    hist_sub = 0.0
    fake_risk = 0.0
    baseline = None
    if hist:
        totals = [o.total_grosze for o in hist]
        med_all = median(totals)
        long_cut = now - timedelta(days=cfg.long_baseline_from_days)
        long_totals = [o.total_grosze for o in hist if o.observed_at < long_cut]
        recent_totals = [o.total_grosze for o in hist if o.observed_at >= long_cut]
        med_long = median(long_totals) if len(long_totals) >= 3 else None
        baseline = min(med_all, med_long) if med_long is not None else med_all
        low = min(totals)
        refs.update({"history_median_grosze": round(med_all), "history_min_grosze": low,
                     "history_points": len(hist), "baseline_grosze": round(baseline)})
        if med_long is not None:
            refs["long_baseline_grosze"] = round(med_long)
        d = (baseline - total) / baseline
        hist_sub = 0.7 * _clamp(d / cfg.full_discount) + 0.3 * (1.0 if total <= low else 0.0)
        why.append(f"Względem typowej własnej ceny {_pln(baseline)}: {-d * 100:+.0f}%"
                   + ("; najniższa cena w historii." if total <= low else "."))

        # Sygnał A: cena podniesiona w ostatnich ~30 dniach względem okresu wcześniejszego.
        if med_long is not None and recent_totals:
            inflation = median(recent_totals) / med_long - 1
            if inflation > 0.10:
                real_vs_long = (med_long - total) / med_long
                if real_vs_long < 0.05:
                    fake_risk = max(fake_risk, _clamp(inflation / 0.30))
                    flags.append("pre_promo_price_increase")
                    why.append(f"Uwaga: cena była podniesiona o {inflation * 100:.0f}% przed obniżką; "
                               f"wobec ceny sprzed {cfg.long_baseline_from_days} dni realny rabat "
                               f"to {real_vs_long * 100:.0f}%.")
        if len(hist) < 5:
            flags.append("short_history")
    else:
        flags.append("no_history")
        why.append("Brak historii cen – 0 pkt za historię, niższa pewność.")
    comp["history"] = round(hist_sub * cfg.w_history, 2)

    # Sygnał B: deklarowany rabat (cena przekreślona) dużo większy od realnego.
    if offer.list_price_grosze and offer.list_price_grosze > offer.price_grosze:
        claimed = 1 - offer.price_grosze / offer.list_price_grosze
        reference = baseline if baseline is not None else refs.get("market_median_grosze")
        if reference is not None:
            real = max(0.0, 1 - offer.price_grosze / reference)
            refs["claimed_discount_pct"] = round(claimed * 100, 1)
            refs["real_discount_pct"] = round(real * 100, 1)
            gap = claimed - real
            if claimed >= 0.15 and gap >= 0.10:
                fake_risk = max(fake_risk, _clamp(gap / 0.30))
                flags.append("inflated_list_price")
                why.append(f"Sklep deklaruje -{claimed * 100:.0f}%, realnie około -{real * 100:.0f}%.")
        else:
            flags.append("unverifiable_list_price")
            why.append("Cena przekreślona nie jest dowodem rabatu – brak danych do weryfikacji.")

    # 4. Pozostałe składniki.
    if offer.shipping_grosze is None:
        delivery_sub = 0.5
        flags.append("unknown_shipping")
        why.append("Koszt dostawy nieznany.")
    else:
        delivery_sub = 1 - _clamp((offer.shipping_grosze / total) / 0.10)
    comp["delivery"] = round(delivery_sub * cfg.w_delivery, 2)

    avail_sub = {"in_stock": 1.0, "limited": 0.8, "preorder": 0.4, "unknown": 0.5}[offer.availability]
    comp["availability"] = round(avail_sub * cfg.w_availability, 2)

    trust_sub = 0.5 if offer.merchant_trust is None else offer.merchant_trust
    if offer.merchant_trust is None:
        flags.append("unknown_merchant_trust")
    comp["merchant"] = round(trust_sub * cfg.w_merchant, 2)

    variant_sub = {"gtin": 1.0, "mpn": 0.9, "model": 0.6, "fuzzy": 0.3}[offer.match_method]
    comp["variant"] = round(variant_sub * cfg.w_variant, 2)

    penalty = round(fake_risk * cfg.max_fake_promo_penalty, 2)
    comp["fake_promo_penalty"] = -penalty

    raw = sum(v for v in comp.values())
    score = int(round(_clamp(raw, 0, 100)))

    # 5. Pewność (0..1): ile danych stoi za oceną.
    hist_conf = 0.0
    if hist:
        span_days = (offer.observed_at - hist[0].observed_at).days
        hist_conf = min(len(hist) / 10, 1.0) * min(span_days / 14, 1.0)
    market_conf = min(len(market) / 3, 1.0)
    confidence = round(
        0.35 * hist_conf + 0.30 * market_conf
        + 0.10 * (offer.shipping_grosze is not None)
        + 0.10 * (offer.merchant_trust is not None)
        + 0.15 * variant_sub,
        2,
    )

    # 6. Podejrzany błąd ceny (np. 1 zł za telewizor) – nie alertujemy automatycznie.
    status = "scored"
    reference = baseline or refs.get("market_median_grosze")
    if reference and total < cfg.price_error_ratio * reference:
        status = "needs_review"
        flags.append("suspected_price_error")
        why.append("Cena podejrzanie niska (możliwy błąd danych lub sklepu) – wymaga ręcznego sprawdzenia.")

    if confidence < cfg.min_confidence_for_alert:
        flags.append("low_confidence")
        why.append(f"Niska pewność oceny ({confidence:.0%}).")

    level = _level(score, cfg)
    alert_eligible = (status == "scored" and score >= cfg.level_worth_check
                      and confidence >= cfg.min_confidence_for_alert)

    return ScoreResult(ALGORITHM_VERSION, status, score, confidence, level, alert_eligible,
                       comp, refs, flags, why)
