from app.shared.utils import safe_float

BUCKET_MAPPING = {
    "OPENING_MOMENTUM": {"strategy_hint": "Opening drive / momentum follow",
        "thesis": "开盘动能较强，量能活跃，适合关注短线顺势延续机会。",
        "trade_note": "Focus on early session price action. Look for continuation above VWAP.",
        "signal_regime": "MOMENTUM"},
    "INTRADAY_BREAKOUT": {"strategy_hint": "Breakout above intraday / prior-day resistance",
        "thesis": "股价接近或突破日内关键阻力位，若量能持续，可关注突破交易。",
        "trade_note": "Watch for volume confirmation on the break. Risk below breakout level.",
        "signal_regime": "BREAKOUT"},
    "VWAP_RECLAIM": {"strategy_hint": "VWAP reclaim long setup",
        "thesis": "股价重新站回VWAP，上行动能恢复，可观察日内修复机会。",
        "trade_note": "Entry near VWAP reclaim. Stop below VWAP. Target prior high.",
        "signal_regime": "MEAN_REVERSION"},
    "PULLBACK_BUY": {"strategy_hint": "Buy pullback into intraday support",
        "thesis": "强势股回踩日内关键均线或VWAP区域，可关注低吸机会。",
        "trade_note": "Look for stabilization at EMA9/VWAP. Trend must remain intact.",
        "signal_regime": "MOMENTUM"},
    "UNUSUAL_VOLUME": {"strategy_hint": "High attention / tape watch",
        "thesis": "成交量异常放大，说明市场关注度提升，适合重点盯盘。",
        "trade_note": "Monitor price structure closely. High volume needs directional confirmation.",
        "signal_regime": "BALANCED"},
    "GAP_AND_GO": {"strategy_hint": "Gap continuation setup",
        "thesis": "跳空后延续强势，若支撑有效可关注继续上冲机会。",
        "trade_note": "Hold above gap support. Add on confirmed continuation.",
        "signal_regime": "BREAKOUT"},
    "GAP_FADE_WATCH": {"strategy_hint": "Gap fade watch / weakness monitor",
        "thesis": "跳空后承接不足，存在回补或回落风险，需谨慎观察。",
        "trade_note": "Watch for failed follow-through. Short-side opportunity if VWAP lost.",
        "signal_regime": "MEAN_REVERSION"},
    "EVENT_DRIVEN": {"strategy_hint": "Catalyst watch",
        "thesis": "事件窗口临近，波动可能加大，适合纳入重点观察名单。",
        "trade_note": "Earnings or catalyst approaching. Reduce size, widen stops.",
        "signal_regime": "EVENT"},
}


def classify_setup_bucket(data: dict, mode: str) -> str:
    gap_pct = safe_float(data.get("gap_pct"))
    rv = safe_float(data.get("relative_volume", 1.0))
    lp = safe_float(data.get("last_price"))
    vwap = safe_float(data.get("vwap"))
    ema_9 = safe_float(data.get("ema_9"))
    pct_from_vwap = safe_float(data.get("pct_from_vwap"))
    pct_from_day_high = safe_float(data.get("pct_from_day_high"))
    pct_from_prior_day_high = safe_float(data.get("pct_from_prior_day_high"))
    daily_return_pct = safe_float(data.get("daily_return_pct"))
    rsi_14 = safe_float(data.get("rsi_14", 50))
    above_vwap = vwap > 0 and lp > vwap
    above_ema9 = ema_9 > 0 and lp > ema_9

    if data.get("has_upcoming_earnings"):
        return "EVENT_DRIVEN"
    if gap_pct >= 2.0 and daily_return_pct >= 1.5 and rv >= 2.0 and above_vwap:
        return "GAP_AND_GO"
    if gap_pct >= 1.5 and daily_return_pct < 0 and vwap > 0 and lp < vwap:
        return "GAP_FADE_WATCH"
    if gap_pct >= 1.0 and rv >= 1.5 and above_vwap and daily_return_pct >= 0.5:
        return "OPENING_MOMENTUM"
    if abs(pct_from_vwap) <= 0.3 and daily_return_pct > 0 and rsi_14 > 50:
        return "VWAP_RECLAIM"
    if (abs(pct_from_day_high) <= 0.5 or abs(pct_from_prior_day_high) <= 0.5) and rv >= 1.5:
        return "INTRADAY_BREAKOUT"
    if above_vwap and above_ema9 and abs(pct_from_vwap) <= 1.5 and daily_return_pct > 0:
        return "PULLBACK_BUY"
    if rv >= 2.0:
        return "UNUSUAL_VOLUME"
    return "UNUSUAL_VOLUME"


def get_strategy_mapping(bucket: str) -> dict:
    return BUCKET_MAPPING.get(bucket, BUCKET_MAPPING["UNUSUAL_VOLUME"])
