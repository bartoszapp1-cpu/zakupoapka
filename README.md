# AI Deal Hunter

> **Najprostsza wersja: [Asystent okazji](asystent/CZYTAJ-MNIE.txt) w folderze `asystent/`** – jeden plik do kliknięcia, alerty na WhatsApp.
> Reszta repozytorium (panel, baza, Docker) to wersja rozbudowana, nie jest potrzebna do startu.

Osobisty asystent zakupowy na polski rynek. Monitoruje oferty, zapisuje historię cen,
ocenia okazje w skali 0–100 i wysyła alerty (Telegram / e-mail) tylko wtedy, gdy oferta
przekracza ustawiony próg.

> System tylko informuje i kieruje do sprzedawcy. Nie dokonuje zakupów, nie podaje danych
> płatniczych i nie gwarantuje najniższej ceny. Każdy wynik pokazuje źródło, czas
> sprawdzenia i poziom pewności.

**Stan projektu:** etap 1 – fundament (szkielet, API z health checkiem, baza PostgreSQL).

## Stos technologiczny

| Element | Wybór | Dlaczego |
|---|---|---|
| Backend / API | Python 3.13 + FastAPI | prosty, szybki, automatyczna dokumentacja API |
| Baza danych | PostgreSQL 17 | niezawodna, darmowa, dobra do historii cen |
| Uruchamianie | Docker Compose | ten sam sposób lokalnie i na serwerze VPS |
| Konfiguracja | plik `.env` | sekrety poza kodem |

## Struktura katalogów

```
deal-hunter/
├── backend/                  # API i logika (Python)
│   ├── app/
│   │   ├── main.py           # punkt wejścia API, /health
│   │   ├── config.py         # ustawienia z .env
│   │   ├── db.py             # połączenie z PostgreSQL
│   │   └── modules/
│   │       ├── source_connectors/     # źródła danych (każde osobno)
│   │       ├── product_catalog/       # łączenie produktów i wariantów
│   │       ├── price_history/         # historia cen i dostawy
│   │       ├── deal_engine/           # scoring 0–100 i reguły alertów
│   │       ├── scheduler_worker/      # harmonogram i kolejka zadań
│   │       ├── notification_service/  # Telegram, e-mail, raport dzienny
│   │       └── admin/                 # stan źródeł i diagnostyka
│   ├── tests/
│   ├── Dockerfile
│   └── requirements.txt
├── web_app/                  # opis panelu (plik: backend/app/static/panel.html)
├── docs/
│   └── zrodla.md             # kandydaci na źródła danych i ich status
├── docker-compose.yml
├── .env.example              # wzór konfiguracji
└── README.md
```

## Uruchomienie lokalne (krok po kroku)

### 1. Zainstaluj Docker Desktop

Pobierz ze strony https://www.docker.com/products/docker-desktop/ i uruchom.
Sprawdź w terminalu (Windows: PowerShell, macOS: Terminal):

```
docker --version
```

Powinieneś zobaczyć coś w stylu `Docker version 2x.x.x`.

### 2. Przygotuj plik konfiguracji

W terminalu, w katalogu projektu:

```
cp .env.example .env
```

(Windows PowerShell: `Copy-Item .env.example .env`)

Otwórz plik `.env` w edytorze i zmień `POSTGRES_PASSWORD` na własne hasło.

### 3. Uruchom

```
docker compose up -d --build
```

Pierwsze uruchomienie trwa kilka minut (pobieranie obrazów).

### 4. Sprawdź, czy działa

Otwórz w przeglądarce:

- http://localhost:8000/health – powinno pokazać `{"status":"ok","baza_danych":"ok"}`
- http://localhost:8000/docs – dokumentacja API

Albo w terminalu: `docker compose ps` – oba kontenery (`db`, `api`) mają status `healthy`.

### 5. Wypróbuj tryb demo w panelu

Otwórz **http://localhost:8000/panel**. Panel jest dopasowany do telefonu; z telefonu zadziała po wdrożeniu na serwer (etap 5).

1. Wpisz nazwę produktu w „Dodaj produkt” i kliknij **Dodaj do obserwowanych**.
2. Kliknij **Skanuj teraz**. Pierwszy skan dopisuje 90 dni historii demo i pokazuje wykres.
3. Kliknij **Symuluj okazję (demo)**. Sklep Demo A obniża cenę o 28%, ocena rośnie powyżej 90 i pojawia się ALERT.
4. Pod każdą ofertą rozwiń **Dlaczego taka ocena?**, żeby zobaczyć uzasadnienie.
5. **Wyślij alert testowy** sprawdza powiadomienia.

### 6. Alerty na WhatsApp (za darmo)

W panelu, w karcie **Powiadomienia**, rozwiń „Jak zdobyć klucz” i wykonaj 3 kroki (CallMeBot, darmowe
wiadomości tylko do siebie). Wpisz numer i klucz, kliknij **Zapisz WhatsApp**, potem **Wyślij alert testowy**.
Klucz jest zapisany tylko w Twojej bazie, nigdy w repozytorium.

Parametry wyszukiwania każdego produktu zmienisz w **Ustawienia wyszukiwania i alertów**: cena maksymalna,
próg oceny, minimalny rabat od typowej ceny i słowa, przy których oferta jest pomijana.

Te same funkcje są dostępne w API pod http://localhost:8000/docs:

- `POST /products` – dodaj produkt, np. `{"nazwa": "Słuchawki XYZ-100"}`. Zapamiętaj zwrócone `id`.
- `POST /products/{id}/scan` – ręczny skan. Pierwszy skan dopisuje 90 dni historii demo.
- `POST /products/{id}/scan` z `demo_okazja = true` – symuluje obniżkę o 28% i pokazuje alert.
- `GET /products/{id}/history` – historia cen, `GET /deals` – ostatnie oceny z uzasadnieniem.
- `POST /alerts/test` – wiadomość testowa (Telegram / e-mail, jeśli są ustawione w `.env`; zawsze też w logu).

Wszystkie dane demo są oznaczone `[DEMO]` i pochodzą z fikcyjnych sklepów `*.invalid`.

### Zatrzymanie

```
docker compose down
```

Dane bazy zostają w wolumenie `db_data`. Polecenie `docker compose down -v` **usuwa** bazę.

## Testy

```
docker compose run --rm api pytest -q
```

Test całego przepływu na prawdziwej bazie uruchamia się tylko z ustawionym `TEST_DATABASE_URL`
(ta baza zostaje wyczyszczona, więc nie podawaj bazy z danymi).

## Zasady projektu

- Tylko legalne źródła: oficjalne API, feedy, programy partnerskie. Sprawdzamy regulamin i robots.txt.
- Nie obchodzimy logowania, CAPTCHA ani zabezpieczeń stron.
- Przekreślona cena nie jest dowodem rabatu.
- Sekrety tylko w `.env` (nigdy w repozytorium).
- Baza danych nie jest wystawiona na zewnątrz; API słucha tylko na `127.0.0.1`.
- Bez płatnych usług i zakupów bez zgody użytkownika.

## Plan etapów

1. **Fundament** – struktura, Docker Compose, konfiguracja ✓
2. Lokalny MVP – model danych, API, scoring, tryb demo ✓ i panel web ✓ ← *jesteśmy tutaj*
3. Integracje źródeł – po jednym, z testem połączenia i dokumentacją warunków
4. Automatyzacja i alerty – cykliczne skany, raport dzienny, Telegram / e-mail
5. Wdrożenie 24/7 na VPS – HTTPS, kopie zapasowe, monitoring
6. Optymalizacja – skuteczność alertów, koszty, wersja 2
