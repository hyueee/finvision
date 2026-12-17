"""US equity market clock (NYSE regular session, New York time)."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
OPEN, CLOSE = time(9, 30), time(16, 0)

# NYSE full-day closures
HOLIDAYS = {
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03",
    "2026-09-07", "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05",
    "2027-09-06", "2027-11-25", "2027-12-24",
}
# 1 pm early closes
EARLY = {"2026-11-27": time(13, 0), "2026-12-24": time(13, 0), "2027-11-26": time(13, 0)}


def now_ny() -> datetime:
    return datetime.now(NY)


def is_trading_day(d: date) -> bool:
    return d.weekday() < 5 and d.isoformat() not in HOLIDAYS


def close_time(d: date) -> time:
    return EARLY.get(d.isoformat(), CLOSE)


def is_open(t: datetime | None = None) -> bool:
    t = (t or now_ny()).astimezone(NY)
    return is_trading_day(t.date()) and OPEN <= t.time() < close_time(t.date())


def minutes_since_open(t: datetime | None = None) -> float:
    t = (t or now_ny()).astimezone(NY)
    return (t - t.replace(hour=9, minute=30, second=0, microsecond=0)).total_seconds() / 60


def minutes_to_close(t: datetime | None = None) -> float:
    t = (t or now_ny()).astimezone(NY)
    c = close_time(t.date())
    return (t.replace(hour=c.hour, minute=c.minute, second=0, microsecond=0) - t).total_seconds() / 60


def next_open(t: datetime | None = None) -> datetime:
    t = (t or now_ny()).astimezone(NY)
    d = t.date()
    if is_trading_day(d) and t.time() < OPEN:
        return datetime.combine(d, OPEN, NY)
    d += timedelta(days=1)
    while not is_trading_day(d):
        d += timedelta(days=1)
    return datetime.combine(d, OPEN, NY)


def session(t: datetime | None = None) -> dict:
    t = (t or now_ny()).astimezone(NY)
    if is_open(t):
        return {"state": "OPEN", "label": "Market open", "ny_time": t.strftime("%H:%M"), "minutes_to_close": round(minutes_to_close(t))}
    nxt = next_open(t)
    pre = is_trading_day(t.date()) and t.time() < OPEN
    return {"state": "PRE" if pre else "CLOSED", "label": "Pre-market" if pre else "Market closed",
            "ny_time": t.strftime("%H:%M"), "next_open": nxt.isoformat(), "hours_to_open": round((nxt - t).total_seconds() / 3600, 1)}


def trade_date(t: datetime | None = None) -> str:
    return (t or now_ny()).astimezone(NY).date().isoformat()
