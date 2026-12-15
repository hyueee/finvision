from app.options.config import SCORE_WEIGHTS, IDEAL_DTE_LOW, IDEAL_DTE_HIGH, HIGH_IV_THRESHOLD, LOW_IV_THRESHOLD
from app.options.models import (
    BUCKET_HIGH_IV_SELL, BUCKET_LOW_IV_BUY,
    QUALITY_A, QUALITY_B, QUALITY_C, QUALITY_D, QUALITY_THRESHOLDS,
)


def score_iv(iv: float, bucket: str) -> float:
    if bucket == BUCKET_HIGH_IV_SELL:
        return min(iv / 0.80, 1.0) * 100
    if bucket == BUCKET_LOW_IV_BUY:
        if iv <= 0:
            return 0.0
        return max(0.0, (LOW_IV_THRESHOLD - iv) / LOW_IV_THRESHOLD) * 100
    return 50.0


def score_liquidity(volume: float, open_interest: float) -> float:
    vol_s = min(volume / 500.0, 1.0) * 50
    oi_s = min(open_interest / 2000.0, 1.0) * 50
    return vol_s + oi_s


def score_spread(spread_pct: float) -> float:
    return max(0.0, 1.0 - spread_pct / 0.10) * 100


def score_dte(dte: int) -> float:
    # Ideal window: IDEAL_DTE_LOW (14) to IDEAL_DTE_HIGH (35) → full score
    # Below 14: linear decay to 0 at DTE=0 (too little time)
    # Above 35: gradual decay — 45d still gets ~65, 60d gets ~35, 90d gets ~0
    # Previous formula used (45 - 35) = 10 as denominator, collapsing score to 0 at DTE=45.
    # Fixed: extend the decay range to 90 days.
    if IDEAL_DTE_LOW <= dte <= IDEAL_DTE_HIGH:
        return 100.0
    if dte < IDEAL_DTE_LOW:
        return max(0.0, dte / IDEAL_DTE_LOW) * 100
    # Decay from 100 at DTE=35 to 0 at DTE=90 (55-day decay range)
    return max(0.0, 1.0 - (dte - IDEAL_DTE_HIGH) / (90 - IDEAL_DTE_HIGH)) * 100


def score_moneyness(moneyness_pct: float) -> float:
    return max(0.0, 1.0 - moneyness_pct / 0.07) * 100


def score_event(has_earnings: bool, bucket: str, days_to_earnings=None) -> float:
    if not has_earnings:
        return 30.0
    d = days_to_earnings if days_to_earnings is not None else 30
    if bucket == BUCKET_HIGH_IV_SELL:
        if d <= 7:
            return 100.0
        if d <= 21:
            return 85.0
        return 60.0
    if bucket == BUCKET_LOW_IV_BUY:
        if d <= 5:
            return 35.0   # too close — IV crush kills buyer
        if d <= 21:
            return 70.0
        return 50.0
    return 40.0


def compute_total_score(iv_s, liq_s, spread_s, dte_s, mono_s, event_s) -> float:
    w = SCORE_WEIGHTS
    raw = (
        iv_s * w["iv"] +
        liq_s * w["liquidity"] +
        spread_s * w["spread"] +
        dte_s * w["dte"] +
        mono_s * w["moneyness"] +
        event_s * w["event"]
    )
    return round(min(raw, 100.0), 2)


def classify_quality(total_score: float) -> str:
    if total_score >= QUALITY_THRESHOLDS[QUALITY_A]:
        return QUALITY_A
    if total_score >= QUALITY_THRESHOLDS[QUALITY_B]:
        return QUALITY_B
    if total_score >= QUALITY_THRESHOLDS[QUALITY_C]:
        return QUALITY_C
    return QUALITY_D
