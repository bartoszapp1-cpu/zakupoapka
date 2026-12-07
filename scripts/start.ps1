# Uruchomienie AI Deal Hunter (Windows). Dane zostają na tym komputerze.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "Brak programu Docker Desktop. Zainstaluj go ze strony https://www.docker.com/products/docker-desktop/ i uruchom ponownie." -ForegroundColor Red
    Start-Process "https://www.docker.com/products/docker-desktop/"
    exit 1
}
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker Desktop jest zainstalowany, ale nie dziala. Otworz go, poczekaj az sie wlaczy i sprobuj ponownie." -ForegroundColor Yellow
    exit 1
}
if (-not (Test-Path ".env")) {
    $pass = -join ((48..57) + (97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ })
    (Get-Content ".env.example") -replace "POSTGRES_PASSWORD=.*", "POSTGRES_PASSWORD=$pass" | Set-Content ".env" -Encoding UTF8
    Write-Host "Utworzono plik konfiguracji .env z losowym haslem bazy."
}
Write-Host "Uruchamiam (pierwszy raz moze potrwac kilka minut)..."
docker compose up -d --build
if ($LASTEXITCODE -ne 0) { Write-Host "Cos poszlo nie tak. Skopiuj tekst z tego okna i wyslij go Claude." -ForegroundColor Red; exit 1 }
for ($i = 0; $i -lt 60; $i++) {
    try { Invoke-WebRequest "http://localhost:8000/health" -UseBasicParsing -TimeoutSec 2 *> $null; break } catch { Start-Sleep 2 }
}
Start-Process "http://localhost:8000/panel"
Write-Host "Gotowe! Panel: http://localhost:8000/panel" -ForegroundColor Green
