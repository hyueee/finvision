from app.shared.data_sources import get_earnings_date


def get_event_info(symbol: str, soon_days: int = 14) -> dict:
    from app.shared.marketdata import is_etf
    if is_etf(symbol):  # funds have no earnings date; skip the Yahoo call
        return {"has_upcoming_earnings": False, "earnings_date": None, "days_to_earnings": None,
                "event_tag": "NO_NEAR_EVENT", "event_note": "ETF: no earnings event."}
    try:
        ed_str, days = get_earnings_date(symbol)
        if ed_str is None or days is None:
            return {
                "has_upcoming_earnings": False,
                "earnings_date": None,
                "days_to_earnings": None,
                "event_tag": "UNKNOWN",
                "event_note": "事件信息暂不可用。",
            }
        if 0 <= days <= soon_days:
            return {
                "has_upcoming_earnings": True,
                "earnings_date": ed_str,
                "days_to_earnings": days,
                "event_tag": "EARNINGS_SOON",
                "event_note": "财报临近，注意波动与跳空风险。",
            }
        return {
            "has_upcoming_earnings": False,
            "earnings_date": ed_str,
            "days_to_earnings": days,
            "event_tag": "NO_NEAR_EVENT",
            "event_note": "当前无临近财报，可更专注于结构与趋势。",
        }
    except Exception:
        return {
            "has_upcoming_earnings": False,
            "earnings_date": None,
            "days_to_earnings": None,
            "event_tag": "UNKNOWN",
            "event_note": "事件信息暂不可用。",
        }
