"""
Earnings Calendar + Surprise History.
Shows upcoming earnings dates and historical beat/miss record.
"""
import pandas as pd
from datetime import datetime, timedelta
from app.shared.data_sources import get_ticker_info
from app.shared.events import get_event_info
from app.shared.utils import safe_float
from app.shared.parallel import parallel_map, ttl_cache

try:
    import yfinance as yf
    _YF_AVAILABLE = True
except ImportError:
    _YF_AVAILABLE = False


@ttl_cache(3600)
def get_earnings_surprise_history(symbol: str, quarters: int = 4) -> list[dict]:
    """
    Return last N quarters of EPS beat/miss + revenue beat/miss.
    """
    if not _YF_AVAILABLE:
        return []
    try:
        ticker = yf.Ticker(symbol)
        history = ticker.earnings_history
        if history is None or history.empty:
            return []

        rows = []
        for _, row in history.tail(quarters).iterrows():
            eps_est    = safe_float(row.get("epsEstimate"))
            eps_act    = safe_float(row.get("epsActual"))
            surprise   = safe_float(row.get("epsSurprise"))
            surprise_pct = safe_float(row.get("epsSurprisePct", 0)) * 100

            beat = eps_act > eps_est if eps_est != 0 else None
            rows.append({
                "period":       str(row.get("period", "")),
                "eps_estimate": round(eps_est, 2),
                "eps_actual":   round(eps_act, 2),
                "surprise":     round(surprise, 2),
                "surprise_pct": round(surprise_pct, 1),
                "beat":         beat,
            })
        return rows
    except Exception:
        return []


def get_sector_beat_context(symbol: str, beat_rate: float) -> str:
    """Return sector-calibrated interpretation of a stock's beat rate."""
    from app.shared.sector_profiles import get_swing_sector_profile
    sp = get_swing_sector_profile(symbol)
    sector_typical = sp.eps_beat_rate  # e.g. tech 73%, utilities 58%
    if beat_rate is None:
        return "No history"
    diff = beat_rate - sector_typical
    if diff >= 10:
        return f"Exceptional beater (+{diff:.0f}% above {sp.label} average of {sector_typical:.0f}%)"
    elif diff >= 0:
        return f"Above average for {sp.label} ({sector_typical:.0f}% typical)"
    elif diff >= -10:
        return f"Below {sp.label} average ({sector_typical:.0f}% typical)"
    else:
        return f"Consistently underperforms {sp.label} peers ({sector_typical:.0f}% typical)"


def get_upcoming_earnings(symbols: list, days_ahead: int = 35) -> pd.DataFrame:
    """
    Return upcoming earnings for a list of symbols within next N days.
    """
    def _one(sym):
        try:
            event = get_event_info(sym, soon_days=days_ahead)
            if not event.get("has_upcoming_earnings"):
                return None

            surprise_history = get_earnings_surprise_history(sym, quarters=4)
            beats = sum(1 for s in surprise_history if s.get("beat") is True)
            misses = sum(1 for s in surprise_history if s.get("beat") is False)
            beat_rate = round(beats / (beats + misses) * 100) if (beats + misses) > 0 else None

            # Avg surprise %
            surprise_pcts = [s["surprise_pct"] for s in surprise_history if s["surprise_pct"] != 0]
            avg_surprise = round(sum(surprise_pcts) / len(surprise_pcts), 1) if surprise_pcts else None

            from app.shared.sector_profiles import get_swing_sector_profile
            sp = get_swing_sector_profile(sym)
            beat_context = get_sector_beat_context(sym, beat_rate)

            # Is the average surprise notable for this sector?
            notable = avg_surprise is not None and avg_surprise > sp.eps_notable_pct
            return {
                "symbol":              sym,
                "sector":              sp.label,
                "earnings_date":       event.get("earnings_date", "Unknown"),
                "days_to_earnings":    event.get("days_to_earnings", 99),
                "beat_rate_pct":       beat_rate,
                "sector_typical_beat": sp.eps_beat_rate,
                "beat_context":        beat_context,
                "avg_eps_surprise_pct": avg_surprise,
                "surprise_notable":    notable,
                "beats_last_4":        beats,
                "misses_last_4":       misses,
                "history":             surprise_history,
                "event_tag":           event.get("event_tag", ""),
            }
        except Exception:
            return None

    rows, _report = parallel_map(_one, symbols)

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    return df.sort_values("days_to_earnings").reset_index(drop=True)
