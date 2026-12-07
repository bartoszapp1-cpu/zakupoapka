"""Wysyłka powiadomień. Kanał bez konfiguracji jest pomijany; zawsze zostaje wpis w logu."""
from __future__ import annotations

import json
import logging
import smtplib
import urllib.request
from email.message import EmailMessage

from app.config import Settings

log = logging.getLogger("deal_hunter.alerts")


def _telegram(s: Settings, text: str) -> None:
    data = json.dumps({"chat_id": s.telegram_chat_id, "text": text}).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{s.telegram_bot_token}/sendMessage",
        data=data, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=10).read()


def _email(s: Settings, text: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = "AI Deal Hunter – alert"
    msg["From"] = s.smtp_user
    msg["To"] = s.alert_email_to
    msg.set_content(text)
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
        smtp.starttls()
        if s.smtp_user:
            smtp.login(s.smtp_user, s.smtp_password)
        smtp.send_message(msg)


def send(s: Settings, text: str) -> list[dict]:
    """Wysyła tekst wszystkimi skonfigurowanymi kanałami. Zwraca wynik dla każdego kanału."""
    results = []
    channels = []
    if s.telegram_bot_token and s.telegram_chat_id:
        channels.append(("telegram", _telegram))
    if s.smtp_host and s.alert_email_to:
        channels.append(("email", _email))
    for name, fn in channels:
        try:
            fn(s, text)
            results.append({"channel": name, "status": "sent", "error": None})
        except Exception as e:  # błąd kanału nie zatrzymuje reszty
            results.append({"channel": name, "status": "failed", "error": str(e)[:300]})
    log.info("ALERT: %s", text)
    results.append({"channel": "log", "status": "sent", "error": None})
    return results
