#!/bin/bash
# Uruchamia AI Deal Hunter na tym komputerze (macOS). Wystarczy kliknąć dwa razy.
cd "$(dirname "$0")"
if ! command -v docker >/dev/null 2>&1; then
  echo "Brak programu Docker Desktop. Zainstaluj go: https://www.docker.com/products/docker-desktop/"
  open "https://www.docker.com/products/docker-desktop/"; read -p "Enter, aby zamknąć"; exit 1
fi
if ! docker info >/dev/null 2>&1; then
  echo "Docker Desktop nie działa. Otwórz go, poczekaj aż się włączy i spróbuj ponownie."
  read -p "Enter, aby zamknąć"; exit 1
fi
if [ ! -f .env ]; then
  PASS=$(LC_ALL=C tr -dc 'a-z0-9' </dev/urandom | head -c 24)
  sed "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$PASS/" .env.example > .env
  echo "Utworzono plik konfiguracji .env z losowym hasłem bazy."
fi
echo "Uruchamiam (pierwszy raz może potrwać kilka minut)..."
docker compose up -d --build || { echo "Coś poszło nie tak. Skopiuj tekst z tego okna i wyślij go Claude."; read -p "Enter"; exit 1; }
for i in $(seq 60); do curl -fs http://localhost:8000/health >/dev/null && break; sleep 2; done
open "http://localhost:8000/panel"
echo "Gotowe! Panel: http://localhost:8000/panel"
