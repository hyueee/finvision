from app.intraday.config import MODE_WEIGHTS
from app.shared.utils import safe_float, normalize_score, signal_quality_label


def compute_scores(data: dict, mode: str) -> dict:
    weights = MODE_WEIGHTS.get(mode, MODE_WEIGHTS["balanced_mode"])

    gap = safe_float(data.get("gap_pct")) or 0.0
    ret = safe_float(data.get("daily_return_pct"))
    rsi = safe_float(data.get("rsi_14", 50))
    # Gap is directional: positive gap up boosts score, gap down reduces it.
    # We score gap on -5% to +5% range (negative gaps score low, positive score high).
    ms = (normalize_score(gap, -5, 5) * 0.3
          + normalize_score(ret, -2, 5) * 0.4
          + normalize_score(rsi, 40, 80) * 0.3)

    rv = safe_float(data.get("relative_volume", 1.0))
    vs = normalize_score(rv, 0.5, 4.0)

    vwap_d = abs(safe_float(data.get("pct_from_vwap")))
    hi_d = abs(safe_float(data.get("pct_from_day_high")))
    lp = safe_float(data.get("last_price"))
    hi = safe_float(data.get("intraday_high"))
    lo = safe_float(data.get("intraday_low"))
    range_s = normalize_score((lp - lo) / (hi - lo) * 100, 0, 100) if (hi > lo > 0) else 50.0
    iss = (normalize_score(-vwap_d, -5, 0) * 0.35
           + normalize_score(-hi_d, -5, 0) * 0.35
           + range_s * 0.30)

    s20 = safe_float(data.get("sma_20"))
    s50 = safe_float(data.get("sma_50"))
    ts = 50.0 + (25.0 if s20 > 0 and lp > s20 else 0) + (25.0 if s50 > 0 and lp > s50 else 0)
    ts = min(ts, 100.0)

    ema_d = abs(safe_float(data.get("pct_from_ema9")))
    es = (normalize_score(-vwap_d, -5, 0) * 0.4
          + normalize_score(-ema_d, -5, 0) * 0.3
          + normalize_score(-hi_d, -8, 0) * 0.3)

    # Event safety: higher means the setup is less exposed to a near binary event.
    evs = 70.0
    if data.get("has_upcoming_earnings"):
        d = safe_float(data.get("days_to_earnings", 7))
        evs = normalize_score(d, 0, 7)

    w_total = sum(weights.values()) or 100
    total = (ms * weights["momentum_score"] + vs * weights["volume_score"]
             + iss * weights["intraday_structure_score"] + ts * weights["trend_score"]
             + es * weights["execution_score"] + evs * weights["event_score"]) / w_total
    total = round(min(max(total, 0), 100), 1)

    return {"momentum_score": round(ms, 1), "volume_score": round(vs, 1),
            "intraday_structure_score": round(iss, 1), "trend_score": round(ts, 1),
            "execution_score": round(es, 1), "event_score": round(evs, 1),
            "total_score": total, "signal_quality": signal_quality_label(total)}
