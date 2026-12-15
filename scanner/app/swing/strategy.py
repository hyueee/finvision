from app.shared.utils import safe_float

BUCKET_MAPPING = {
    "BREAKOUT": {
        "strategy_hint": "Breakout swing entry",
        "thesis": "Price near or breaking above recent key high with volume — fresh breakout setup.",
        "trade_note": "Enter on confirmed break with volume. Stop below breakout level. Target 2R within 5-10 days.",
        "signal_regime": "TREND",
    },
    "PULLBACK": {
        "strategy_hint": "Trend pullback buy",
        "thesis": "Uptrend intact, price pulling back to key moving average support — low-risk re-entry.",
        "trade_note": "Wait for stabilization at EMA21 or SMA20. Trend must remain intact above SMA50.",
        "signal_regime": "PULLBACK",
    },
    "TREND_CONTINUATION": {
        "strategy_hint": "Trend continuation swing",
        "thesis": "Full bullish structure: price above all three MAs with healthy alignment.",
        "trade_note": "Confirm: price > SMA20 > SMA50 > SMA200. Use ATR to size stop. Follow trend.",
        "signal_regime": "TREND",
    },
    "MOMENTUM": {
        "strategy_hint": "Momentum leader follow",
        "thesis": "Strong 20-day and 60-day leader. Volume and price structure confirm buying interest.",
        "trade_note": "Use ATR for stop sizing. Enter on 1-2 bar pullback. Trail stop as momentum continues.",
        "signal_regime": "MOMENTUM",
    },
    "REVERSAL_WATCH": {
        "strategy_hint": "Early reversal watch",
        "thesis": "Early signs of stabilization but needs confirmation. Below SMA50 — higher risk.",
        "trade_note": "Monitor for volume on recovery. Wait for base formation above key low before sizing.",
        "signal_regime": "REVERSAL",
    },
    "EVENT_DRIVEN": {
        "strategy_hint": "Event-driven swing watch",
        "thesis": "Earnings or key event approaching — elevated volatility and binary gap risk.",
        "trade_note": "Reduce position size. Consider defined-risk options plays instead of directional stock.",
        "signal_regime": "EVENT",
    },
}


def classify_setup_bucket(data: dict, mode: str) -> str:
    lc   = safe_float(data.get("latest_close"))
    s20  = safe_float(data.get("sma_20"))
    s50  = safe_float(data.get("sma_50"))
    s200 = safe_float(data.get("sma_200"))
    rsi  = safe_float(data.get("rsi_14", 50))
    vr   = safe_float(data.get("volume_ratio", 1.0))
    h20  = safe_float(data.get("pct_from_20d_high"))
    r20  = safe_float(data.get("return_20d_pct"))
    r60  = safe_float(data.get("return_60d_pct"))

    above_s20  = s20  > 0 and lc > s20
    above_s50  = s50  > 0 and lc > s50
    above_s200 = s200 > 0 and lc > s200
    trend_intact = above_s50 and above_s200

    # MACD and BB for more precise classification
    macd_bull = data.get("macd_bullish_cross", False)
    bb_pct_b  = safe_float(data.get("bb_pct_b", 0.5))

    if data.get("has_upcoming_earnings"):
        return "EVENT_DRIVEN"
    if mode == "reversal_mode":
        return "REVERSAL_WATCH"
    if h20 >= -2.0 and vr >= 1.5 and above_s20 and above_s50:
        return "BREAKOUT"
    if trend_intact and above_s20 and h20 < -3.0 and (macd_bull or bb_pct_b < 0.45):
        return "PULLBACK"
    if above_s20 and above_s50 and above_s200 and r20 > 5:
        return "TREND_CONTINUATION"
    if (r20 > 10 or r60 > 20) and above_s50:
        return "MOMENTUM"
    if not above_s50 and rsi < 50 and r20 > -5:
        return "REVERSAL_WATCH"
    return "MOMENTUM"


def get_strategy_mapping(bucket: str) -> dict:
    return BUCKET_MAPPING.get(bucket, BUCKET_MAPPING["MOMENTUM"])
