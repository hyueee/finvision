"""
Weinstein / Minervini Stage Analysis.

Stage 1 — Basing: price flat below or around SMA200. Accumulation phase.
Stage 2 — Advancing: price above rising SMA50 > SMA150 > SMA200. BUY ZONE.
Stage 3 — Topping: extended above MAs, MAs flattening. Reduce/exit.
Stage 4 — Declining: below MAs, downtrend. Avoid or short.

Key rule: Only buy Stage 2 stocks. Everything else is a lower-probability trade.
"""
import pandas as pd
import numpy as np
from app.shared.utils import safe_float


STAGE_COLORS = {
    "STAGE_2": "#00e676",   # green — advancing, buy zone
    "STAGE_1": "#40c4ff",   # blue — basing, watch and wait
    "STAGE_3": "#ffab40",   # amber — topping, reduce
    "STAGE_4": "#ef4444",   # red — declining, avoid
    "UNKNOWN": "#888888",
}

STAGE_LABELS = {
    "STAGE_2": "Stage 2 — Advancing [BUY ZONE]",
    "STAGE_1": "Stage 1 — Basing [WAIT]",
    "STAGE_3": "Stage 3 — Topping [REDUCE]",
    "STAGE_4": "Stage 4 — Declining [AVOID]",
    "UNKNOWN": "Unknown",
}

STAGE_DESCRIPTIONS = {
    "STAGE_2": "Price is above rising SMA50 > SMA150 > SMA200. All MAs aligned bullish. This is the optimal buy zone — you have the trend on your side.",
    "STAGE_1": "Price is consolidating around the SMA200 after a Stage 4 decline. The stock is 'basing'. Wait for a confirmed Stage 2 breakout before buying.",
    "STAGE_3": "Price has been advancing for a while and the moving averages are starting to flatten. Distribution phase — smart money is selling. Reduce or exit longs.",
    "STAGE_4": "Price is below declining moving averages. Downtrend. Avoid unless you're shorting. Wait for a full base to form before watching again.",
    "UNKNOWN": "Not enough data to classify.",
}


def classify_stage(close: pd.Series) -> str:
    """
    Classify a stock into Stage 1-4 using daily close prices.
    Requires at least 200 bars for full classification.
    """
    n = len(close)
    if n < 100:
        return "UNKNOWN"

    sma50  = close.rolling(50).mean()  if n >= 50  else pd.Series([np.nan]*n)
    sma150 = close.rolling(150).mean() if n >= 150 else pd.Series([np.nan]*n)
    sma200 = close.rolling(200).mean() if n >= 200 else pd.Series([np.nan]*n)

    last    = safe_float(close.iloc[-1])
    s50     = safe_float(sma50.iloc[-1])   if n >= 50  else None
    s150    = safe_float(sma150.iloc[-1])  if n >= 150 else None
    s200    = safe_float(sma200.iloc[-1])  if n >= 200 else None

    # MA slope: rising if today > 10 bars ago
    def _rising(series, window=10):
        try:
            return series.iloc[-1] > series.iloc[-window]
        except Exception:
            return False

    sma50_rising  = _rising(sma50,  10)
    sma150_rising = _rising(sma150, 10) if n >= 150 else False
    sma200_rising = _rising(sma200, 20) if n >= 200 else False

    above_s50  = s50  is not None and s50  > 0 and last > s50
    above_s150 = s150 is not None and s150 > 0 and last > s150
    above_s200 = s200 is not None and s200 > 0 and last > s200
    below_s50  = s50  is not None and s50  > 0 and last < s50
    below_s150 = s150 is not None and s150 > 0 and last < s150
    below_s200 = s200 is not None and s200 > 0 and last < s200

    mas_aligned_bull = (s50 and s150 and s200 and
                        s50 > 0 and s150 > 0 and s200 > 0 and
                        s50 > s150 > s200)

    # Stage 2: above all MAs, MAs aligned bull, SMA150 rising
    if above_s50 and above_s150 and above_s200 and mas_aligned_bull and sma150_rising:
        return "STAGE_2"

    # Stage 4: below SMA50 and SMA150, both falling
    if below_s50 and below_s150 and (not sma50_rising) and (not sma150_rising):
        return "STAGE_4"

    # Stage 3: above SMAs but MAs topping out (no longer aligned or rising)
    if above_s50 and above_s150:
        if not sma150_rising or (s50 and s150 and s200 and s50 < s150):
            return "STAGE_3"
        return "STAGE_2"  # Still advancing

    # Stage 1: price near SMA200, neither trending nor declining strongly
    return "STAGE_1"


def get_stage_info(stage: str) -> dict:
    return {
        "stage": stage,
        "label": STAGE_LABELS.get(stage, "Unknown"),
        "color": STAGE_COLORS.get(stage, "#888888"),
        "description": STAGE_DESCRIPTIONS.get(stage, ""),
    }
