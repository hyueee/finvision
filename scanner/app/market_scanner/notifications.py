"""Market-scanner alert delivery (Telegram / Discord / email via app.shared.notify)."""
import pandas as pd

from app.shared.notify import notify, send_discord, send_email, send_telegram


def _lines(alerts: pd.DataFrame, limit: int = 10) -> list[str]:
    return [
        f"{r.get('ticker', '?')} | {r.get('alert_category', '?')} | Score:{r.get('total_score', '?')}"
        for _, r in alerts.head(limit).iterrows()
    ]


def build_alert_message(alerts: pd.DataFrame) -> str:
    return f"📊 FinVision Market Scanner: {len(alerts)} alerts\n" + "\n".join(_lines(alerts))


def send_email_alert(alerts: pd.DataFrame, recipient: str = ""):
    if alerts.empty:
        return False, "no alerts"
    return send_email(f"FinVision Market Scanner: {len(alerts)} alerts", build_alert_message(alerts))


def send_telegram_alert(alerts: pd.DataFrame):
    if alerts.empty:
        return False, "no alerts"
    return send_telegram(build_alert_message(alerts))


def send_discord_alert(alerts: pd.DataFrame):
    if alerts.empty:
        return False, "no alerts"
    return send_discord(build_alert_message(alerts))


def send_all(alerts: pd.DataFrame) -> dict:
    """Send to every configured channel. Returns {channel: (ok, detail)}."""
    if alerts.empty:
        return {}
    return notify(build_alert_message(alerts), subject=f"FinVision Market Scanner: {len(alerts)} alerts")
