from app.shared.events import get_event_info

_cache: dict = {}


def get_options_event_info(symbol: str) -> dict:
    """Wraps shared event info with options-specific 45-day window and caching."""
    if symbol in _cache:
        return _cache[symbol]

    base = get_event_info(symbol, soon_days=45)

    days = base.get("days_to_earnings")
    if base["has_upcoming_earnings"] and days is not None:
        if days <= 7:
            base["event_note"] = f"财报仅剩{days}天（{base.get('earnings_date','')}），IV crush风险极高，谨慎持仓过财报"
        elif days <= 21:
            base["event_note"] = f"财报还有{days}天（{base.get('earnings_date','')}），卖出溢价窗口临近，注意IV扩张后的回落"
        else:
            base["event_note"] = f"财报还有{days}天（{base.get('earnings_date','')}），波动率或逐步上升，可提前布局"

    _cache[symbol] = base
    return base
