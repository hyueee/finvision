from app.options.models import (
    BUCKET_HIGH_IV_SELL, BUCKET_LOW_IV_BUY,
    REGIME_EVENT_DRIVEN, REGIME_VOL_SELL, REGIME_VOL_BUY, REGIME_BALANCED,
)


def get_strategy(bucket: str, option_type: str, has_earnings: bool, days_to_earnings=None) -> dict:
    regime = _regime(bucket, has_earnings, days_to_earnings)
    return {
        "strategy_hint": _hint(bucket, option_type),
        "thesis": _thesis(bucket, option_type, regime),
        "trade_note": _trade_note(bucket, option_type, has_earnings, days_to_earnings),
        "signal_regime": regime,
    }


def _regime(bucket, has_earnings, days):
    if has_earnings and days is not None and days <= 21:
        return REGIME_EVENT_DRIVEN
    if bucket == BUCKET_HIGH_IV_SELL:
        return REGIME_VOL_SELL
    if bucket == BUCKET_LOW_IV_BUY:
        return REGIME_VOL_BUY
    return REGIME_BALANCED


def _hint(bucket, option_type):
    if bucket == BUCKET_HIGH_IV_SELL:
        return "Bear Call Spread / Iron Condor" if option_type == "CALL" else "Bull Put Spread / Iron Condor"
    if bucket == BUCKET_LOW_IV_BUY:
        return "Long Call / Call Debit Spread" if option_type == "CALL" else "Long Put / Put Debit Spread"
    return "Monitor / No Clear Setup"


def _thesis(bucket, option_type, regime):
    if regime == REGIME_EVENT_DRIVEN:
        if bucket == BUCKET_HIGH_IV_SELL:
            return "财报前IV已大幅抬升，期权溢价偏贵。财报公布后IV通常崩塌（IV crush），适合卖出溢价并在财报前平仓"
        return "财报前IV偏低，期权成本较便宜。可低成本买入方向性期权，博取财报后股价大幅波动的收益"

    if bucket == BUCKET_HIGH_IV_SELL:
        if option_type == "CALL":
            return "隐含波动率处于高位，市场对看涨方向定价偏贵。卖出看涨价差收取权利金，利用IV回归均值获利"
        return "隐含波动率处于高位，看跌溢价明显偏高。卖出看跌价差，在IV回落时锁定收益，同时限制最大亏损"

    if bucket == BUCKET_LOW_IV_BUY:
        if option_type == "CALL":
            return "隐含波动率处于低位，期权成本较低。低价买入看涨期权或看涨价差，捕捉潜在上行突破行情"
        return "隐含波动率处于低位，做空成本便宜。低价买入看跌期权或看跌价差，捕捉潜在下行风险或对冲持仓"

    return "波动率处于中性区间，暂无明确方向性信号，观望为主"


def _trade_note(bucket, option_type, has_earnings, days):
    parts = []

    if has_earnings and days is not None:
        if days <= 7:
            parts.append(f"⚠️ 财报仅剩{days}天，IV crush风险极高，建议财报前平仓或避开")
        elif days <= 21:
            parts.append(f"财报还有{days}天，IV仍有上升空间，可在财报前1-2天平仓锁定收益")
        else:
            parts.append(f"财报还有{days}天，IV上升趋势或逐步形成，可提前布局但注意仓位控制")

    if bucket == BUCKET_HIGH_IV_SELL:
        parts.append("建议用价差策略（Spread）限制最大风险，不建议裸卖期权")
        parts.append("选择Delta 0.20–0.30的虚值期权作为空头腿，留出安全边际")
        if option_type == "CALL":
            parts.append("若股价持续上涨逼近短腿，考虑向上滚动或止损")
        else:
            parts.append("若股价快速下跌逼近短腿，考虑向下滚动或止损")

    elif bucket == BUCKET_LOW_IV_BUY:
        parts.append("建议使用价差策略降低成本，提高盈亏比")
        parts.append("选择1–2个月到期的平值或轻度实值期权，Delta 0.40–0.55")
        if option_type == "CALL":
            parts.append("结合技术面确认上行信号（如突破阻力位）后再入场")
        else:
            parts.append("结合技术面确认下行信号（如跌破支撑位）后再入场")

    return "；".join(parts) if parts else "遵循标准期权仓位管理原则"
