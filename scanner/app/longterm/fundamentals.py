import pandas as pd
from app.shared.utils import safe_float, pct_change


def compute_price_metrics(daily_df: pd.DataFrame, current_price: float) -> dict:
    result = {"prev_close": 0.0, "daily_return_pct": 0.0, "return_20d_pct": 0.0,
              "return_60d_pct": 0.0, "return_1y_pct": 0.0,
              "sma_50": 0.0, "sma_200": 0.0, "pct_vs_sma50": 0.0, "pct_vs_sma200": 0.0}
    if daily_df.empty or len(daily_df) < 2:
        return result
    close = daily_df["Close"]
    last = safe_float(close.iloc[-1])
    if last <= 0:
        last = current_price
    result["prev_close"] = safe_float(close.iloc[-2])
    result["daily_return_pct"] = round(pct_change(last, result["prev_close"]), 2)

    def _ret(n):
        return round(pct_change(last, safe_float(close.iloc[-(n+1)])), 2) if len(close) >= n + 1 else 0.0

    result["return_20d_pct"] = _ret(20)
    result["return_60d_pct"] = _ret(60)
    result["return_1y_pct"]  = _ret(252)

    for period, key_sma, key_pct in [(50, "sma_50", "pct_vs_sma50"), (200, "sma_200", "pct_vs_sma200")]:
        if len(close) >= period:
            sma_val = float(close.rolling(period).mean().iloc[-1])
            result[key_sma] = round(sma_val, 4)
            result[key_pct] = round(pct_change(last, sma_val), 2)
    return result


def compute_52w_metrics(current_price: float, high_52w: float, low_52w: float) -> dict:
    return {
        "pct_from_52w_high": round(pct_change(current_price, high_52w), 2) if high_52w > 0 else 0.0,
        "pct_from_52w_low":  round(pct_change(current_price, low_52w),  2) if low_52w  > 0 else 0.0,
    }


def detect_caution_flags(data: dict) -> tuple:
    flags = []
    if safe_float(data.get("debt_to_equity")) > 200:
        flags.append("high_debt")
    if safe_float(data.get("profit_margin")) < 0 or safe_float(data.get("operating_margin")) < 0:
        flags.append("weak_profitability")
    if safe_float(data.get("free_cash_flow")) < 0:
        flags.append("negative_fcf")
    pe = safe_float(data.get("trailing_pe"))
    pb = safe_float(data.get("price_to_book"))
    if (pe > 60 and pe > 0) or (pb > 20 and pb > 0):
        flags.append("stretched_valuation")
    payout = safe_float(data.get("payout_ratio"))
    div    = safe_float(data.get("dividend_yield"))
    if div > 0 and payout > 100:
        flags.append("high_payout_risk")
    if safe_float(data.get("pct_from_52w_high")) > -3:
        flags.append("near_52w_high")
    if data.get("has_upcoming_earnings"):
        flags.append("near_earnings")

    notes = {
        "high_debt":           "Elevated leverage — verify debt is manageable given cash flow.",
        "weak_profitability":  "Negative margins — check if temporary or structural.",
        "negative_fcf":        "Negative free cash flow — business burning cash; monitor closely.",
        "stretched_valuation": "Stretched valuation — requires strong growth to justify multiples.",
        "high_payout_risk":    "Payout ratio above 100% — dividend may not be sustainable.",
        "near_52w_high":       "Price near 52-week high — confirm breakout with volume before adding.",
        "near_earnings":       "Earnings approaching — binary event risk; reduce size or wait.",
    }
    note = " ".join(notes[f] for f in flags if f in notes) if flags else "No major risk flags."
    return ", ".join(flags), note
