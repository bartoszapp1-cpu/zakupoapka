"""Asystent okazji: sprawdza nowe promocje i wysyła alert na WhatsApp, gdy pasują do Twoich produktów.

Bez instalowania dodatków – wystarczy Python. Uruchamiaj przez START-Windows.bat / START-Mac.command.
Źródło: kanał RSS Pepper.pl (promocje zgłaszane przez społeczność, ze wszystkich sklepów).
WhatsApp: CallMeBot (darmowy, wiadomości tylko do siebie).
"""
from __future__ import annotations

import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

DIR = Path(__file__).resolve().parent
PRODUKTY = DIR / "produkty.txt"
KATEGORIE = DIR / "kategorie.txt"
USTAWIENIA = DIR / "ustawienia.txt"
WIDZIANE = DIR / "widziane.json"
LOG = DIR / "dziennik.txt"
FEEDS = ["https://www.pepper.pl/rss/wszystkie"]
UA = "Mozilla/5.0 (asystent-okazji; uzytek prywatny)"

# Ostrożne założenia przy odsprzedaży (patrz README).
NEGOCJACJE = 0.07          # kupujący zbijają cenę
UTRATA_NA_OLX = 0.15       # nowy produkt od osoby prywatnej sprzedaje się taniej niż w sklepie
KOSZT_SPRZEDAZY_ZL = 20.0  # wysyłka / pakowanie / dojazd
PODATEK = 0.12             # PIT, gdy sprzedasz w ciągu 6 mies.
MIN_ZYSK_ZL = 300.0        # można zmienić w ustawienia.txt (MIN_ZYSK)
MIN_ROI = 0.20


def log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c)).replace("ł", "l")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def parse_zl(s: str) -> float | None:
    s = (s or "").replace("\xa0", " ")
    m = re.search(r"(\d[\d ]*(?:[.,]\d{1,2})?)\s*(?:zł|zl|pln)", s, re.I)
    if not m:
        return None
    v = m.group(1).replace(" ", "").replace(",", ".")
    try:
        return float(v)
    except ValueError:
        return None


def wszystkie_zl(s: str) -> list[float]:
    s = (s or "").replace("\xa0", " ")
    out = []
    for m in re.finditer(r"(\d[\d ]*(?:[.,]\d{1,2})?)\s*(?:zł|zl|pln)", s, re.I):
        try:
            out.append(float(m.group(1).replace(" ", "").replace(",", ".")))
        except ValueError:
            pass
    return out


def cena_odniesienia(tekst: str, cena: float) -> float | None:
    """Cena regularna wyczytana z promocji: '(-40%)' albo wyższa kwota ('zamiast 3 999 zł')."""
    m = re.search(r"-\s?(\d{1,2})\s?%", tekst)
    if m and 5 <= int(m.group(1)) <= 80:
        return cena / (1 - int(m.group(1)) / 100)
    wyzsze = [v for v in wszystkie_zl(tekst) if cena < v <= cena * 3]
    return max(wyzsze) if wyzsze else None


@dataclass
class Produkt:
    nazwa: str
    cena_maks: float | None = None
    cena_odsprzedazy: float | None = None
    pomin: list[str] = field(default_factory=list)

    def pasuje(self, tytul: str) -> bool:
        t = f" {norm(tytul)} "
        if any(f" {w} " in t or w in t.split() for w in self.pomin):
            return False
        return all(f" {w} " in t for w in norm(self.nazwa).split())


def wczytaj_produkty(path: Path = PRODUKTY) -> list[Produkt]:
    out = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        p = [x.strip() for x in line.split("|")]
        num = lambda i: parse_zl(p[i] + " zł") if len(p) > i and p[i] else None  # noqa: E731
        out.append(Produkt(p[0], num(1), num(2),
                           [norm(w) for w in (p[3].split(",") if len(p) > 3 else []) if norm(w)]))
    return out


def wczytaj_ustawienia(path: Path = USTAWIENIA) -> dict:
    cfg = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            cfg[k.strip().upper()] = v.strip()
    return cfg


@dataclass
class Oferta:
    tytul: str
    link: str
    cena: float | None
    sklep: str = ""
    opis: str = ""


def pobierz_oferty(xml_text: str) -> list[Oferta]:
    root = ET.fromstring(xml_text)
    out = []
    for item in root.iter("item"):
        tytul = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        cena, sklep = None, ""
        for el in item:  # np. <pepper:merchant name="Lidl" price="99,99zł"/>
            if el.tag.endswith("merchant"):
                sklep = el.get("name", "")
                cena = parse_zl(el.get("price", ""))
        if cena is None:
            cena = parse_zl(tytul) or parse_zl(item.findtext("description") or "")
        if tytul and link:
            opis = re.sub(r"<[^>]+>", " ", item.findtext("description") or "")
            out.append(Oferta(tytul, link, cena, sklep, opis[:2000]))
    return out


def zysk(cena_odsprzedazy: float, cena: float) -> tuple[float, float]:
    z = cena_odsprzedazy * (1 - NEGOCJACJE) - KOSZT_SPRZEDAZY_ZL - cena
    if z > 0:
        z *= 1 - PODATEK
    return z, (z / cena if cena else 0.0)


def ocen(p: Produkt, o: Oferta, min_zysk: float = MIN_ZYSK_ZL) -> tuple[bool, str]:
    """Krytyczna ocena produktu z Twojej listy. Zwraca (czy_alert, opis)."""
    if o.cena is None:
        return False, "brak ceny w ogłoszeniu"
    if p.cena_maks is not None and o.cena > p.cena_maks:
        return False, f"{o.cena:.2f} zł > Twój limit {p.cena_maks:.0f} zł"
    if p.cena_odsprzedazy is None:
        return True, f"cena {o.cena:.2f} zł mieści się w limicie"
    z, roi = zysk(p.cena_odsprzedazy, o.cena)
    opis = f"szacowany zysk po kosztach i podatku: {z:.0f} zł ({roi * 100:.0f}%)"
    if z < min_zysk or roi < MIN_ROI:
        return False, "za mały zysk – " + opis
    return True, opis


def wczytaj_kategorie(path: Path = KATEGORIE) -> tuple[list[str], list[str]]:
    """Zwraca (słowa szukane, słowa wykluczające)."""
    szukaj, pomin = [], []
    if not path.exists():
        return szukaj, pomin
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        k, v = line.split(":", 1)
        slowa = [norm(w) for w in v.split(",") if norm(w)]
        (pomin if norm(k).startswith("pomin") else szukaj).extend(slowa)
    return szukaj, pomin


def ocen_samodzielnie(o: Oferta, szukaj: list[str], pomin: list[str],
                      min_zysk: float = MIN_ZYSK_ZL) -> tuple[bool, str] | None:
    """Tryb automatyczny: telefony, laptopy, akcesoria. None = nie ta kategoria."""
    t = f" {norm(o.tytul)} "
    if not any(f" {w} " in t for w in szukaj) or any(f" {w} " in t for w in pomin):
        return None
    if o.cena is None:
        return False, "brak ceny"
    ref = cena_odniesienia(f"{o.tytul} {o.opis}", o.cena)
    if ref is None:
        return False, f"{o.cena:.0f} zł, brak ceny regularnej do porównania – nie da się ocenić zysku"
    odsprz = ref * (1 - UTRATA_NA_OLX)
    z, roi = zysk(odsprz, o.cena)
    opis = (f"cena regularna ok. {ref:.0f} zł, realnie sprzedasz za ok. {odsprz:.0f} zł; "
            f"szacowany zysk po kosztach i podatku: {z:.0f} zł ({roi * 100:.0f}%)")
    if z < min_zysk or roi < MIN_ROI:
        return False, "za mały zysk – " + opis
    return True, opis


def wyslij_whatsapp(cfg: dict, tekst: str) -> bool:
    numer, klucz = cfg.get("WHATSAPP_NUMER", ""), cfg.get("WHATSAPP_KLUCZ", "")
    if not numer or not klucz:
        log("WhatsApp nieustawiony – alert tylko w dzienniku.")
        return False
    q = urllib.parse.urlencode({"phone": numer.replace(" ", ""), "text": tekst[:1500], "apikey": klucz})
    with urllib.request.urlopen(f"https://api.callmebot.com/whatsapp.php?{q}", timeout=30) as r:
        body = r.read().decode("utf-8", "replace")
    if "ERROR" in body.upper():
        raise RuntimeError(body[:200])
    return True


def pobierz(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def jeden_przebieg(cfg: dict, produkty: list[Produkt], widziane: set[str], fetch=pobierz, send=wyslij_whatsapp,
                   kategorie: tuple[list[str], list[str]] = ([], [])) -> int:
    alerty = 0
    try:
        min_zysk = float(cfg.get("MIN_ZYSK", MIN_ZYSK_ZL) or MIN_ZYSK_ZL)
    except ValueError:
        min_zysk = MIN_ZYSK_ZL
    for url in FEEDS:
        try:
            oferty = pobierz_oferty(fetch(url))
        except Exception as e:
            log(f"Nie udało się pobrać promocji ({e}). Spróbuję przy następnym sprawdzeniu.")
            continue
        for o in oferty:
            if o.link in widziane:
                continue
            widziane.add(o.link)
            wynik, nazwa = None, ""
            for p in produkty:
                if p.pasuje(o.tytul):
                    wynik, nazwa = ocen(p, o, min_zysk), p.nazwa
                    break
            if wynik is None:
                wynik, nazwa = ocen_samodzielnie(o, *kategorie, min_zysk=min_zysk), "do odsprzedaży"
            if wynik is None:
                continue
            ok, opis = wynik
            log(f"{'ALERT' if ok else 'pominięto'}: {o.tytul} – {opis}")
            if ok:
                tekst = (f"🔥 Okazja ({nazwa})\n{o.tytul}\n"
                         + (f"Cena: {o.cena:.2f} zł" + (f" ({o.sklep})" if o.sklep else "") + "\n")
                         + f"{opis}\n{o.link}\n"
                         + "Zanim kupisz: sprawdź na OLX, za ile naprawdę sprzedają się takie same sztuki.")
                try:
                    send(cfg, tekst)
                    alerty += 1
                except Exception as e:
                    log(f"Błąd wysyłki WhatsApp: {e}")
    return alerty


def main() -> None:
    cfg = wczytaj_ustawienia()
    if "--test" in sys.argv:
        try:
            if wyslij_whatsapp(cfg, "Asystent okazji: wiadomość testowa. Jeśli to widzisz, alerty działają ✅"):
                log("Wysłano wiadomość testową – sprawdź WhatsApp.")
        except Exception as e:
            log(f"Nie udało się wysłać na WhatsApp ({e}). Sprawdź numer i klucz w ustawienia.txt.")
        return
    widziane = set(json.loads(WIDZIANE.read_text())) if WIDZIANE.exists() else set()
    pierwszy = not WIDZIANE.exists()
    co_ile = max(10, int(cfg.get("CO_ILE_MINUT", "30") or 30))
    log(f"Asystent działa. Sprawdzam co {co_ile} min. Nie zamykaj tego okna (możesz je zminimalizować).")
    while True:
        cfg = wczytaj_ustawienia()
        produkty = wczytaj_produkty() if PRODUKTY.exists() else []  # zmiany w plikach działają bez restartu
        if pierwszy:  # przy pierwszym uruchomieniu nie zasypujemy starymi promocjami
            for url in FEEDS:
                try:
                    widziane.update(o.link for o in pobierz_oferty(pobierz(url)))
                except Exception as e:
                    log(f"Nie udało się pobrać promocji ({e}).")
            pierwszy = False
            log(f"Obserwuję {len(produkty)} produktów. Alerty przyjdą przy NOWYCH promocjach.")
        else:
            n = jeden_przebieg(cfg, produkty, widziane, kategorie=wczytaj_kategorie())
            log(f"Sprawdzono. Nowe alerty: {n}.")
        WIDZIANE.write_text(json.dumps(sorted(widziane)[-5000:]))
        time.sleep(co_ile * 60)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("Zatrzymano.")
