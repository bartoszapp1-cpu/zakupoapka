from app.modules.deal_engine.resale import ResaleInput, evaluate


def zl(x):
    return int(x * 100)


COMPS = [zl(x) for x in (1500, 1550, 1600, 1650, 1700, 1800)]


def test_good_deal_is_buy():
    r = evaluate(ResaleInput(zl(900), COMPS))
    assert r.werdykt == "KUPUJ" and r.zysk_grosze > zl(200) and r.zysk_pesymistyczny_grosze >= 0


def test_small_margin_means_negotiate_with_max_price():
    r = evaluate(ResaleInput(zl(1250), COMPS))
    assert r.werdykt == "NEGOCJUJ" and 0 < r.maks_cena_zakupu_grosze < zl(1250)
    # zakup po maksymalnej cenie spełnia progi
    r2 = evaluate(ResaleInput(r.maks_cena_zakupu_grosze, COMPS))
    assert r2.zysk_grosze >= zl(50) and r2.roi_proc >= 20


def test_bad_deal_and_red_flags():
    assert evaluate(ResaleInput(zl(1600), COMPS)).werdykt == "NIE KUPUJ"
    r = evaluate(ResaleInput(zl(500), COMPS, ryzyka=["blokada_konta"]))
    assert r.werdykt == "NIE KUPUJ" and r.czerwone_flagi


def test_needs_enough_comparables():
    assert evaluate(ResaleInput(zl(100), [zl(500), zl(600)])).werdykt == "ZA MAŁO DANYCH"
    assert evaluate(ResaleInput(zl(100), [])).werdykt == "ZA MAŁO DANYCH"


def test_fees_and_tax_reduce_profit():
    olx = evaluate(ResaleInput(zl(900), COMPS, platforma="olx"))
    alg = evaluate(ResaleInput(zl(900), COMPS, platforma="allegro"))
    notax = evaluate(ResaleInput(zl(900), COMPS, sprzedaz_przed_6_mies=False))
    assert alg.zysk_grosze < olx.zysk_grosze < notax.zysk_grosze


def test_parse_prices_and_endpoint():
    from fastapi.testclient import TestClient
    from app.api import parse_prices
    from app.main import app
    assert parse_prices("1 500 zł, 1550,50; 1600\n1.650,00") == [150000, 155050, 160000, 165000]
    r = TestClient(app).post("/resale/evaluate", json={
        "cena_zakupu_zl": 900, "ceny_porownawcze": "1500, 1550, 1600, 1650, 1700, 1800"}).json()
    assert r["werdykt"] == "KUPUJ" and r["zysk_zl"] > 200 and r["uzasadnienie"]
