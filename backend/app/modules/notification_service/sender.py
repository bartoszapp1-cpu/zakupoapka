"""Wysyłka powiadomień. Kanał bez konfiguracji jest pomijany; zawsze zostaje wpis w logu."""
from __future__ import annotations

import json
import logging
import smtplib
import urllib.parse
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


def _whatsapp(phone: str, apikey: str, text: str) -> None:
    """WhatsApp przez CallMeBot (darmowe, tylko wiadomości do siebie)."""
    q = urllib.parse.urlencode({"phone": phone, "text": text[:1500], "apikey": apikey})
    with urllib.request.urlopen(f"https://api.callmebot.com/whatsapp.php?{q}", timeout=20) as r:
        body = r.read().decode("utf-8", "replace")
    if r.status != 200 or "ERROR" in body.upper():
        raise RuntimeError(f"CallMeBot: {body[:200]}")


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


def send(s: Settings, text: str, app_settings: dict | None = None) -> list[dict]:
    """Wysyła tekst wszystkimi skonfigurowanymi kanałami. Zwraca wynik dla każdego kanału.

    `app_settings` – ustawienia z panelu (tabela app_settings), np. numer i klucz WhatsApp.
    """
    results = []
    channels = []
    a = app_settings or {}
    if a.get("whatsapp_phone") and a.get("whatsapp_apikey"):
        channels.append(("whatsapp", lambda _s, t: _whatsapp(a["whatsapp_phone"], a["whatsapp_apikey"], t)))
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
