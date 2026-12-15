from typing import Optional, List
from datetime import date


def safe_float(val, default=None) -> Optional[float]:
    """Convert val to float safely; return default on failure."""
    if val is None:
        return default
    try:
        result = float(val)
        import math
        if math.isnan(result) or math.isinf(result):
            return default
        return result
    except (TypeError, ValueError):
        return default


def safe_str(val, default: str = "") -> str:
    """Convert val to str safely; return default if None or empty."""
    if val is None:
        return default
    try:
        s = str(val).strip()
        return s if s else default
    except Exception:
        return default


def fmt_pct(val, decimals: int = 1) -> str:
    """Format a float as a percentage string e.g. 12.3%"""
    v = safe_float(val)
    if v is None:
        return "N/A"
    return f"{v:.{decimals}f}%"


def fmt_money(val) -> str:
    """
    Format a number as a human-readable money string.
    Examples: $1.23B, $456M, $12K, N/A
    """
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


def fmt_num(val, decimals: int = 2) -> str:
    """Format a number with fixed decimal places."""
    v = safe_float(val)
    if v is None:
        return "N/A"
    return f"{v:.{decimals}f}"


def today_str() -> str:
    """Return today's date as ISO string YYYY-MM-DD."""
    return str(date.today())


def clamp(val, lo, hi) -> float:
    """Clamp val between lo and hi."""
    v = safe_float(val, lo)
    return max(lo, min(hi, v))


def pct_change(new, old) -> Optional[float]:
    """Return percentage change from old to new. Returns None on division by zero or bad input."""
    n = safe_float(new)
    o = safe_float(old)
    if n is None or o is None or o == 0:
        return None
    return ((n - o) / abs(o)) * 100.0


def batch_list(lst: list, n: int) -> List[list]:
    """Split list into chunks of size n."""
    if n <= 0:
        return [lst]
    return [lst[i:i + n] for i in range(0, len(lst), n)]
