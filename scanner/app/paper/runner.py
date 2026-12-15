"""Drive the paper-trading engine: live daily account and historical replay.

Live account  : scanner/data/paper/account.json, advanced one trading day at a
                time from the latest saved swing scan + fresh daily prices.
Replay        : re-scores a universe day by day over the last N sessions with
                the same swing scoring, so you get a P/L curve immediately.

Replay caveats (shown in the UI): the universe is today's list (survivorship
bias), earnings dates are not known historically so the earnings filter is
off, and fills are at the daily close.
"""
from __future__ import annotations

import json
import os
from datetime import datetime

import pandas as pd

from app.paper import engine
from app.shared.parallel import parallel_map

PAPER_DIR = os.path.join("data", "paper")
ACCOUNT_PATH = os.path.join(PAPER_DIR, "account.json")
BENCHMARK = "SPY"
LOOKBACK_BARS = 276          # ~ the swing scanner's 400 calendar days
NEUTRAL_EVENT = {"has_upcoming_earnings": False, "earnings_date": None, "days_to_earnings": None,
                 "event_tag": "UNKNOWN", "event_note": ""}


# ── persistence ─────────────────────────────────────────────────────────────

def load_account(path: str | None = None) -> dict | None:
    try:
        with open(path or ACCOUNT_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def save_account(account: dict, path: str | None = None) -> None:
    path = path or ACCOUNT_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(account, fh, indent=1, default=str)
    os.replace(tmp, path)  # atomic: a crash never leaves half a file


def reset_account(cfg: engine.BotConfig | None = None, path: str | None = None) -> dict:
    acct = engine.new_account(cfg)
    acct["created"] = datetime.now().isoformat(timespec="seconds")
    save_account(acct, path)
    return acct


# ── helpers ─────────────────────────────────────────────────────────────────

def _bars_on(histories: dict, date) -> dict:
    out = {}
    for sym, h in histories.items():
        if h is not None and not h.empty and date in h.index:
            row = h.loc[date]
            out[sym] = {k: float(row[k]) for k in ("Open", "High", "Low", "Close")}
    return out


def _closes_on(histories: dict, date) -> dict:
    """Last close on or before ``date`` for each symbol (handles missing bars)."""
    out = {}
    for sym, h in histories.items():
        if h is None or h.empty:
            continue
        upto = h.loc[:date]
        if not upto.empty:
            out[sym] = float(upto["Close"].iloc[-1])
    return out


def _fetch(symbols, period: str, progress_cb=None) -> dict:
    from app.shared.data_sources import get_daily_history

    def one(sym):
        h = get_daily_history(sym, period=period)
        if h is None or h.empty:
            return None
        h = h.copy()
        h.index = pd.to_datetime(h.index).tz_localize(None).normalize()
        return sym, h[~h.index.duplicated(keep="last")]

    results, _ = parallel_map(one, list(dict.fromkeys(symbols)), progress_cb)
    return dict(results)


def _d(ts) -> str:
    return pd.Timestamp(ts).strftime("%Y-%m-%d")


# ── live account ────────────────────────────────────────────────────────────

def run_live_step(account: dict | None = None, swing_df: pd.DataFrame | None = None,
                  risk_flags: dict | None = None, progress_cb=None) -> tuple[dict, list[str]]:
    """Advance the live account to the latest trading day. Returns (account, messages)."""
    from app.shared.prefs import in_focus
    from app.swing.outputs import load_latest

    account = account or load_account() or reset_account()
    msgs: list[str] = []
    if swing_df is None:
        swing_df = load_latest()
    if swing_df is None or swing_df.empty:
        return account, ["No saved swing scan yet. Run a Swing scan first; the bot picks from its results."]
    swing_df = swing_df[swing_df["symbol"].astype(str).map(in_focus)]
    if "scanned_at" in swing_df.columns and not swing_df.empty:
        age = (pd.Timestamp.now() - pd.to_datetime(swing_df["scanned_at"].iloc[0], errors="coerce")).days
        if age >= 3:
            msgs.append(f"Swing scan is {age} days old; picks may be stale. Re-run the Swing scan for fresher ideas.")

    rows = swing_df.to_dict("records")
    for r in rows:
        r["risk_severity"] = (risk_flags or {}).get(r["symbol"])
    candidates = engine.pick_candidates(rows, account)[:25]
    symbols = [BENCHMARK, *account["positions"], *[c["symbol"] for c in candidates]]
    hist = _fetch(symbols, "3mo", progress_cb)
    bench = hist.get(BENCHMARK)
    if bench is None or bench.empty:
        return account, msgs + ["Could not load SPY prices from Yahoo Finance; try again later."]

    last = pd.Timestamp(account["last_date"]) if account.get("last_date") else None
    days = [d for d in bench.index if last is None or d > last]
    if last is None:
        days = days[-1:]
    if not days:
        return account, msgs + [f"Already up to date ({account['last_date']}). The next step is after the next US close."]

    scores = {r["symbol"]: r.get("total_score") for r in rows}
    for i, day in enumerate(days):
        engine.process_exits(account, _d(day), _bars_on(hist, day), scores if i == len(days) - 1 else None)
        if i == len(days) - 1:
            closes = _closes_on(hist, day)
            # enter at today's close using today's prices, not the scan's stale close
            fresh = []
            for c in candidates:
                if c["symbol"] in closes:
                    fresh.append({**c, "close": closes[c["symbol"]]})
            engine.process_entries(account, _d(day), fresh, closes)
        engine.record_equity(account, _d(day), _closes_on(hist, day), float(bench.loc[:day]["Close"].iloc[-1]))
    save_account(account)
    msgs.append(f"Processed {len(days)} trading day(s) through {_d(days[-1])}.")
    return account, msgs


# ── replay ──────────────────────────────────────────────────────────────────

def replay_universe(n: int) -> list[str]:
    """Spread n symbols evenly across the (sector-grouped) default universe."""
    from app.shared.universe import get_universe

    uni = get_universe("swing")
    if n >= len(uni):
        return uni
    step = len(uni) / n
    return [uni[int(i * step)] for i in range(n)]


def run_replay(symbols: list[str], days: int = 60, cfg: engine.BotConfig | None = None,
               progress_cb=None) -> dict:
    """Simulate the bot over the last ``days`` sessions. Returns a finished account dict."""
    from app.shared.rs_rank import rank_rs
    from app.swing.config import DEFAULT_MODE
    from app.swing.scanner import scan_symbol

    def fetch_cb(i, total, label):
        if progress_cb:
            progress_cb(i, total, f"Downloading {label}")

    hist = _fetch([BENCHMARK, *symbols], "2y", fetch_cb)
    bench = hist.pop(BENCHMARK, None)
    if bench is None or bench.empty or not hist:
        raise RuntimeError("Could not load price history from Yahoo Finance.")
    sessions = list(bench.index[-days:])
    account = engine.new_account(cfg, name=f"Replay · {len(hist)} stocks · {days} days")
    account["created"] = datetime.now().isoformat(timespec="seconds")
    mode = DEFAULT_MODE

    for i, day in enumerate(sessions):
        def score_one(sym, day=day):
            h = hist[sym].loc[:day].tail(LOOKBACK_BARS)
            if len(h) < 60 or h.index[-1] != day:
                return None
            return scan_symbol(sym, mode, daily_df=h, event=NEUTRAL_EVENT)

        rows = [r for r in (score_one(s) for s in hist) if r]
        df = rank_rs(pd.DataFrame(rows)) if rows else pd.DataFrame()
        recs = df.to_dict("records") if not df.empty else []
        scores = {r["symbol"]: r.get("total_score") for r in recs}
        engine.process_exits(account, _d(day), _bars_on(hist, day), scores)
        closes = _closes_on(hist, day)
        engine.process_entries(account, _d(day), engine.pick_candidates(recs, account), closes)
        engine.record_equity(account, _d(day), closes, float(bench.loc[day, "Close"]))
        if progress_cb:
            progress_cb(i, len(sessions), f"Trading {_d(day)}")
    return account
