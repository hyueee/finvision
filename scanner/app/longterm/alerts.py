import pandas as pd

# TODO: configure SMTP credentials in .env to enable email alerts
def send_email_alert(signals: pd.DataFrame, recipient: str = ""):
    if signals.empty:
        return
    subject = f"FinVision Long-Term Scanner: {len(signals)} signals"
    body_lines = [f"  {r['symbol']} | {r.get('investment_bucket','?')} | Score:{r.get('total_score','?')}"
                  for _, r in signals.iterrows()]
    body = "\n".join(body_lines)
    print(f"[EMAIL STUB] To: {recipient}\nSubject: {subject}\n{body}")
    # TODO: implement with smtplib


# TODO: configure TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env to enable
def send_telegram_alert(signals: pd.DataFrame):
    if signals.empty:
        return
    lines = [f"📊 {r['symbol']} | {r.get('investment_bucket','?')} | {r.get('total_score','?')}"
             for _, r in signals.head(10).iterrows()]
    message = "FinVision Long-Term Scan\n" + "\n".join(lines)
    print(f"[TELEGRAM STUB] {message}")
    # TODO: implement with requests to Telegram Bot API
