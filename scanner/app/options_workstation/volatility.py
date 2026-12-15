"""
volatility.py — IV scoring, labeling, and expected-move calculations.

No trade instructions. All output uses research-oriented language.
"""
import math

from .config import IV_HIGH, IV_LOW, IV_NORMAL_LOW, IV_NORMAL_HIGH
from .utils import safe_float, clamp


def score_iv(avg_iv: float | None, scanner_bucket: str = "DEFAULT") -> float:
    """
    Score implied volatility based on the scanner's strategic bucket.

    Parameters
    ----------
    avg_iv         : average implied volatility as a decimal (e.g. 0.35 = 35%)
    scanner_bucket : "HIGH_IV_SELL", "LOW_IV_BUY", or any other string for neutral scoring

    Returns
    -------
    float 0-100
    """
    if avg_iv is None:
        return 40.0  # neutral/unknown

    iv = safe_float(avg_iv, 0.0)

    if scanner_bucket == "HIGH_IV_SELL":
        # Reward higher IV — good for premium selling strategies
        if iv > IV_HIGH:            # > 50%
            return 100.0
        elif iv > IV_NORMAL_HIGH:   # > 45%
            return 70.0
        elif iv > IV_NORMAL_LOW:    # > 25%
            return 45.0
        elif iv > IV_LOW:           # > 20%
            return 25.0
        else:
            return 10.0

    elif scanner_bucket == "LOW_IV_BUY":
        # Reward lower IV — cheaper premium for debit strategies
        if iv < IV_LOW:             # < 20%
            return 100.0
        elif iv < IV_NORMAL_LOW:    # < 25%
            return 70.0
        elif iv < IV_NORMAL_HIGH:   # < 45%
            return 45.0
        elif iv < IV_HIGH:          # < 50%
            return 25.0
        else:
            return 10.0

    else:
        # Neutral / default: moderate IV is fine (30-60 range)
        if IV_NORMAL_LOW <= iv <= IV_NORMAL_HIGH:
            return 60.0
        elif IV_LOW <= iv < IV_NORMAL_LOW:
            return 50.0
        elif IV_NORMAL_HIGH < iv <= IV_HIGH:
            return 45.0
        elif iv > IV_HIGH:
            return 30.0
        else:
            return 35.0


def get_iv_label(avg_iv: float | None) -> str:
    """
    Return a human-readable IV label.

    Returns "HIGH (>50%)", "NORMAL (25-50%)", "LOW (<25%)", or "UNKNOWN".
    """
    if avg_iv is None:
        return "UNKNOWN"

    iv = safe_float(avg_iv)
    if iv is None:
        return "UNKNOWN"

    if iv > IV_HIGH:
        return "HIGH (>50%)"
    elif iv >= IV_NORMAL_LOW:
        return "NORMAL (25-50%)"
    else:
        return "LOW (<25%)"


def get_expected_move(
    current_price: float,
    atm_iv: float | None,
    dte: int | None,
) -> str | None:
    """
    Estimate the market-implied expected move for a given DTE.

    Formula: expected_move_pct = atm_iv * sqrt(dte / 365)
    This represents approximately one standard deviation move.

    Returns a formatted string like "±8.5% (±$14.20)", or None if any input is missing.
    """
    price = safe_float(current_price)
    iv = safe_float(atm_iv)
    d = safe_float(dte)

    if price is None or iv is None or d is None:
        return None
    if price <= 0 or iv <= 0 or d <= 0:
        return None

    try:
        em_pct = iv * math.sqrt(d / 365.0)
        em_dollar = price * em_pct
        return f"±{em_pct * 100:.1f}% (±${em_dollar:.2f})"
    except Exception:
        return None


def get_iv_environment_note(avg_iv: float | None, vix_level: float | None) -> str:
    """
    Return one plain-English sentence about the current IV/premium environment.

    No buy or sell instructions.
    """
    iv = safe_float(avg_iv)
    vix = safe_float(vix_level)

    iv_label = get_iv_label(iv)

    if iv is None and vix is None:
        return (
            "Volatility data is unavailable for this ticker. "
            "Consider checking a paid data source such as Polygon or Tradier for accurate IV."
        )

    if iv is not None and iv > IV_HIGH:
        base = (
            "Options premium appears elevated — implied volatility is above 50%. "
            "Premium-selling strategies may collect more credit in this environment, "
            "but the elevated risk that drove IV higher should not be ignored."
        )
    elif iv is not None and iv < IV_LOW:
        base = (
            "Options premium appears cheap — implied volatility is below 20%. "
            "Debit strategies and long premium setups may cost less than usual to enter, "
            "though a catalyst is still needed for them to pay off."
        )
    elif iv is not None and IV_NORMAL_LOW <= iv <= IV_NORMAL_HIGH:
        base = (
            f"Options premium is in a normal range (IV: {iv * 100:.0f}%). "
            "Neither unusually expensive nor cheap — most strategy types are feasible to study."
        )
    else:
        base = (
            f"Implied volatility is at a moderate level ({iv * 100:.0f}% if available). "
            "Review the specific strikes and expirations before drawing conclusions."
        )

    # Append VIX context if available
    if vix is not None:
        vix_str = f"{vix:.1f}"
        if vix > 35:
            base += f" The broad market VIX is very high at {vix_str}, which signals systemic stress — risk is elevated."
        elif vix > 28:
            base += f" The broad market VIX is elevated at {vix_str}, suggesting wider market caution."
        elif vix < 15:
            base += f" The broad market VIX is low at {vix_str}, signalling a relatively calm environment."

    return base
