"""
Shared alert notification stubs.
Configure credentials in .env to activate.
"""
from __future__ import annotations
import pandas as pd


# TODO: set SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, ALERT_FROM in .env
def send_email_alert(signals: pd.DataFrame, recipient: str = "", subject_prefix: str = "FinVision"):
    if signals.empty:
        return
    subject = f"{subject_prefix}: {len(signals)} signals"
    body = "\n".join(
        f"  {r.get('symbol', r.get('ticker', r.get('underlying', '?')))} "
        f"| {r.get('setup_bucket', r.get('alert_category', r.get('scanner_bucket', '?')))} "
        f"| Score:{r.get('total_score', '?')}"
        for _, r in signals.head(20).iterrows()
    )
    print(f"[EMAIL STUB] To:{recipient}\nSubject:{subject}\n{body}")


# TODO: set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env
def send_telegram_alert(signals: pd.DataFrame, prefix: str = "FinVision"):
    if signals.empty:
        return
    lines = [
        f"📊 {r.get('symbol', r.get('ticker', r.get('underlying', '?')))} "
        f"| {r.get('setup_bucket', r.get('alert_category', r.get('scanner_bucket', '?')))} "
        f"| {r.get('signal_quality', r.get('rating_label', '?'))} "
        f"| Score:{r.get('total_score', '?')}"
        for _, r in signals.head(10).iterrows()
    ]
    print(f"[TELEGRAM STUB]\n{prefix} Alerts\n" + "\n".join(lines))


# TODO: set DISCORD_WEBHOOK_URL in .env
def send_discord_alert(signals: pd.DataFrame, prefix: str = "FinVision"):
    if signals.empty:
        return
    print(f"[DISCORD STUB] {prefix}: {len(signals)} alerts ready to send.")
