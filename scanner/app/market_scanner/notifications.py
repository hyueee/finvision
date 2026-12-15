import pandas as pd

# TODO: configure SMTP in .env for email alerts
def send_email_alert(alerts: pd.DataFrame, recipient: str = ""):
    if alerts.empty:
        return
    subject = f"FinVision Market Scanner: {len(alerts)} alerts"
    body = "\n".join(
        f"  {r.get('ticker', '?')} | {r.get('alert_category', '?')} | Score:{r.get('total_score', '?')}"
        for _, r in alerts.head(10).iterrows()
    )
    print(f"[EMAIL STUB] To:{recipient}\nSubject:{subject}\n{body}")


# TODO: configure TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID in .env
def send_telegram_alert(alerts: pd.DataFrame):
    if alerts.empty:
        return
    lines = [
        f"📊 {r.get('ticker', '?')} | {r.get('alert_category', '?')} | Score:{r.get('total_score', '?')}"
        for _, r in alerts.head(10).iterrows()
    ]
    print("[TELEGRAM STUB]\nFinVision Market Scanner\n" + "\n".join(lines))


# TODO: configure DISCORD_WEBHOOK_URL in .env
def send_discord_alert(alerts: pd.DataFrame):
    if alerts.empty:
        return
    print(f"[DISCORD STUB] {len(alerts)} alerts ready to send.")
