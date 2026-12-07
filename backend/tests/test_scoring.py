from datetime import datetime, timedelta, timezone

import pytest

from app.modules.deal_engine.scoring import ALGORITHM_VERSION, Observation, Offer, score_offer

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


def zl(x: float) -> int:
    return int(round(x * 100))


def flat_history(price_zl: float, days: int = 90, step: int = 3, start_offset: int = 1):
    """Stabilna cena przez `days` dni, odczyt co `step` dni."""
    return [Observation(NOW - timedelta(days=d), zl(price_zl)) for d in range(start_offset, days, step)]


def good_offer(price_zl: float, **kw) -> Offer:
    base = dict(price_grosze=zl(price_zl), shipping_grosze=0, observed_at=NOW - timedelta(hours=1),
                availability="in_stock", merchant_trust=0.9, match_method="gtin")
    base.update(kw)
    return Offer(**base)


MARKET_2000 = [zl(1990), zl(2000), zl(2010), zl(2049)]


# --- Prawdziwa promocja -------------------------------------------------------

def test_real_promotion_scores_high_with_high_confidence():
    r = score_offer(good_offer(1500), flat_history(2000), MARKET_2000, NOW)
    assert r.status == "scored"
    assert r.score >= 90
    assert r.level == "wyjątkowa okazja"
    assert r.confidence >= 0.9
    assert r.alert_eligible
    assert "pre_promo_price_increase" not in r.flags
    assert "inflated_list_price" not in r.flags


def test_honest_list_price_is_not_penalised():
    # Przekreślona 2000 zł zgadza się z historią – brak kary.
    r = score_offer(good_offer(1500, list_price_grosze=zl(2000)), flat_history(2000), MARKET_2000, NOW)
    assert r.components["fake_promo_penalty"] == 0
    assert r.score >= 90


def test_moderate_real_discount_is_worth_checking_not_exceptional():
    r = score_offer(good_offer(1850), flat_history(2000), MARKET_2000, NOW)
    assert 60 <= r.score < 90
    assert r.alert_eligible


# --- Pozorna promocja ---------------------------------------------------------

def test_inflated_list_price_is_not_a_discount():
    # Sklep: "było 3000, jest 1990 (-34%)", a realnie wszędzie i zawsze ~2000 zł.
    offer = good_offer(1990, list_price_grosze=zl(3000))
    r = score_offer(offer, flat_history(2000), MARKET_2000, NOW)
    assert "inflated_list_price" in r.flags
    assert r.components["fake_promo_penalty"] < 0
    assert r.score < 60
    assert not r.alert_eligible


def test_price_raised_before_promotion_is_detected():
    # 31–90 dni temu: 2000 zł; ostatnie 30 dni: 2600 zł; teraz "promocja" 2000 zł.
    history = [Observation(NOW - timedelta(days=d), zl(2000)) for d in range(31, 90, 3)]
    history += [Observation(NOW - timedelta(days=d), zl(2600)) for d in range(2, 30, 3)]
    r = score_offer(good_offer(2000, list_price_grosze=zl(2600)), history, MARKET_2000, NOW)
    assert "pre_promo_price_increase" in r.flags
    assert r.reference_prices["baseline_grosze"] == zl(2000)
    assert r.score < 60
    assert not r.alert_eligible


def test_strikethrough_price_alone_never_raises_score():
    without = score_offer(good_offer(1990), flat_history(2000), MARKET_2000, NOW)
    with_list = score_offer(good_offer(1990, list_price_grosze=zl(5000)), flat_history(2000), MARKET_2000, NOW)
    assert with_list.score <= without.score


# --- Błędne dane --------------------------------------------------------------

@pytest.mark.parametrize("kw, flag", [
    (dict(price_grosze=None), "invalid_price"),
    (dict(price_grosze=0), "invalid_price"),
    (dict(price_grosze=-100), "invalid_price"),
    (dict(shipping_grosze=-1), "invalid_shipping"),
    (dict(currency="EUR"), "unsupported_currency"),
    (dict(availability="maybe"), "invalid_enum"),
    (dict(merchant_trust=1.7), "invalid_trust"),
    (dict(observed_at=NOW + timedelta(days=1)), "future_timestamp"),
    (dict(observed_at=NOW - timedelta(days=5)), "stale_observation"),
    (dict(availability="out_of_stock"), "out_of_stock"),
])
def test_invalid_data_gets_no_score_and_no_alert(kw, flag):
    r = score_offer(good_offer(1500, **kw), flat_history(2000), MARKET_2000, NOW)
    assert r.status == "invalid"
    assert r.score == 0
    assert not r.alert_eligible
    assert flag in r.flags


def test_absurdly_low_price_needs_review_instead_of_alert():
    # Telewizor za 19 zł przy typowej cenie 2000 zł – raczej błąd niż okazja.
    r = score_offer(good_offer(19), flat_history(2000), MARKET_2000, NOW)
    assert r.status == "needs_review"
    assert "suspected_price_error" in r.flags
    assert not r.alert_eligible


def test_garbage_history_and_market_points_are_ignored():
    history = flat_history(2000) + [Observation(NOW - timedelta(days=2), 0),
                                    Observation(NOW + timedelta(days=3), zl(1))]
    clean = score_offer(good_offer(1500), flat_history(2000), MARKET_2000, NOW)
    dirty = score_offer(good_offer(1500), history, MARKET_2000 + [0, -500], NOW)
    assert dirty.score == clean.score


# --- Brak historii ------------------------------------------------------------

def test_no_history_lowers_confidence_and_says_so():
    with_hist = score_offer(good_offer(1500), flat_history(2000), MARKET_2000, NOW)
    r = score_offer(good_offer(1500), [], MARKET_2000, NOW)
    assert "no_history" in r.flags
    assert r.components["history"] == 0
    assert r.confidence < with_hist.confidence
    assert r.score < with_hist.score
    assert any("Brak historii" in line for line in r.explanation)


def test_no_history_and_no_market_never_alerts():
    r = score_offer(good_offer(1500, list_price_grosze=zl(3000)), [], [], NOW)
    assert {"no_history", "no_market_data", "unverifiable_list_price", "low_confidence"} <= set(r.flags)
    assert r.score < 60
    assert not r.alert_eligible


def test_short_history_is_flagged():
    history = [Observation(NOW - timedelta(days=2), zl(2000))]
    r = score_offer(good_offer(1500), history, MARKET_2000, NOW)
    assert "short_history" in r.flags


# --- Deterministyczność i odtwarzalność ---------------------------------------

def test_scoring_is_deterministic_and_versioned():
    args = (good_offer(1700, shipping_grosze=zl(15)), flat_history(2000), MARKET_2000, NOW)
    a, b = score_offer(*args), score_offer(*args)
    assert a == b
    assert a.algorithm_version == ALGORITHM_VERSION
    assert set(a.components) == {"market", "history", "delivery", "availability",
                                 "merchant", "variant", "fake_promo_penalty"}
    assert a.score == round(sum(a.components.values()))


def test_unknown_shipping_and_merchant_lower_confidence():
    known = score_offer(good_offer(1500), flat_history(2000), MARKET_2000, NOW)
    unknown = score_offer(good_offer(1500, shipping_grosze=None, merchant_trust=None),
                          flat_history(2000), MARKET_2000, NOW)
    assert unknown.confidence < known.confidence
    assert {"unknown_shipping", "unknown_merchant_trust"} <= set(unknown.flags)
