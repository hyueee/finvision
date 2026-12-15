"""
Short Squeeze Setup Evidence Model.

A short squeeze occurs when short sellers are forced to buy back
shares to cover losses, amplifying upward price moves.

Required conditions:
  1. High short interest (>10% of float) — lots of sellers to cover
  2. High days-to-cover (>3) — would take days to close all shorts
  3. Stock price rising (Stage 2 / positive RS) — shorts losing money
  4. Volume surge — catalyst event forcing short covering
  5. Low float preferred — fewer shares = bigger impact per buyer

Scoring (0-100):
  Short Float %     30pts — main fuel
  Days to Cover     20pts — urgency / squeeze duration
  RS Rank           20pts — stock already working against shorts
  Volume Ratio      15pts — active catalyst
  Stage             10pts — trend context
  Float Size         5pts — small float amplifies moves
"""
import pandas as pd
import numpy as np
from app.shared.data_sources import get_daily_history, get_short_interest, get_ticker_info
from app.shared.utils import safe_float
from app.shared.stage_analysis import classify_stage


def _norm(val, lo, hi) -> float:
    if hi == lo: return 50.0
    return max(0.0, min(100.0, (val - lo) / (hi - lo) * 100))


def score_squeeze(symbol: str, swing_data: dict = None) -> dict:
    """
    Score short squeeze setup evidence with sector-calibrated thresholds.
    Tech has typical 10% SI → elevated is 18%+.
    Utilities have typical 5% SI → elevated is 8%+.
    """
    """
    Score a single stock for short squeeze setup evidence.
    Accepts optional pre-computed swing_data to avoid re-fetching.
    Returns squeeze dict with score 0-100 and component breakdown.
    """
    # Sector profile for calibrated thresholds
    from app.shared.sector_profiles import get_swing_sector_profile
    sp = get_swing_sector_profile(symbol)

    # Short interest — interpreted relative to sector norms
    si = get_short_interest(symbol)
    short_pct   = safe_float(si.get("short_pct_float", 0))
    days_cover  = safe_float(si.get("short_days_cover", 0))

    # Price/volume data
    df = get_daily_history(symbol, period="60d") if swing_data is None else None
    if swing_data:
        vol_ratio    = safe_float(swing_data.get("volume_ratio", 1.0))
        rs_rank      = safe_float(swing_data.get("rs_rank", 50))
        stage        = swing_data.get("stage", "STAGE_1")
    elif df is not None and not df.empty:
        close = df["Close"]
        vol   = df["Volume"]
        avg_vol = safe_float(vol.rolling(20).mean().iloc[-1])
        vol_ratio = safe_float(vol.iloc[-1]) / avg_vol if avg_vol > 0 else 1.0
        rs_rank   = 50  # unknown without universe context
        stage     = classify_stage(close)
    else:
        return {"error": f"No data for {symbol}"}

    # Float size (from ticker info)
    info = get_ticker_info(symbol)
    float_shares = safe_float(info.get("floatShares") or info.get("sharesOutstanding"), None)
    float_m = float_shares / 1e6 if float_shares and float_shares > 0 else None

    # ── Component Scores (sector-calibrated) ─────────────────────────────────
    # Short float: normalize relative to sector's "high" threshold
    # Biotech: 25%+ = extreme; Utility: 8%+ = extreme
    short_score = _norm(short_pct, 0, sp.si_high_pct)

    # Days to cover: 0 = 0pts, 10+ = 100pts
    dtc_score = _norm(days_cover, 0, 10)

    # RS rank: 1-99 — already 0-100 scale
    rs_score = safe_float(rs_rank)

    # Volume ratio: 1x = 0pts, 3x = 100pts
    vol_score = _norm(vol_ratio, 0.5, 3.5)

    # Stage bonus: Stage 2 = 100, Stage 1 = 50, Stage 3 = 25, Stage 4 = 0
    stage_score_map = {"STAGE_2": 100, "STAGE_1": 50, "STAGE_3": 25, "STAGE_4": 0, "UNKNOWN": 40}
    stage_score = stage_score_map.get(stage, 40)

    # Float: smaller float = higher score (cap at 500M shares)
    float_score = _norm(500 - min(float_m, 500), 0, 500) if float_m is not None else 50.0

    # Weighted composite
    squeeze_score = (
        short_score  * 0.30 +
        dtc_score    * 0.20 +
        rs_score     * 0.20 +
        vol_score    * 0.15 +
        stage_score  * 0.10 +
        float_score  * 0.05
    )
    squeeze_score = round(min(100, squeeze_score), 1)

    # Squeeze label
    if squeeze_score >= 75:
        label = "HIGH SQUEEZE SETUP EVIDENCE"
        color = "#22c55e"
    elif squeeze_score >= 55:
        label = "MODERATE — Watch closely"
        color = "#f59e0b"
    elif squeeze_score >= 35:
        label = "LOW — Some conditions met"
        color = "#40c4ff"
    else:
        label = "UNLIKELY — Poor setup"
        color = "#888888"

    return {
        "symbol":          symbol,
        "squeeze_score":   squeeze_score,
        "squeeze_label":   label,
        "squeeze_color":   color,
        "sector":          sp.label,
        "short_pct_float": round(short_pct, 1),
        "si_elevated_bar": sp.si_elevated_pct,
        "si_high_bar":     sp.si_high_pct,
        "days_to_cover":   round(days_cover, 1),
        "volume_ratio":    round(vol_ratio, 2),
        "rs_rank":         int(rs_rank),
        "stage":           stage,
        "float_m":         round(float_m, 0) if float_m is not None else None,
        "score_type":      "SETUP_EVIDENCE_INDEX",
        # Components
        "c_short":    round(short_score, 1),
        "c_dtc":      round(dtc_score, 1),
        "c_rs":       round(rs_score, 1),
        "c_volume":   round(vol_score, 1),
        "c_stage":    round(stage_score, 1),
        "c_float":    round(float_score, 1),
    }


def scan_squeeze(symbols: list, min_score: float = 40,
                 progress_cb=None) -> pd.DataFrame:
    """
    Scan a list of symbols for short squeeze candidates.
    Returns DataFrame sorted by squeeze_score descending.
    """
    results = []
    for i, sym in enumerate(symbols):
        if progress_cb:
            progress_cb(i, len(symbols), sym)
        try:
            result = score_squeeze(sym)
            if result.get("error"):
                continue
            if result["squeeze_score"] >= min_score:
                results.append(result)
        except Exception:
            pass

    if not results:
        return pd.DataFrame()

    df = pd.DataFrame(results)
    return df.sort_values("squeeze_score", ascending=False).reset_index(drop=True)
