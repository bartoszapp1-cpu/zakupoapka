"""Krytyczna ocena zakupu pod odsprzedaż (kup taniej – sprzedaj drożej).

Zasady ostrożności:
- ceny ogłoszeń to ceny WYWOŁAWCZE, nie sprzedaży: bierzemy dolny kwartyl i odejmujemy rabat na negocjacje,
- każde ryzyko obniża spodziewaną cenę; poważne ryzyko daje czerwoną flagę,
- liczymy wszystkie koszty: prowizję, wysyłkę, pakowanie, dojazd, podatek, zamrożenie pieniędzy,
- „KUPUJ” tylko przy wyraźnym zysku i wystarczającej liczbie porównań.
Kwoty w groszach (int).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from statistics import quantiles

# Domyślne koszty platform – SZACUNKI do sprawdzenia w cenniku (stawki zależą od kategorii i zmieniają się).
PLATFORMS = {
    "olx": {"nazwa": "OLX", "prowizja_proc": 0.0, "oplata_stala_grosze": 0},
    "allegro_lokalnie": {"nazwa": "Allegro Lokalnie", "prowizja_proc": 8.0, "oplata_stala_grosze": 100},
    "allegro": {"nazwa": "Allegro", "prowizja_proc": 11.0, "oplata_stala_grosze": 100},
    "vinted": {"nazwa": "Vinted", "prowizja_proc": 0.0, "oplata_stala_grosze": 0},
}
CONDITION_HAIRCUT = {"nowy": 0.0, "uzywany_sprawny": 0.05, "nieznany": 0.15, "uszkodzony": 0.30}
SPEED = {  # (obniżka ceny, żeby sprzedać w tym czasie; opis)
    "szybko": (0.0, "sprzedaje się w tydzień"),
    "srednio": (0.03, "sprzedaż 1–4 tygodnie"),
    "wolno": (0.08, "sprzedaż ponad miesiąc"),
}
RISKS = {  # klucz: (obniżka ceny, czerwona flaga?, opis)
    "brak_paragonu": (0.05, False, "brak paragonu / gwarancji"),
    "mozliwa_podrobka": (0.0, True, "ryzyko podróbki"),
    "bez_sprawdzenia": (0.05, False, "kupujesz bez obejrzenia i sprawdzenia działania"),
    "blokada_konta": (0.0, True, "możliwa blokada konta (iCloud, Google, Samsung)"),
    "podejrzanie_tanio": (0.0, True, "cena podejrzanie niska – możliwe oszustwo lub kradziony towar"),
}
NEGOTIATION_HAIRCUT = 0.07     # kupujący zbijają cenę
PACKAGING_GROSZE = 500         # karton, folia, taśma
TAX_RATE = 0.12                # PIT przy sprzedaży przed upływem 6 mies. (skala, pierwszy próg)
MIN_PROFIT_GROSZE = 5000       # minimalny zysk na czysto, żeby w ogóle się opłacało (50 zł)
MIN_ROI = 0.20                 # minimalny zwrot 20% od wydanych pieniędzy
MIN_COMPARABLES = 3


@dataclass
class ResaleInput:
    cena_zakupu_grosze: int
    ceny_porownawcze_grosze: list[int]
    platforma: str = "olx"
    koszt_dojazdu_grosze: int = 0          # dojazd po odbiór lub wysyłka przy zakupie
    koszt_wysylki_sprzedazy_grosze: int = 0  # jeśli wysyłkę płacisz Ty
    stan: str = "uzywany_sprawny"
    tempo_sprzedazy: str = "srednio"
    ryzyka: list[str] = field(default_factory=list)
    sprzedaz_przed_6_mies: bool = True
    prowizja_proc: float | None = None     # nadpisanie stawki platformy


@dataclass
class ResaleResult:
    werdykt: str                    # KUPUJ | NEGOCJUJ | NIE KUPUJ | ZA MAŁO DANYCH
    zysk_grosze: int
    roi_proc: float
    zysk_pesymistyczny_grosze: int
    maks_cena_zakupu_grosze: int    # cena, przy której spełnione są progi zysku
    spodziewana_cena_sprzedazy_grosze: int
    koszty: dict
    czerwone_flagi: list[str]
    uzasadnienie: list[str]


def _pln(g: float) -> str:
    return f"{g / 100:,.2f} zł".replace(",", " ").replace(".", ",")


def _net_sale(price: float, inp: ResaleInput, fee_pct: float, fixed: int) -> tuple[float, dict]:
    fee = price * fee_pct / 100 + fixed
    costs = {"prowizja": round(fee), "wysylka_sprzedazy": inp.koszt_wysylki_sprzedazy_grosze,
             "pakowanie": PACKAGING_GROSZE, "dojazd_zakup": inp.koszt_dojazdu_grosze}
    return price - sum(costs.values()), costs


def _after_tax(profit: float, inp: ResaleInput) -> float:
    return profit - (profit * TAX_RATE if inp.sprzedaz_przed_6_mies and profit > 0 else 0)


def evaluate(inp: ResaleInput) -> ResaleResult:
    why: list[str] = []
    flags = [RISKS[r][2] for r in inp.ryzyka if r in RISKS and RISKS[r][1]]
    plat = PLATFORMS.get(inp.platforma, PLATFORMS["olx"])
    fee_pct = plat["prowizja_proc"] if inp.prowizja_proc is None else inp.prowizja_proc
    comps = sorted(p for p in inp.ceny_porownawcze_grosze if p > 0)

    if not comps:
        return ResaleResult("ZA MAŁO DANYCH", 0, 0.0, 0, 0, 0, {}, flags,
                            ["Podaj ceny co najmniej 3 podobnych ofert (ten sam model i stan)."])

    # 1. Ostrożna cena sprzedaży: dolny kwartyl ogłoszeń minus negocjacje, stan, tempo i ryzyka.
    base = quantiles(comps, n=4)[0] if len(comps) >= 4 else min(comps)
    haircut = NEGOTIATION_HAIRCUT + CONDITION_HAIRCUT.get(inp.stan, 0.15)
    haircut += SPEED.get(inp.tempo_sprzedazy, SPEED["srednio"])[0]
    haircut += sum(RISKS[r][0] for r in inp.ryzyka if r in RISKS)
    haircut = min(haircut, 0.6)
    sale = base * (1 - haircut)
    why.append(f"Ogłoszenia porównawcze: {len(comps)}, od {_pln(comps[0])} do {_pln(comps[-1])}. "
               f"Liczę od {'dolnego kwartyla' if len(comps) >= 4 else 'najniższej ceny'} {_pln(base)}.")
    why.append(f"Obniżam o {haircut * 100:.0f}% (negocjacje, stan, czas sprzedaży, ryzyka) → "
               f"realna cena sprzedaży ok. {_pln(sale)}.")

    net, costs = _net_sale(sale, inp, fee_pct, plat["oplata_stala_grosze"])
    profit_pre = net - inp.cena_zakupu_grosze
    profit = _after_tax(profit_pre, inp)
    costs["podatek"] = round(profit_pre - profit)
    spent = inp.cena_zakupu_grosze + inp.koszt_dojazdu_grosze
    roi = profit / spent if spent else 0.0
    why.append(f"Koszty: prowizja {plat['nazwa']} {_pln(costs['prowizja'])}, wysyłka {_pln(costs['wysylka_sprzedazy'])}, "
               f"pakowanie {_pln(PACKAGING_GROSZE)}, dojazd {_pln(costs['dojazd_zakup'])}"
               + (f", podatek {_pln(costs['podatek'])}" if costs["podatek"] else "") + ".")

    # 2. Scenariusz pesymistyczny: sprzedaż po najniższej cenie z dodatkową obniżką.
    worst_net, _ = _net_sale(comps[0] * (1 - haircut - 0.05), inp, fee_pct, plat["oplata_stala_grosze"])
    worst = _after_tax(worst_net - inp.cena_zakupu_grosze, inp)

    # 3. Maksymalna cena zakupu spełniająca oba progi (zysk ≥ 50 zł i ROI ≥ 20%).
    keep = 1 - (TAX_RATE if inp.sprzedaz_przed_6_mies else 0)
    max_a = net - MIN_PROFIT_GROSZE / keep
    max_b = (net * keep - MIN_ROI * inp.koszt_dojazdu_grosze) / (keep + MIN_ROI)
    max_buy = max(0, int(min(max_a, max_b)) // 100 * 100)

    # 4. Werdykt – krytycznie.
    if len(comps) < MIN_COMPARABLES:
        verdict = "ZA MAŁO DANYCH"
        why.append(f"Tylko {len(comps)} ogłoszenia do porównania – to za mało, by ufać wycenie. Znajdź więcej.")
    elif flags:
        verdict = "NIE KUPUJ"
        why.append("Czerwona flaga: " + "; ".join(flags) + ". Takiego ryzyka nie opłaca się brać.")
    elif profit >= MIN_PROFIT_GROSZE and roi >= MIN_ROI and worst >= 0:
        verdict = "KUPUJ"
        why.append("Zysk wyraźny nawet przy ostrożnych założeniach, a w złym scenariuszu nie tracisz.")
    elif max_buy > 0 and max_buy >= inp.cena_zakupu_grosze * 0.7:
        verdict = "NEGOCJUJ"
        why.append(f"Przy tej cenie zysk jest za mały. Kupuj tylko za maks. {_pln(max_buy)}.")
    else:
        verdict = "NIE KUPUJ"
        why.append("Po wszystkich kosztach zysk jest za mały albo ujemny.")
    if verdict != "ZA MAŁO DANYCH" and worst < 0:
        why.append(f"Uwaga: w złym scenariuszu tracisz {_pln(-worst)}.")
    return ResaleResult(verdict, round(profit), round(roi * 100, 1), round(worst), max_buy, round(sale),
                        costs, flags, why)
