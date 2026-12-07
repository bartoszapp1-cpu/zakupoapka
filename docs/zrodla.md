# Źródła danych – kandydaci do integracji

To lista **do analizy**, a nie potwierdzenie, że integracja jest możliwa.
Przed integracją każdego źródła sprawdzamy regulamin, robots.txt, limity i oficjalne API lub feedy.
Nie obchodzimy logowania, CAPTCHA ani zabezpieczeń.

| Źródło | Metoda dostępu | Warunki | Limity | Klucze API | Odświeżanie | Status |
|---|---|---|---|---|---|---|
| Allegro | do sprawdzenia | do sprawdzenia | – | – | – | nie analizowano |
| Ceneo | do sprawdzenia | do sprawdzenia | – | – | – | nie analizowano |
| Amazon.pl | do sprawdzenia | do sprawdzenia | – | – | – | nie analizowano |
| Media Expert | do sprawdzenia | do sprawdzenia | – | – | – | nie analizowano |
| RTV Euro AGD | do sprawdzenia | do sprawdzenia | – | – | – | nie analizowano |
| x-kom | do sprawdzenia | do sprawdzenia | – | – | – | nie analizowano |
| Media Markt | do sprawdzenia | do sprawdzenia | – | – | – | nie analizowano |
| Morele | do sprawdzenia | do sprawdzenia | – | – | – | nie analizowano |
| Decathlon | do sprawdzenia | do sprawdzenia | – | – | – | nie analizowano |
| Zalando | do sprawdzenia | do sprawdzenia | – | – | – | nie analizowano |
| Tryb demo | dane testowe | – | – | – | ręcznie | planowany (etap 2) |

## OLX, Allegro, Lidl (sprawdzone 2026-12-07)

- **OLX**: API partnerskie służy do zarządzania własnymi ogłoszeniami (dostęp po weryfikacji firmy),
  nie do przeszukiwania cudzych. Regulamin nie pozwala na automatyczne pobieranie ofert.
  Zamiast tego: w aplikacji OLX zapisz wyszukiwanie i włącz powiadomienia (darmowe).
- **Allegro**: wyszukiwanie ofert usunięte z publicznego API, scraping zakazany. Zamiast tego:
  zapisane wyszukiwania / obserwowane w aplikacji Allegro.
- **Lidl**: brak API i feedu. Gazetki tylko do ręcznego przeglądania.
- **WhatsApp**: CallMeBot (darmowy, tylko wiadomości do siebie) albo oficjalne WhatsApp Cloud API od Meta
  (płatne za wiadomość, wymaga konta firmowego Meta).
