# AI Deal Hunter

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
├── web_app/                  # panel użytkownika (etap 2)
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

### Zatrzymanie

```
docker compose down
```

Dane bazy zostają w wolumenie `db_data`. Polecenie `docker compose down -v` **usuwa** bazę.

## Testy

```
docker compose run --rm api pytest -q
```

## Zasady projektu

- Tylko legalne źródła: oficjalne API, feedy, programy partnerskie. Sprawdzamy regulamin i robots.txt.
- Nie obchodzimy logowania, CAPTCHA ani zabezpieczeń stron.
- Przekreślona cena nie jest dowodem rabatu.
- Sekrety tylko w `.env` (nigdy w repozytorium).
- Baza danych nie jest wystawiona na zewnątrz; API słucha tylko na `127.0.0.1`.
- Bez płatnych usług i zakupów bez zgody użytkownika.

## Plan etapów

1. **Fundament** – struktura, Docker Compose, konfiguracja ← *jesteśmy tutaj*
2. Lokalny MVP – model danych, migracje, API, panel, scoring, tryb demo
3. Integracje źródeł – po jednym, z testem połączenia i dokumentacją warunków
4. Automatyzacja i alerty – cykliczne skany, raport dzienny, Telegram / e-mail
5. Wdrożenie 24/7 na VPS – HTTPS, kopie zapasowe, monitoring
6. Optymalizacja – skuteczność alertów, koszty, wersja 2
