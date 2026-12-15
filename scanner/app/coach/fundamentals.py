from __future__ import annotations
from .utils import safe_float, safe_str


# Fields that may be stored as decimals (e.g., 0.25) but should be percentages (25.0)
_PCT_FIELDS = [
    "gross_margin",
    "operating_margin",
    "profit_margin",
    "roe",
    "roa",
    "revenue_growth",
    "earnings_growth",
    "dividend_yield",
    "payout_ratio",
]


def _normalise_pct(val) -> float | None:
    """
    If a percentage-type value is stored as a decimal (< 5 in absolute terms),
    multiply by 100 to get the real percentage.
    E.g., 0.25 -> 25.0, but 35.0 stays as 35.0.
    """
    v = safe_float(val)
    if v is None:
        return None
    if abs(v) < 5:
        return v * 100
    return v


def extract_fundamentals(raw: dict) -> dict:
    """
    Normalise percentage fields and extract key fundamental metrics from raw data.
    Returns a dict ready to merge back into the main data dict.
    """
    result: dict = {}

    # Normalise percentage fields
    for field in _PCT_FIELDS:
        result[field] = _normalise_pct(raw.get(field))

    # Company identity
    result["company_name"] = (
        safe_str(raw.get("long_name"), default="")
        or safe_str(raw.get("ticker"), default="UNKNOWN")
    )

    # Revenue kept as large number
    result["revenue"] = safe_float(raw.get("total_revenue"))

    return result


def business_health_label(data: dict) -> str:
    """
    Classify overall business health based on profit margin, revenue growth,
    and free cash flow.

    Returns one of: 'Strong', 'Good', 'Moderate', 'Weak', 'Unclear'
    """
    pm = safe_float(data.get("profit_margin"))
    rg = safe_float(data.get("revenue_growth"))
    fcf = safe_float(data.get("free_cash_flow"))

    if pm is None and rg is None and fcf is None:
        return "Unclear"

    score = 0

    # Profit margin scoring
    if pm is not None:
        if pm > 20:
            score += 3
        elif pm > 10:
            score += 2
        elif pm > 0:
            score += 1
        else:
            score -= 1

    # Revenue growth scoring
    if rg is not None:
        if rg > 20:
            score += 3
        elif rg > 10:
            score += 2
        elif rg > 0:
            score += 1
        else:
            score -= 1

    # Free cash flow scoring
    if fcf is not None:
        if fcf > 0:
            score += 2
        else:
            score -= 1

    if score >= 6:
        return "Strong"
    elif score >= 4:
        return "Good"
    elif score >= 2:
        return "Moderate"
    elif score >= 0:
        return "Weak"
    else:
        return "Weak"
