@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Asystent okazji - nie zamykaj tego okna

where py >nul 2>nul && (set PY=py -3) || (where python >nul 2>nul && (set PY=python) || set PY=)
if "%PY%"=="" (
  echo Instaluje Pythona - potrzebny do dzialania asystenta. Potwierdz, jesli Windows zapyta.
  winget install -e --id Python.Python.3.13 --accept-package-agreements --accept-source-agreements
  echo.
  echo Gotowe. Zamknij to okno i kliknij START-Windows.bat jeszcze raz.
  pause
  exit /b
)

findstr /r /c:"^WHATSAPP_KLUCZ=..*" ustawienia.txt >nul
if errorlevel 1 (
  echo Najpierw uzupelnij numer i klucz WhatsApp w pliku ustawienia.txt - zaraz sie otworzy.
  echo Po zapisaniu pliku kliknij START-Windows.bat jeszcze raz.
  notepad ustawienia.txt
  pause
  exit /b
)

if not exist widziane.json (
  echo Wysylam wiadomosc testowa na WhatsApp...
  %PY% asystent.py --test
)
%PY% asystent.py
pause
