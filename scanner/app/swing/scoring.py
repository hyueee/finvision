from app.swing.config import MODE_WEIGHTS
from app.shared.utils import safe_float, normalize_score, signal_quality_label
from app.shared.sector_profiles import get_swing_sector_profile


def _score_trend(data, lc, s20, s50, s200):
    ts = 0.0
    if s20  > 0 and lc > s20:  ts += 25
    if s50  > 0 and lc > s50:  ts += 25
    if s200 > 0 and lc > s200: ts += 25
    if s50  > 0 and s200 > 0 and s50 > s200: ts += 25

    adx = safe_float(data.get("adx_14"))
    pdi = safe_float(data.get("plus_di"))
    mdi = safe_float(data.get("minus_di"))
    if adx > 0:
        if adx > 40 and pdi > mdi:   ts += 10
        elif adx > 25 and pdi > mdi: ts += 5
        elif adx > 25 and mdi > pdi: ts -= 5
        elif adx < 15:               ts -= 10
    return round(min(max(ts, 0.0), 100.0), 1)


def _score_momentum(data, sp):
    r20  = safe_float(data.get("return_20d_pct"))
    r60  = safe_float(data.get("return_60d_pct"))
    rsi  = safe_float(data.get("rsi_14", 50))
    hist = safe_float(data.get("macd_histogram"))

    r20_s = normalize_score(r20, -15, 30)
    r60_s = normalize_score(r60, -20, 50)
    # Sector-specific RSI normalization: utilities top at 65, tech at 78
    rsi_s = normalize_score(rsi, sp.rsi_norm_lo, sp.rsi_norm_hi)

    if data.get("macd_bullish_cross"):   macd_s = 85.0
    elif data.get("macd_bearish_cross"): macd_s = 20.0
    elif hist > 0:                       macd_s = 65.0
    elif hist < 0:                       macd_s = 35.0
    else:                                macd_s = 50.0

    return round(r20_s * 0.32 + r60_s * 0.24 + rsi_s * 0.24 + macd_s * 0.20, 1)


def _score_volume(data, sp):
    vr = safe_float(data.get("volume_ratio", 1.0))
    # Sector-specific upper bar: tech needs 1.8× to be notable, utilities only 1.3×
    return round(normalize_score(vr, 0.3, sp.vol_ratio_bar * 2.0), 1)


def _score_structure(data, lc, s50_pct, s200_pct, rsi, mode, sp):
    h20      = safe_float(data.get("pct_from_20d_high"))
    h52      = safe_float(data.get("pct_from_52w_high"))
    bb_pct_b = safe_float(data.get("bb_pct_b",  0.5))
    bb_width = safe_float(data.get("bb_width_pct", 10.0))

    # BB squeeze uses sector-specific "tight" threshold
    squeeze_s = normalize_score(bb_width, sp.squeeze_tight * 0.5, sp.squeeze_tight * 4, invert=True)

    if mode == "breakout_mode":
        near_high_s = normalize_score(-abs(h20), -10, 0)
        near_52h_s  = normalize_score(-abs(h52), -15, 0)
        sma50_s     = normalize_score(s50_pct, -20, 30)
        bb_pos_s    = normalize_score(bb_pct_b, 0.4, 1.2)
        return round(near_high_s * 0.40 + near_52h_s * 0.25 + sma50_s * 0.15 + bb_pos_s * 0.10 + squeeze_s * 0.10, 1)

    elif mode in ("swing_mode", "balanced_mode"):
        pullback_s  = normalize_score(-abs(h20), -15, 0)
        above_s50   = 75.0 if s50_pct > 0 else 35.0
        sma200_s    = normalize_score(s200_pct, -20, 50)
        bb_entry_s  = normalize_score(1.0 - abs(bb_pct_b - 0.35), 0, 1)
        return round(pullback_s * 0.35 + above_s50 * 0.30 + sma200_s * 0.20 + bb_entry_s * 0.10 + squeeze_s * 0.05, 1)

    elif mode == "reversal_mode":
        # Reversal quality improves when price is stabilising close to its 52-week low.
        from_low = safe_float(data.get("pct_from_52w_low"))
        from_low_s = normalize_score(from_low, 0, 35, invert=True)
        rsi_rec    = normalize_score(rsi, 20, 60)
        bb_rev_s   = normalize_score(1.0 - bb_pct_b, 0, 1)
        return round(from_low_s * 0.40 + rsi_rec * 0.40 + bb_rev_s * 0.20, 1)

    else:
        near_h     = normalize_score(-abs(h20), -10, 0)
        above_s200 = 70.0 if s200_pct > 0 else 30.0
        bb_bal_s   = normalize_score(bb_pct_b, 0.2, 0.8)
        return round(near_h * 0.35 + above_s200 * 0.25 + normalize_score(rsi, 35, 75) * 0.25 + bb_bal_s * 0.10 + squeeze_s * 0.05, 1)


def _score_risk_reward(data, lc, atr, rsi, mode, sp):
    l20      = safe_float(data.get("pct_from_20d_low"))
    l52      = safe_float(data.get("pct_from_52w_low"))
    bb_width = safe_float(data.get("bb_width_pct", 10.0))

    if mode == "reversal_mode":
        low_prox = normalize_score(-l52, -5, 0)
        rsi_s    = normalize_score(rsi, sp.rsi_os, (sp.rsi_ob + sp.rsi_os) / 2)
        return round(low_prox * 0.5 + rsi_s * 0.5, 1)

    # Sector-specific ATR ceiling: biotech 10% normal, utilities 2.5% max
    atr_pct  = atr / lc * 100 if atr > 0 and lc > 0 else 0
    atr_s    = normalize_score(atr_pct, 0, sp.atr_risk_hi, invert=True)
    # Closer to recent support means a tighter invalidation level and better R/R.
    l20_s    = normalize_score(l20, 0, 20, invert=True)
    # BB squeeze = tighter R/R; sector-specific tightness bar
    squeeze_s = normalize_score(bb_width, sp.squeeze_tight * 0.5, sp.squeeze_tight * 4, invert=True)

    return round(atr_s * 0.40 + l20_s * 0.40 + squeeze_s * 0.20, 1)


def compute_scores(data: dict, mode: str) -> dict:
    weights = MODE_WEIGHTS.get(mode, MODE_WEIGHTS["balanced_mode"])

    lc       = safe_float(data.get("latest_close"))
    s20      = safe_float(data.get("sma_20"))
    s50      = safe_float(data.get("sma_50"))
    s200     = safe_float(data.get("sma_200"))
    rsi      = safe_float(data.get("rsi_14", 50))
    atr      = safe_float(data.get("atr_14"))
    s50_pct  = safe_float(data.get("pct_vs_sma50"))
    s200_pct = safe_float(data.get("pct_vs_sma200"))

    # Sector-aware profile — adjusts RSI, volume, ATR, BB thresholds
    symbol = data.get("symbol", "")
    sp = get_swing_sector_profile(symbol)
    data["sector_key"]   = sp.label  # store for display
    data["sector_label"] = sp.label

    ts  = _score_trend(data, lc, s20, s50, s200)
    ms  = _score_momentum(data, sp)
    vs  = _score_volume(data, sp)
    ss  = _score_structure(data, lc, s50_pct, s200_pct, rsi, mode, sp)
    rrs = _score_risk_reward(data, lc, atr, rsi, mode, sp)

    # Event score: earnings binary risk is dangerous for swing trades
    evs = 65.0
    if data.get("has_upcoming_earnings"):
        d = safe_float(data.get("days_to_earnings", 30))
        if d <= 1:    evs = 10.0
        elif d <= 3:  evs = 20.0
        elif d <= 7:  evs = 35.0
        elif d <= 14: evs = 50.0
        else:         evs = 60.0

    w_total = sum(weights.values()) or 100
    total = (ts * weights["trend_score"] + ms * weights["momentum_score"]
             + vs * weights["volume_score"] + ss * weights["structure_score"]
             + rrs * weights["risk_reward_score"] + evs * weights["event_score"]) / w_total
    total = round(min(max(total, 0), 100), 1)

    return {
        "trend_score": ts, "momentum_score": ms, "volume_score": vs,
        "structure_score": ss, "risk_reward_score": rrs, "event_score": evs,
        "total_score": total, "signal_quality": signal_quality_label(total),
        "sector_label": sp.label,
    }
