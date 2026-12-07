@echo off
cd /d "%~dp0"
docker compose stop
echo Zatrzymano. Dane zostaja zapisane.
pause
