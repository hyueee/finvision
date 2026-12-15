from __future__ import annotations

from typing import Optional
from datetime import date


def safe_float(val, default=None) -> Optional[float]:
    if val is None:
        return default
    try:
        f = float(val)
        if f != f:  # NaN check
            return default
        return f
    except (TypeError, ValueError):
        return default


def safe_int(val, default=None) -> Optional[int]:
    if val is None:
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def safe_str(val, default="") -> str:
    if val is None:
        return default
    try:
        return str(val)
    except Exception:
        return default


def fmt_pct(val, decimals=1) -> str:
    f = safe_float(val)
    if f is None:
        return "N/A"
    sign = "+" if f >= 0 else ""
    return f"{sign}{f:.{decimals}f}%"


def fmt_money(val) -> str:
    f = safe_float(val)
    if f is None:
        return "N/A"
    abs_f = abs(f)
    sign = "-" if f < 0 else ""
    if abs_f >= 1_000_000_000_000:
        return f"{sign}${abs_f / 1_000_000_000_000:.2f}T"
    elif abs_f >= 1_000_000_000:
        return f"{sign}${abs_f / 1_000_000_000:.2f}B"
    elif abs_f >= 1_000_000:
        return f"{sign}${abs_f / 1_000_000:.2f}M"
    elif abs_f >= 1_000:
        return f"{sign}${abs_f / 1_000:.2f}K"
    else:
        return f"{sign}${abs_f:.2f}"


def fmt_num(val, decimals=2) -> str:
    f = safe_float(val)
    if f is None:
        return "N/A"
    return f"{f:.{decimals}f}"


def today_str() -> str:
    return date.today().strftime("%Y-%m-%d")


def pct_change(new, old) -> Optional[float]:
    n = safe_float(new)
    o = safe_float(old)
    if n is None or o is None or o == 0:
        return None
    return (n - o) / abs(o) * 100.0


def md_table(headers: list, rows: list) -> str:
    if not headers:
        return ""
    col_widths = [len(str(h)) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            if i < len(col_widths):
                col_widths[i] = max(col_widths[i], len(str(cell)))

    def fmt_row(cells):
        parts = []
        for i, cell in enumerate(cells):
            w = col_widths[i] if i < len(col_widths) else len(str(cell))
            parts.append(str(cell).ljust(w))
        return "| " + " | ".join(parts) + " |"

    sep_parts = ["-" * w for w in col_widths]
    separator = "| " + " | ".join(sep_parts) + " |"

    lines = [fmt_row(headers), separator]
    for row in rows:
        # Pad row if shorter than headers
        padded = list(row) + [""] * max(0, len(headers) - len(row))
        lines.append(fmt_row(padded[:len(headers)]))
    return "\n".join(lines)


def md_section(title: str, body: str, level: int = 2) -> str:
    prefix = "#" * level
    return f"{prefix} {title}\n\n{body}\n"


def clamp(val, lo, hi) -> float:
    f = safe_float(val, lo)
    if f is None:
        f = lo
    return max(lo, min(hi, f))
