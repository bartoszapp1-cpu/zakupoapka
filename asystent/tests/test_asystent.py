import sys; from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import asystent as a

RSS = """<?xml version="1.0"?><rss xmlns:pepper="http://www.pepper.com/rss"><channel>
<item><title>iPhone 13 128GB Midnight – 1 199 zł</title><link>https://x/1</link></item>
<item><title>Etui iPhone 13 128GB</title><link>https://x/2</link><pepper:merchant name="Allegro" price="19,99zł"/></item>
<item><title>Dyson V15 Detect</title><link>https://x/4</link><pepper:merchant name="Lidl" price="1699zł"/></item>
<item><title>Laptop Lenovo Legion 5 RTX 4070 (-45%)</title><link>https://x/6</link><pepper:merchant name="x-kom" price="3 299zł"/></item>
<item><title>Samsung Galaxy S24 256GB</title><link>https://x/7</link><pepper:merchant name="RTV" price="2 999zł"/><description>&lt;p&gt;Cena regularna 3 399 zł&lt;/p&gt;</description></item>
<item><title>Słuchawki AirPods Pro 2</title><link>https://x/8</link><pepper:merchant name="Amazon" price="799zł"/></item>
</channel></rss>"""

KAT = Path(__file__).with_name("kategorie_test.txt")

def run(tmp_path, prods_txt):
    (tmp_path / "p.txt").write_text(prods_txt, encoding="utf-8")
    a.LOG = tmp_path / "log.txt"
    sent = []
    n = a.jeden_przebieg({"MIN_ZYSK": "300"}, a.wczytaj_produkty(tmp_path / "p.txt"), set(),
                         fetch=lambda u: RSS, send=lambda c, t: sent.append(t),
                         kategorie=a.wczytaj_kategorie(KAT))
    assert n == len(sent)
    return sent, (tmp_path / "log.txt").read_text()

def test_auto_mode(tmp_path):
    sent, log = run(tmp_path, "")
    assert any("x/6" in t for t in sent)              # laptop -45% -> duży zysk
    assert not any("x/7" in t for t in sent)          # S24: 13% taniej -> za mały zysk
    assert "x/7" not in log and "Galaxy S24" in log and "za mały zysk" in log
    assert not any("x/8" in t for t in sent)          # brak ceny regularnej -> nie oceniamy
    assert "brak ceny regularnej" in log
    assert not any("x/2" in t or "x/4" in t for t in sent)  # etui pominięte, Dyson poza kategoriami

def test_user_product_with_resale(tmp_path):
    sent, _ = run(tmp_path, "iPhone 13 128GB | 1500 | 1900 | etui\n")
    assert any("x/1" in t for t in sent)  # (1900*0.93-20-1199)*0.88 ≈ 394 zł

def test_reference_price():
    assert round(a.cena_odniesienia("Laptop (-40%)", 600)) == 1000
    assert a.cena_odniesienia("tylko 999 zł zamiast 1 499 zł", 999) == 1499
    assert a.cena_odniesienia("bez porównania", 999) is None

def test_parse_zl():
    assert a.parse_zl("tylko 2 999,50 zł!") == 2999.5 and a.parse_zl("1699zł") == 1699

def test_real_categories_file():
    szukaj, pomin = a.wczytaj_kategorie()
    assert "iphone 16 pro" in szukaj and "hulajnoga elektryczna" in szukaj and "galaxy s25" in szukaj
    assert "icloud" in pomin and "xiaomi" not in szukaj
