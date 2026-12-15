from __future__ import annotations

from datetime import date, datetime
from typing import Optional

import yfinance as yf
import pandas as pd

from .models import EventInfo
from .utils import safe_str


def _parse_earnings_date(val) -> Optional[date]:
    """Try to extract a date from various yfinance calendar formats."""
    if val is None:
        return None
    if isinstance(val, (date, datetime)):
        return val.date() if isinstance(val, datetime) else val
    if isinstance(val, str):
        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%B %d, %Y"):
            try:
                return datetime.strptime(val, fmt).date()
            except (ValueError, TypeError):
                continue
    if isinstance(val, (int, float)):
        try:
            return datetime.fromtimestamp(val).date()
        except Exception:
            return None
    return None


def fetch_events(ticker: str) -> EventInfo:
    info = EventInfo()
    today = date.today()

    try:
        t = yf.Ticker(ticker.upper())

        # Attempt 1 — calendar dict
        earnings_date_raw = None
        try:
            cal = t.calendar
            if isinstance(cal, dict):
                ed = cal.get("Earnings Date")
                if isinstance(ed, (list, pd.DatetimeIndex)) and len(ed) > 0:
                    earnings_date_raw = ed[0]
                elif ed is not None:
                    earnings_date_raw = ed
        except Exception:
            pass

        # Attempt 2 — earnings_dates DataFrame
        if earnings_date_raw is None:
            try:
                ed_df = t.earnings_dates
                if ed_df is not None and not ed_df.empty:
                    # Future-most or soonest upcoming
                    future = ed_df[ed_df.index > pd.Timestamp(today)]
                    if not future.empty:
                        earnings_date_raw = future.index[-1]
                    else:
                        earnings_date_raw = ed_df.index[0]
            except Exception:
                pass

        parsed_date = _parse_earnings_date(earnings_date_raw)

        if parsed_date is not None:
            info.earnings_date = parsed_date.strftime("%Y-%m-%d")
            delta = (parsed_date - today).days
            info.days_to_earnings = delta

            if 0 <= delta <= 7:
                info.has_upcoming_earnings = True
                info.event_tag = "EARNINGS_NEAR"
            elif 0 <= delta <= 30:
                info.has_upcoming_earnings = True
                info.event_tag = "EARNINGS_UPCOMING"
            elif -7 <= delta < 0:
                info.has_upcoming_earnings = False
                info.event_tag = "POST_EARNINGS"
            else:
                info.has_upcoming_earnings = False
                info.event_tag = "NO_NEAR_CATALYST"
        else:
            info.has_upcoming_earnings = False
            info.event_tag = "NO_NEAR_CATALYST"
            info.days_to_earnings = None

    except Exception:
        info.has_upcoming_earnings = False
        info.event_tag = "NO_NEAR_CATALYST"

    # Set event note
    info.event_note = _build_event_note(info)
    return info


def _build_event_note(event: EventInfo) -> str:
    tag = safe_str(event.event_tag, "NO_NEAR_CATALYST")
    days = event.days_to_earnings
    ed = safe_str(event.earnings_date, "unknown date")

    if tag == "EARNINGS_NEAR":
        return f"Earnings are due in {days} day(s) on {ed} — this is a near-term catalyst that may introduce elevated volatility."
    elif tag == "EARNINGS_UPCOMING":
        return f"Earnings are scheduled in approximately {days} days on {ed} — a potential medium-term catalyst to monitor."
    elif tag == "POST_EARNINGS":
        return f"The company reported earnings {abs(days) if days else 'recently'} day(s) ago — financials reflect the most recent reporting period."
    else:
        return "No earnings or significant scheduled catalysts are expected in the near term."


def event_note(event: EventInfo) -> str:
    return _build_event_note(event)
