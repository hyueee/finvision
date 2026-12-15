from __future__ import annotations
from datetime import date
from typing import Optional


def safe_float(val, default=None) -> Optional[float]:
    """Safely convert a value to float, returning default on failure."""
    if val is None:
        return default
    try:
        result = float(val)
        if result != result:  # NaN check
            return default
        return result
    except (TypeError, ValueError):
        return default


def safe_str(val, default="") -> str:
    """Safely convert a value to string, returning default on failure."""
    if val is None:
        return default
    try:
        s = str(val).strip()
        return s if s else default
    except Exception:
        return default


def fmt_pct(val, decimals: int = 1) -> str:
    """Format a value as a percentage string with sign. Returns 'N/A' if None."""
    v = safe_float(val)
    if v is None:
        return "N/A"
    sign = "+" if v >= 0 else ""
    return f"{sign}{v:.{decimals}f}%"


def fmt_money(val) -> str:
    """Format a large number as $1.23B, $456M, $12K, or N/A."""
    v = safe_float(val)
    if v is None:
        return "N/A"
    abs_v = abs(v)
    sign = "-" if v < 0 else ""
    if abs_v >= 1_000_000_000:
        return f"{sign}${abs_v / 1_000_000_000:.2f}B"
    elif abs_v >= 1_000_000:
        return f"{sign}${abs_v / 1_000_000:.2f}M"
    elif abs_v >= 1_000:
        return f"{sign}${abs_v / 1_000:.2f}K"
    else:
        return f"{sign}${abs_v:.2f}"


def fmt_num(val, decimals: int = 2) -> str:
    """Format a number to given decimal places. Returns 'N/A' if None."""
    v = safe_float(val)
    if v is None:
        return "N/A"
    return f"{v:.{decimals}f}"


def today_str() -> str:
    """Return today's date as YYYY-MM-DD."""
    return date.today().strftime("%Y-%m-%d")


def clamp(val: float, lo: float, hi: float) -> float:
    """Clamp a float value between lo and hi."""
    return max(lo, min(hi, val))


def na_if_none(val, fmt=None) -> str:
    """Return formatted value or 'Data not available' if None."""
    if val is None:
        return "Data not available"
    if fmt == "pct":
        return fmt_pct(val)
    elif fmt == "money":
        return fmt_money(val)
    elif fmt == "num":
        return fmt_num(val)
    else:
        return safe_str(val, default="Data not available")
