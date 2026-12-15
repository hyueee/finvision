import numpy as np
import datetime


def safe_float(val, default=0.0):
    try:
        if val is None:
            return default
        result = float(val)
        if np.isnan(result) or np.isinf(result):
            return default
        return result
    except (TypeError, ValueError):
        return default


def safe_str(val, default=""):
    try:
        return str(val).strip() if val is not None else default
    except Exception:
        return default


def pct_change(new_val, old_val, default=0.0):
    old = safe_float(old_val)
    if old == 0.0:
        return default
    return ((safe_float(new_val) - old) / abs(old)) * 100


def normalize_score(value, low, high, invert=False):
    if high == low:
        return 50.0
    score = (value - low) / (high - low) * 100
    score = max(0.0, min(100.0, score))
    return 100.0 - score if invert else score


def signal_quality_label(total_score):
    if total_score >= 80:
        return "A"
    elif total_score >= 65:
        return "B"
    elif total_score >= 50:
        return "C"
    return "D"


def now_str():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_str():
    return datetime.datetime.now().strftime("%Y-%m-%d")


def format_large_number(n):
    if n >= 1e12:
        return f"{n/1e12:.1f}T"
    if n >= 1e9:
        return f"{n/1e9:.1f}B"
    if n >= 1e6:
        return f"{n/1e6:.1f}M"
    return f"{n:.0f}"
