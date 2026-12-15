"""
stock_indicators.py — Trend classification and technical indicator helpers.

No trade signals. Language is research-oriented.
"""
from .config import (
    TREND_BULLISH, TREND_BEARISH, TREND_NEUTRAL, TREND_RANGE, TREND_EXTENDED,
)
from .utils import safe_float


def classify_trend(data: dict) -> str:
    """
    Classify the current price trend based on SMA relationships and RSI.

    Returns one of: BULLISH, BEARISH, NEUTRAL, RANGE_BOUND, EXTENDED.
    Falls back to NEUTRAL when data is incomplete.
    """
    price = safe_float(data.get("current_price"))
    sma50 = safe_float(data.get("sma_50"))
    sma200 = safe_float(data.get("sma_200"))
    rsi = safe_float(data.get("rsi_14"))
    pct_vs_sma50 = safe_float(data.get("pct_vs_sma50"))  # already in percent (e.g. 15 = 15%)

    # Not enough data
    if price is None or sma50 is None:
        return TREND_NEUTRAL

    above_sma50 = price > sma50
    above_sma200 = (price > sma200) if sma200 is not None else None
    pct50 = pct_vs_sma50  # percent distance from SMA50

    # EXTENDED: significantly above SMA50 with overbought RSI
    if pct50 is not None and pct50 > 15 and rsi is not None and rsi > 75:
        return TREND_EXTENDED

    # BULLISH: price above both key MAs with healthy momentum
    if (
        above_sma50
        and (above_sma200 is True or sma200 is None)
        and rsi is not None
        and 45 <= rsi <= 70
    ):
        return TREND_BULLISH

    # BEARISH: price below both key MAs with weak momentum
    if (
        not above_sma50
        and (above_sma200 is False or sma200 is None)
        and rsi is not None
        and rsi < 50
    ):
        return TREND_BEARISH

    # RANGE_BOUND: above 200-SMA, close to 50-SMA, RSI neutral
    if (
        above_sma200 is True
        and pct50 is not None
        and abs(pct50) <= 3
        and rsi is not None
        and 40 <= rsi <= 60
    ):
        return TREND_RANGE

    return TREND_NEUTRAL


def trend_explanation(trend: str, data: dict) -> str:
    """
    Return a plain-English 1-2 sentence explanation of the trend.

    No jargon without definition. No directional trade instructions.
    """
    price = safe_float(data.get("current_price"))
    sma50 = safe_float(data.get("sma_50"))
    sma200 = safe_float(data.get("sma_200"))
    rsi = safe_float(data.get("rsi_14"))
    pct50 = safe_float(data.get("pct_vs_sma50"))

    price_str = f"${price:.2f}" if price else "the current price"
    pct50_str = f"{abs(pct50):.1f}%" if pct50 is not None else "some distance"
    rsi_str = f"{rsi:.0f}" if rsi is not None else "N/A"

    if trend == TREND_EXTENDED:
        return (
            f"The stock is trading {pct50_str} above its 50-day moving average "
            f"with an RSI of {rsi_str}, which signals the move may be stretched. "
            "Chasing this at current levels carries higher risk — this situation is worth monitoring but not rushing into."
        )
    if trend == TREND_BULLISH:
        return (
            f"The stock is in an uptrend. It is trading above both its 50-day and "
            f"200-day moving averages with a momentum reading of {rsi_str} — not yet "
            "in overbought territory. This may be worth studying for bullish setups."
        )
    if trend == TREND_BEARISH:
        return (
            f"The stock is in a downtrend. It is trading below both its 50-day and "
            f"200-day moving averages with momentum at {rsi_str}. "
            "Bearish strategies may be worth studying, though downtrends can reverse sharply."
        )
    if trend == TREND_RANGE:
        return (
            f"The stock is trading near its 50-day moving average (within {pct50_str}) "
            f"with an RSI of {rsi_str}, suggesting a range-bound environment. "
            "Income strategies that benefit from the stock staying relatively flat may be worth studying."
        )
    # NEUTRAL default
    return (
        f"The trend is mixed at the moment. The stock's relationship with key moving "
        f"averages does not give a clear directional signal. RSI is {rsi_str}. "
        "This environment calls for caution; wait for a clearer setup before studying directional strategies."
    )


def atr_pct(data: dict) -> float | None:
    """
    Return the 14-day Average True Range (ATR) as a percentage of the current price.

    Returns None if data is unavailable.
    """
    price = safe_float(data.get("current_price"))
    atr = safe_float(data.get("atr_14"))
    if price and atr and price > 0:
        return atr / price * 100
    return None
