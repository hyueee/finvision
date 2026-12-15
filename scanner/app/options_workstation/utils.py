"""
utils.py — Shared helper functions for the Options Research Workstation.
"""
from datetime import date


def safe_float(val, default=None):
    """Convert val to float safely. Returns default on failure."""
    try:
        if val is None:
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


def safe_str(val, default=""):
    """Convert val to str safely. Returns default on failure."""
    try:
        if val is None:
            return default
        return str(val)
    except Exception:
        return default


def fmt_pct(val, decimals=1) -> str:
    """Format a float as a percentage string, e.g. 0.123 -> '+12.3%'. Returns 'N/A' if None."""
    v = safe_float(val)
    if v is None:
        return "N/A"
    sign = "+" if v >= 0 else ""
    return f"{sign}{v * 100:.{decimals}f}%"


def fmt_money(val) -> str:
    """Format a large number as a human-readable dollar string, e.g. 1_500_000_000 -> '$1.50B'."""
    v = safe_float(val)
    if v is None:
        return "N/A"
    abs_v = abs(v)
    sign = "-" if v < 0 else ""
    if abs_v >= 1_000_000_000:
        return f"{sign}${abs_v / 1_000_000_000:.2f}B"
    if abs_v >= 1_000_000:
        return f"{sign}${abs_v / 1_000_000:.2f}M"
    if abs_v >= 1_000:
        return f"{sign}${abs_v / 1_000:.2f}K"
    return f"{sign}${abs_v:.2f}"


def fmt_num(val, decimals=2) -> str:
    """Format a float to a fixed number of decimal places. Returns 'N/A' if None."""
    v = safe_float(val)
    if v is None:
        return "N/A"
    return f"{v:.{decimals}f}"


def today_str() -> str:
    """Return today's date as a YYYY-MM-DD string."""
    return date.today().strftime("%Y-%m-%d")


def clamp(val, lo, hi) -> float:
    """Clamp val between lo and hi."""
    v = safe_float(val, lo)
    return max(lo, min(hi, v))
