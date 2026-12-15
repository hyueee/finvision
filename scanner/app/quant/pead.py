"""
Post-Earnings Announcement Drift (PEAD) Scanner.

One of the most persistent market anomalies (Jegadeesh & Titman 1993):
after a strong EPS beat, stocks continue drifting upward 30-60 days.
After a miss, they continue drifting lower.

Strategy:
  1. Find stocks that reported earnings in the last 0-7 days
  2. EPS surprise > +5% (beat) → buy the drift
  3. EPS surprise < -5% (miss) → avoid or short the drift
  4. Track 5/10/20/30 day returns post-earnings

The logic: institutions underreact to earnings surprises initially.
They gradually adjust positions over the following weeks.
"""
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from app.shared.data_sources import get_daily_history, get_ticker_info
from app.shared.utils import safe_float

try:
    import yfinance as yf
    _YF = True
except ImportError:
    _YF = False


def _get_earnings_history(symbol: str) -> list[dict]:
    """Fetch earnings history with beat/miss data."""
    if not _YF:
        return []
    try:
        ticker = yf.Ticker(symbol)
        hist = ticker.earnings_history
        if hist is None or hist.empty:
            return []
        rows = []
        for _, r in hist.iterrows():
            est = safe_float(r.get("epsEstimate"))
            act = safe_float(r.get("epsActual"))
            pct = safe_float(r.get("epsSurprisePct", 0)) * 100
            date_str = str(r.get("period", ""))
            rows.append({
                "period": date_str,
                "eps_estimate": round(est, 2),
                "eps_actual": round(act, 2),
                "surprise_pct": round(pct, 1),
                "beat": act > est if est != 0 else None,
            })
        return rows
    except Exception:
        return []


def scan_pead(symbols: list, lookback_days: int = 14,
              min_surprise_pct: float = 5.0,
              progress_cb=None) -> pd.DataFrame:
    """
    Scan for recent earnings beats and compute post-earnings drift.

    Returns DataFrame with:
      symbol, earnings_date, surprise_pct, days_since,
      drift_5d, drift_10d, drift_20d, signal
    """
    rows = []
    today = datetime.now().date()

    for i, sym in enumerate(symbols):
        if progress_cb:
            progress_cb(i, len(symbols), sym)
        try:
            from app.shared.sector_profiles import get_swing_sector_profile
            sp = get_swing_sector_profile(sym)
            # Use sector-specific surprise threshold: biotech needs 8%+, utilities 2%+
            effective_threshold = max(min_surprise_pct, sp.eps_notable_pct)

            if not _YF:
                continue

            # Get earnings dates from calendar
            ticker = yf.Ticker(sym)
            try:
                cal = ticker.calendar
                if cal is None:
                    continue
                # Next/last earnings
                if isinstance(cal, dict):
                    earn_dates = cal.get("Earnings Date", [])
                else:
                    earn_dates = []
            except Exception:
                earn_dates = []

            # Also check earnings history for recent reports
            history = _get_earnings_history(sym)
            if not history:
                continue

            # Find most recent quarter
            latest = history[-1] if history else None
            if not latest:
                continue

            surprise_pct = latest.get("surprise_pct", 0)
            if abs(surprise_pct) < effective_threshold:
                continue  # Not significant for this sector

            # Fetch price history and compute drift
            df = get_daily_history(sym, period="60d")
            if df.empty or len(df) < 5:
                continue

            close = df["Close"]
            last  = safe_float(close.iloc[-1])

            # Estimate earnings date from last big gap or just use recent history
            # Approximate: count from ~30 days ago for "last quarter"
            earn_idx = min(20, len(close) - 1)  # approx 1 month ago

            earn_price = safe_float(close.iloc[-earn_idx]) if len(close) > earn_idx else last
            if earn_price <= 0:
                continue

            def _drift(n):
                idx = max(0, len(close) - n)
                base = safe_float(close.iloc[-earn_idx]) if len(close) > earn_idx else earn_price
                curr = safe_float(close.iloc[idx])
                return round((curr / base - 1) * 100, 2) if base > 0 else 0

            drift_5  = _drift(5)
            drift_10 = _drift(10)
            drift_20 = _drift(earn_idx)  # since approx earnings date

            # Signal
            if surprise_pct > min_surprise_pct:
                direction = "BEAT"
                signal = "LONG DRIFT — buy momentum post-beat"
            elif surprise_pct < -min_surprise_pct:
                direction = "MISS"
                signal = "AVOID / SHORT — negative drift expected"
            else:
                continue

            rows.append({
                "Symbol":           sym,
                "Sector":           sp.label,
                "Direction":        direction,
                "Surprise %":       round(surprise_pct, 1),
                "Sector Threshold": round(sp.eps_notable_pct, 1),
                "Sector Avg Drift": sp.pead_drift_avg,
                "EPS Est":          latest.get("eps_estimate", 0),
                "EPS Actual":       latest.get("eps_actual", 0),
                "Days Since":       earn_idx,
                "Drift 5D %":       drift_5,
                "Drift 10D %":      drift_10,
                "Drift 20D+ %":     drift_20,
                "Current Price":    round(last, 2),
                "Signal":           signal,
                "Beat History":     f"{sum(1 for h in history if h.get('beat'))} beats / {sum(1 for h in history if h.get('beat') is False)} misses (last {len(history)}Q)",
            })

        except Exception:
            pass

    if not rows:
        return pd.DataFrame()

    df_out = pd.DataFrame(rows)
    df_out["abs_surprise"] = df_out["Surprise %"].abs()
    return df_out.sort_values("abs_surprise", ascending=False).drop("abs_surprise", axis=1).reset_index(drop=True)
