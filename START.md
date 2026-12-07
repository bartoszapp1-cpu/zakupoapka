# Jak zacząć – instrukcja dla laika

Ta instrukcja jest dla Ciebie, jeśli nie znasz się na programowaniu. Wszystko jest **za darmo**
i działa na Twoim komputerze. Potrzebujesz ok. 30 minut za pierwszym razem.

## Jak to działa w praktyce

1. **OLX i Allegro wysyłają Ci powiadomienie** na telefon, gdy pojawi się nowe ogłoszenie
   pasujące do Twojego wyszukiwania (to ich własna, darmowa funkcja).
2. Otwierasz ogłoszenie i szukasz **4–6 podobnych ofert** (ten sam model, podobny stan). Spisujesz ich ceny.
3. W panelu, w karcie **„Czy opłaca się kupić i odsprzedać?”**, wpisujesz cenę i ceny porównawcze.
4. Dostajesz werdykt: **KUPUJ**, **NEGOCJUJ** (z maksymalną ceną, jaką możesz zaproponować)
   albo **NIE KUPUJ**. Ocena jest celowo surowa: liczy prowizje, wysyłkę, podatek, ryzyko
   i to, że ludzie zbijają cenę.

Automatyczne przeszukiwanie OLX, Allegro i Lidla nie jest możliwe legalnie (regulaminy tego zabraniają,
a serwisy nie udostępniają danych), dlatego korzystamy z ich własnych powiadomień.

## Krok 1. Zainstaluj Docker Desktop (raz)

1. Wejdź na https://www.docker.com/products/docker-desktop/ i pobierz wersję na swój komputer.
2. Zainstaluj (Dalej → Dalej → Zakończ). Na Windows może poprosić o restart – zgódź się.
3. Uruchom **Docker Desktop**. Przy pierwszym starcie możesz pominąć logowanie („Skip”).
   Poczekaj, aż na dole okna pojawi się zielony napis, że działa.

## Krok 2. Pobierz program (raz)

1. Wejdź na https://github.com/bartoszapp1-cpu/zakupoapka
2. Kliknij zielony przycisk **Code** → **Download ZIP**.
3. Rozpakuj plik ZIP, np. do folderu **Dokumenty** (prawy przycisk → „Wyodrębnij wszystkie”).

## Krok 3. Uruchom

- **Windows:** w rozpakowanym folderze kliknij dwa razy **START-Windows.bat**.
  Jeśli pojawi się niebieskie okno „System Windows ochronił komputer”, kliknij
  „Więcej informacji” → „Uruchom mimo to”.
- **Mac:** kliknij **START-Mac.command** prawym przyciskiem → **Otwórz** → **Otwórz**.

Za pierwszym razem trwa to kilka minut. Potem przeglądarka sama otworzy panel:
**http://localhost:8000/panel**. Tę stronę warto dodać do zakładek.

Wyłączanie: **STOP-Windows.bat** / **STOP-Mac.command**. Twoje dane zostają zapisane.

## Krok 4. Alerty na WhatsApp (5 minut)

W panelu, w karcie **Powiadomienia**, rozwiń „Jak zdobyć klucz” i zrób 3 kroki.
Potem wpisz numer i klucz, kliknij **Zapisz WhatsApp** i **Wyślij alert testowy**.

## Krok 5. Powiadomienia z OLX i Allegro (na telefonie)

- **OLX** (aplikacja): wyszukaj np. „iPhone 13 128GB”, ustaw filtry (cena, lokalizacja, stan),
  potem kliknij **zapisz / obserwuj wyszukiwanie** i włącz powiadomienia.
- **Allegro / Allegro Lokalnie** (aplikacja): wyszukaj, ustaw filtry, sortuj od najnowszych
  i zapisz wyszukiwanie (ikonka obserwowania). Włącz powiadomienia w ustawieniach aplikacji.
- **Lidl**: brak powiadomień – przeglądaj gazetkę w aplikacji Lidl Plus raz w tygodniu.

Wskazówka: im dokładniejsze wyszukiwanie (konkretny model), tym mniej śmieci i szybsza reakcja.

## Zasady, które chronią pieniądze

- **Zacznij od małego budżetu** (np. 500–1000 zł) i jednej kategorii, na której się znasz.
- **Kupuj tylko przy werdykcie KUPUJ.** Przy NEGOCJUJ proponuj najwyżej podaną cenę maksymalną.
- **Odbiór osobisty i sprawdzenie działania.** Telefony: sprawdź blokadę iCloud/Google, IMEI, baterię.
- **Nigdy nie klikaj linków „do odbioru płatności”** od kupujących i nie płać poza platformą –
  to najczęstsze oszustwo.
- **Za tanio = podejrzane.** Cena dużo niższa niż u innych to często podróbka, kradzież albo oszustwo.

## Podatki (ważne, gdy zaczniesz sprzedawać regularnie)

- Sprzedaż rzeczy w ciągu 6 miesięcy od zakupu (licząc od końca miesiąca zakupu) – od zysku płaci się PIT.
  Kalkulator domyślnie to uwzględnia.
- Gdy na jednej platformie przekroczysz **30 sprzedaży lub ok. 2000 euro w roku**, platforma zgłasza Cię
  do urzędu skarbowego (DAC7). Samo zgłoszenie nie oznacza podatku, ale regularny handel urząd może uznać
  za działalność (działalność nierejestrowana: do 10 813,50 zł przychodu na kwartał w 2026 r.).
- To nie jest porada podatkowa. Przy większej skali zapytaj księgową.

## Jeśli coś nie działa

Zrób zrzut ekranu albo skopiuj tekst z czarnego okna i wyślij go do Claude w tym projekcie.
