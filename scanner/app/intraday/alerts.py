import pandas as pd

# TODO: configure SMTP credentials in .env to enable email alerts
def send_email_alert(signals: pd.DataFrame, recipient: str = ""):
    if signals.empty:
        return
    subject = f"FinVision Intraday Scanner: {len(signals)} signals"
    body = "\n".join(
        f"  {r['symbol']} | {r.get('setup_bucket','?')} | Score:{r.get('total_score','?')} | Gap:{r.get('gap_pct',0):+.1f}%"
        for _, r in signals.iterrows()
    )
    print(f"[EMAIL STUB] To: {recipient}\nSubject: {subject}\n{body}")
    # TODO: implement with smtplib


# TODO: configure TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env
def send_telegram_alert(signals: pd.DataFrame):
    if signals.empty:
        return
    lines = [
        f"⚡ {r['symbol']} | {r.get('setup_bucket','?')} | {r.get('signal_quality','?')} | Score:{r.get('total_score','?')} | Gap:{r.get('gap_pct',0):+.1f}%"
        for _, r in signals.head(10).iterrows()
    ]
    print(f"[TELEGRAM STUB]\nFinVision Intraday Scan\n" + "\n".join(lines))
    # TODO: implement with requests to Telegram Bot API
