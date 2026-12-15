"""Send FinVision alerts to Telegram, Discord and/or email.

Configure any subset in `.env` (see .env.example):

    TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
    DISCORD_WEBHOOK_URL
    SMTP_HOST, SMTP_PORT (587), SMTP_USER, SMTP_PASSWORD, ALERT_EMAIL_TO, ALERT_EMAIL_FROM (optional)

Every sender returns (ok, detail) and never raises, so one broken channel
can't stop the others or crash a scan.
"""
from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage

import requests

from app.shared.env import get

TIMEOUT = 15
TELEGRAM_LIMIT = 4000   # API max is 4096 chars
DISCORD_LIMIT = 1900    # API max is 2000 chars


def configured_channels() -> dict[str, bool]:
    return {
        "telegram": bool(get("TELEGRAM_BOT_TOKEN") and get("TELEGRAM_CHAT_ID")),
        "discord": bool(get("DISCORD_WEBHOOK_URL")),
        "email": bool(get("SMTP_HOST") and get("ALERT_EMAIL_TO")),
    }


def _chunks(text: str, limit: int) -> list[str]:
    """Split on line boundaries so messages stay under each API's size limit."""
    out, cur = [], ""
    for line in text.splitlines(keepends=True):
        while len(line) > limit:
            if cur:
                out.append(cur)
                cur = ""
            out.append(line[:limit])
            line = line[limit:]
        if len(cur) + len(line) > limit:
            out.append(cur)
            cur = ""
        cur += line
    if cur:
        out.append(cur)
    return out or [""]


def send_telegram(text: str) -> tuple[bool, str]:
    token, chat = get("TELEGRAM_BOT_TOKEN"), get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return False, "not configured"
    try:
        for part in _chunks(text, TELEGRAM_LIMIT):
            r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                              json={"chat_id": chat, "text": part, "disable_web_page_preview": True},
                              timeout=TIMEOUT)
            if r.status_code != 200:
                return False, f"HTTP {r.status_code}: {r.text[:150]}"
        return True, "sent"
    except requests.RequestException as exc:
        return False, f"{type(exc).__name__}: {exc}"[:200]


def send_discord(text: str) -> tuple[bool, str]:
    url = get("DISCORD_WEBHOOK_URL")
    if not url:
        return False, "not configured"
    try:
        for part in _chunks(text, DISCORD_LIMIT):
            r = requests.post(url, json={"content": part, "username": "FinVision"}, timeout=TIMEOUT)
            if r.status_code not in (200, 204):
                return False, f"HTTP {r.status_code}: {r.text[:150]}"
        return True, "sent"
    except requests.RequestException as exc:
        return False, f"{type(exc).__name__}: {exc}"[:200]


def send_email(subject: str, body: str) -> tuple[bool, str]:
    host, to = get("SMTP_HOST"), get("ALERT_EMAIL_TO")
    if not (host and to):
        return False, "not configured"
    user, password = get("SMTP_USER"), get("SMTP_PASSWORD")
    port = int(get("SMTP_PORT", "587") or 587)
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = get("ALERT_EMAIL_FROM") or user or to
    msg["To"] = to
    msg.set_content(body)
    try:
        ctx = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(host, port, context=ctx, timeout=TIMEOUT) as s:
                if user:
                    s.login(user, password)
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=TIMEOUT) as s:
                s.starttls(context=ctx)
                if user:
                    s.login(user, password)
                s.send_message(msg)
        return True, "sent"
    except (smtplib.SMTPException, OSError) as exc:
        return False, f"{type(exc).__name__}: {exc}"[:200]


def notify(text: str, subject: str = "FinVision alert") -> dict[str, tuple[bool, str]]:
    """Send ``text`` to every configured channel. Returns {channel: (ok, detail)}."""
    results = {}
    channels = configured_channels()
    if channels["telegram"]:
        results["telegram"] = send_telegram(text)
    if channels["discord"]:
        results["discord"] = send_discord(text)
    if channels["email"]:
        results["email"] = send_email(subject, text)
    return results
