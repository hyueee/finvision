from __future__ import annotations
import yfinance as yf
from datetime import date, datetime
from app.coach.utils import safe_str


def fetch_events(ticker: str) -> dict:
    result = {
        "has_upcoming_earnings": False,
        "earnings_date": None,
        "days_to_earnings": None,
        "event_tag": "NO_NEAR_EVENT",
        "event_note": "No upcoming earnings event detected in the near term.",
    }
    try:
        t = yf.Ticker(ticker)
        cal = t.calendar
        earn_date = None

        if isinstance(cal, dict) and "Earnings Date" in cal:
            raw = cal["Earnings Date"]
            if hasattr(raw, "__iter__") and not isinstance(raw, str):
                raw = list(raw)
                if raw:
                    earn_date = raw[0]
            else:
                earn_date = raw

        if earn_date is None:
            try:
                df = t.earnings_dates
                if df is not None and not df.empty:
                    future = df[df.index > datetime.now()]
                    if not future.empty:
                        earn_date = future.index[0]
            except Exception:
                pass

        if earn_date is None:
            return result

        if hasattr(earn_date, "date"):
            earn_date = earn_date.date()
        elif isinstance(earn_date, str):
            earn_date = datetime.fromisoformat(earn_date[:10]).date()

        today = date.today()
        days = (earn_date - today).days

        result["earnings_date"] = str(earn_date)
        result["days_to_earnings"] = days

        if days < 0 and days >= -7:
            result["event_tag"] = "POST_EARNINGS"
            result["has_upcoming_earnings"] = False
            result["event_note"] = (
                f"Earnings were reported about {abs(days)} day(s) ago. "
                "The stock may still be reacting to those results."
            )
        elif 0 <= days <= 7:
            result["event_tag"] = "EARNINGS_NEAR"
            result["has_upcoming_earnings"] = True
            result["event_note"] = (
                f"Earnings are only {days} day(s) away — the stock could move sharply "
                "in either direction. This is a higher-uncertainty window."
            )
        elif days <= 30:
            result["event_tag"] = "EARNINGS_UPCOMING"
            result["has_upcoming_earnings"] = True
            result["event_note"] = (
                f"Earnings are about {days} days away. Prices sometimes start moving "
                "in anticipation, so keep an eye on news and analyst expectations."
            )
        else:
            result["event_tag"] = "NO_NEAR_EVENT"
            result["event_note"] = (
                f"The next earnings report is roughly {days} days away, "
                "so there is no immediate event pressure on the stock right now."
            )

    except Exception:
        pass

    return result
