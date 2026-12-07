#!/bin/bash
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Brak Pythona. Pobierz go ze strony https://www.python.org/downloads/ i uruchom ten plik ponownie."
  open "https://www.python.org/downloads/"; read -p "Enter, aby zamknąć"; exit 1
fi
if ! grep -qE '^WHATSAPP_KLUCZ=.+' ustawienia.txt; then
  echo "Najpierw uzupełnij numer i klucz WhatsApp w pliku ustawienia.txt (zaraz się otworzy), zapisz i uruchom ponownie."
  open -e ustawienia.txt; read -p "Enter, aby zamknąć"; exit 1
fi
[ -f widziane.json ] || { echo "Wysyłam wiadomość testową na WhatsApp..."; python3 asystent.py --test; }
python3 asystent.py
