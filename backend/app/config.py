"""Konfiguracja aplikacji wczytywana ze zmiennych środowiskowych (.env).

Sekrety (hasła, klucze API, tokeny) nigdy nie trafiają do kodu ani repozytorium.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "AI Deal Hunter"
    app_env: str = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://dealhunter:dealhunter@db:5432/dealhunter"

    # Tryb demonstracyjny: jawnie oznaczone dane testowe zamiast prawdziwych źródeł.
    demo_mode: bool = True

    # Progi oceny okazji (0-100), konfigurowalne.
    alert_threshold: int = 60
    score_exceptional: int = 90
    score_very_good: int = 75

    # Powiadomienia (puste = kanał wyłączony).
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    alert_email_to: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
