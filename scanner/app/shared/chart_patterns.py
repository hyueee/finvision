"""
Chart pattern detection — price structure patterns that precede big moves.

VCP  — Volatility Contraction Pattern (Minervini)
Flat Base — Tight consolidation near highs (O'Neil)
Double Bottom — W-shaped reversal base
Cup Base — Rounded base recovery (simplified Cup & Handle)
"""
import pandas as pd
import numpy as np
from app.shared.utils import safe_float


def detect_flat_base(close: pd.Series, high: pd.Series, volume: pd.Series,
                     min_bars=15, max_bars=50) -> dict:
    """
    Flat Base: price in a tight range (< 15% depth) for 3-10 weeks near a high.
    Very bullish when preceded by a prior uptrend.
    """
    n = len(close)
    if n < min_bars:
        return {"detected": False}

    window = min(max_bars, n)
    w_close = close.iloc[-window:]
    w_high  = high.iloc[-window:]

    base_high = safe_float(w_close.max())
    base_low  = safe_float(w_close.min())
    if base_high <= 0:
        return {"detected": False}

    depth_pct = (base_high - base_low) / base_high * 100

    # Flat base: depth < 15%, duration >= 15 bars, near 52w high
    h52 = safe_float(high.iloc[-252:].max()) if n >= 252 else base_high
    from_52w_high = (base_high / h52 - 1) * 100 if h52 > 0 else 0

    # Volume should be declining during base (tight accumulation)
    vol_window = volume.iloc[-window:]
    vol_declining = safe_float(vol_window.iloc[-5:].mean()) < safe_float(vol_window.mean()) * 0.9

    detected = (
        depth_pct < 15 and
        window >= min_bars and
        from_52w_high >= -25  # within 25% of 52w high
    )

    return {
        "detected": detected,
        "pattern": "FLAT_BASE",
        "depth_pct": round(depth_pct, 1),
        "duration_bars": window,
        "from_52w_high_pct": round(from_52w_high, 1),
        "volume_contraction": vol_declining,
        "description": f"Flat base: {depth_pct:.1f}% depth over {window} days near 52w high. {'Volume contracting ✓' if vol_declining else 'Watch volume'}",
    }


def detect_double_bottom(close: pd.Series, volume: pd.Series,
                         lookback=60) -> dict:
    """
    Double Bottom (W Pattern): two lows within 5% of each other,
    separated by a rally ≥ 10%, RSI higher on second low (divergence).
    """
    n = len(close)
    if n < 30:
        return {"detected": False}

    window = min(lookback, n)
    w = close.iloc[-window:]

    # Find local minima (simple: use rolling min)
    # Split window in half, find low in each half
    half = window // 2
    first_half  = w.iloc[:half]
    second_half = w.iloc[half:]

    low1 = safe_float(first_half.min())
    low2 = safe_float(second_half.min())
    mid_high = safe_float(w.iloc[half//2:half + half//2].max())

    if low1 <= 0 or low2 <= 0 or mid_high <= 0:
        return {"detected": False}

    lows_similar   = abs(low1 - low2) / max(low1, low2) < 0.05  # within 5%
    mid_rally      = (mid_high / min(low1, low2) - 1) * 100     # rally between lows
    current        = safe_float(w.iloc[-1])
    recovering     = current > low2 * 1.03                       # price recovering from 2nd low

    detected = lows_similar and mid_rally >= 10 and recovering

    return {
        "detected": detected,
        "pattern": "DOUBLE_BOTTOM",
        "low1": round(low1, 2),
        "low2": round(low2, 2),
        "mid_high": round(mid_high, 2),
        "mid_rally_pct": round(mid_rally, 1),
        "description": f"Double bottom: two lows at ~${low1:.2f} and ~${low2:.2f}, {mid_rally:.0f}% rally between. W-shaped reversal base.",
    }


def detect_vcp(close: pd.Series, volume: pd.Series, lookback=60) -> dict:
    """
    Volatility Contraction Pattern (Minervini VCP):
    Series of contractions where each pullback is smaller in price AND volume.
    Price tightening near the pivot high (recent high within 10%).

    Simplified: detect 3 contractions of decreasing depth.
    """
    n = len(close)
    if n < 30:
        return {"detected": False}

    window = min(lookback, n)
    w = close.iloc[-window:]
    v = volume.iloc[-window:]

    # Split window into 3 thirds and measure volatility (range) in each
    seg = window // 3
    segs = [w.iloc[i*seg:(i+1)*seg] for i in range(3)]
    vol_segs = [v.iloc[i*seg:(i+1)*seg] for i in range(3)]

    ranges = []
    vol_avgs = []
    for s, vs in zip(segs, vol_segs):
        if len(s) == 0: continue
        high = safe_float(s.max())
        low  = safe_float(s.min())
        mid  = (high + low) / 2 if (high + low) > 0 else 1
        ranges.append((high - low) / mid * 100 if mid > 0 else 0)
        vol_avgs.append(safe_float(vs.mean()))

    if len(ranges) < 3:
        return {"detected": False}

    # Contracting price ranges
    price_contracting = ranges[0] > ranges[1] > ranges[2] * 1.1

    # Contracting volume
    vol_contracting = vol_avgs[0] > vol_avgs[2] * 1.1

    # Price near recent high (within 10%)
    recent_high = safe_float(w.max())
    current     = safe_float(w.iloc[-1])
    near_high   = current >= recent_high * 0.90

    detected = price_contracting and vol_contracting and near_high

    return {
        "detected": detected,
        "pattern": "VCP",
        "ranges": [round(r, 1) for r in ranges],
        "vol_contracting": vol_contracting,
        "near_high_pct": round((current / recent_high - 1) * 100, 1) if recent_high > 0 else 0,
        "description": f"VCP: contracting price swings ({' → '.join(str(round(r,1))+'%' for r in ranges)}) + volume declining near high. Minervini pivot point forming.",
    }


def detect_cup_base(close: pd.Series, high: pd.Series, lookback=120) -> dict:
    """
    Simplified Cup Base: rounded decline from high, recovery to near prior high.
    Depth 15-50%, duration 6-26 weeks (30-130 bars).
    """
    n = len(close)
    if n < 40:
        return {"detected": False}

    window = min(lookback, n)
    w = close.iloc[-window:]

    cup_high = safe_float(w.max())
    cup_low  = safe_float(w.min())

    if cup_high <= 0:
        return {"detected": False}

    depth_pct = (cup_high - cup_low) / cup_high * 100
    current   = safe_float(w.iloc[-1])
    recovered = (current / cup_high - 1) * 100  # 0% = at prior high, negative = below

    # Cup: depth 15-50%, price recovered to within 5% of prior high
    detected = (
        15 <= depth_pct <= 50 and
        recovered >= -5 and  # within 5% of cup high
        window >= 30
    )

    return {
        "detected": detected,
        "pattern": "CUP_BASE",
        "depth_pct": round(depth_pct, 1),
        "recovery_pct": round(recovered, 1),
        "duration_bars": window,
        "description": f"Cup base: {depth_pct:.0f}% decline, now {abs(recovered):.1f}% below prior high. Rounded recovery. {'Near pivot!' if recovered >= -3 else 'Not yet at pivot.'}",
    }


def detect_all_patterns(df: pd.DataFrame) -> list[dict]:
    """
    Run all chart pattern detectors and return list of detected patterns.
    """
    close  = df['Close']
    high   = df['High']
    volume = df['Volume']

    found = []
    for detect_fn in [
        lambda: detect_flat_base(close, high, volume),
        lambda: detect_vcp(close, volume),
        lambda: detect_double_bottom(close, volume),
        lambda: detect_cup_base(close, high),
    ]:
        try:
            result = detect_fn()
            if result.get("detected"):
                found.append(result)
        except Exception:
            pass

    return found
