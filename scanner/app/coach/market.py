from __future__ import annotations
import pandas as pd
from .utils import safe_float


def compute_market_metrics(ticker: str, raw: dict, hist: pd.DataFrame) -> dict:
    """
    Compute technical and market metrics from price history.
    All calculations wrapped in try/except — returns None for unavailable metrics.
    """
    metrics: dict = {}

    if hist is None or hist.empty:
        # Return all keys as None so downstream code never KeyErrors
        for key in [
            "sma_20", "sma_50", "sma_200", "ema_21",
            "rsi_14", "atr_14",
            "return_20d_pct", "return_60d_pct", "return_1y_pct",
            "pct_vs_sma50", "pct_vs_sma200",
            "pct_from_52w_high", "pct_from_52w_low",
            "trend_label_value",
        ]:
            metrics[key] = None
        return metrics

    # Ensure we have a Close column
    if "Close" not in hist.columns:
        for key in [
            "sma_20", "sma_50", "sma_200", "ema_21",
            "rsi_14", "atr_14",
            "return_20d_pct", "return_60d_pct", "return_1y_pct",
            "pct_vs_sma50", "pct_vs_sma200",
            "pct_from_52w_high", "pct_from_52w_low",
            "trend_label_value",
        ]:
            metrics[key] = None
        return metrics

    close = hist["Close"].dropna()

    # --- Moving Averages ---
    try:
        metrics["sma_20"] = safe_float(close.rolling(20).mean().iloc[-1])
    except Exception:
        metrics["sma_20"] = None

    try:
        metrics["sma_50"] = safe_float(close.rolling(50).mean().iloc[-1])
    except Exception:
        metrics["sma_50"] = None

    try:
        metrics["sma_200"] = safe_float(close.rolling(200).mean().iloc[-1])
    except Exception:
        metrics["sma_200"] = None

    try:
        metrics["ema_21"] = safe_float(close.ewm(span=21, adjust=False).mean().iloc[-1])
    except Exception:
        metrics["ema_21"] = None

    # --- RSI 14 (Wilder method) ---
    try:
        delta = close.diff()
        gain = delta.clip(lower=0).ewm(com=13, adjust=False).mean()
        loss = (-delta.clip(upper=0)).ewm(com=13, adjust=False).mean()
        rs = gain / loss.replace(0, float("nan"))
        rsi_series = 100 - (100 / (1 + rs))
        metrics["rsi_14"] = safe_float(rsi_series.iloc[-1])
    except Exception:
        metrics["rsi_14"] = None

    # --- ATR 14 ---
    try:
        high = hist["High"].dropna()
        low = hist["Low"].dropna()
        prev_close = close.shift(1)
        tr = pd.concat([
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ], axis=1).max(axis=1)
        metrics["atr_14"] = safe_float(tr.ewm(com=13, adjust=False).mean().iloc[-1])
    except Exception:
        metrics["atr_14"] = None

    # --- Returns ---
    try:
        current = safe_float(close.iloc[-1])
        if current is not None and len(close) >= 20:
            past = safe_float(close.iloc[-20])
            metrics["return_20d_pct"] = ((current - past) / past * 100) if past else None
        else:
            metrics["return_20d_pct"] = None
    except Exception:
        metrics["return_20d_pct"] = None

    try:
        current = safe_float(close.iloc[-1])
        if current is not None and len(close) >= 60:
            past = safe_float(close.iloc[-60])
            metrics["return_60d_pct"] = ((current - past) / past * 100) if past else None
        else:
            metrics["return_60d_pct"] = None
    except Exception:
        metrics["return_60d_pct"] = None

    try:
        current = safe_float(close.iloc[-1])
        if current is not None and len(close) >= 2:
            past = safe_float(close.iloc[0])
            metrics["return_1y_pct"] = ((current - past) / past * 100) if past else None
        else:
            metrics["return_1y_pct"] = None
    except Exception:
        metrics["return_1y_pct"] = None

    # --- Price vs MAs ---
    try:
        cp = safe_float(close.iloc[-1])
        sma50 = metrics.get("sma_50")
        if cp is not None and sma50 is not None and sma50 != 0:
            metrics["pct_vs_sma50"] = ((cp - sma50) / sma50) * 100
        else:
            metrics["pct_vs_sma50"] = None
    except Exception:
        metrics["pct_vs_sma50"] = None

    try:
        cp = safe_float(close.iloc[-1])
        sma200 = metrics.get("sma_200")
        if cp is not None and sma200 is not None and sma200 != 0:
            metrics["pct_vs_sma200"] = ((cp - sma200) / sma200) * 100
        else:
            metrics["pct_vs_sma200"] = None
    except Exception:
        metrics["pct_vs_sma200"] = None

    # --- vs 52-week high/low ---
    try:
        cp = safe_float(close.iloc[-1])
        h52 = safe_float(raw.get("high_52w"))
        if cp is not None and h52 is not None and h52 != 0:
            metrics["pct_from_52w_high"] = ((cp - h52) / h52) * 100
        else:
            metrics["pct_from_52w_high"] = None
    except Exception:
        metrics["pct_from_52w_high"] = None

    try:
        cp = safe_float(close.iloc[-1])
        l52 = safe_float(raw.get("low_52w"))
        if cp is not None and l52 is not None and l52 != 0:
            metrics["pct_from_52w_low"] = ((cp - l52) / l52) * 100
        else:
            metrics["pct_from_52w_low"] = None
    except Exception:
        metrics["pct_from_52w_low"] = None

    # Compute and store trend label in metrics
    metrics["trend_label_value"] = trend_label(metrics)

    return metrics


def trend_label(metrics: dict) -> str:
    """
    Classify price trend based on SMA50 vs SMA200 position and RSI.
    Returns one of: 'Strong Uptrend', 'Uptrend', 'Sideways / Mixed',
                    'Downtrend', 'Strong Downtrend'
    """
    pct_sma50 = safe_float(metrics.get("pct_vs_sma50"))
    pct_sma200 = safe_float(metrics.get("pct_vs_sma200"))
    rsi = safe_float(metrics.get("rsi_14"))

    if pct_sma50 is None or pct_sma200 is None:
        return "Sideways / Mixed"

    above_50 = pct_sma50 > 0
    above_200 = pct_sma200 > 0

    if above_50 and above_200:
        if pct_sma50 > 5 and pct_sma200 > 10:
            # Extra confirmation from RSI
            if rsi is not None and rsi > 55:
                return "Strong Uptrend"
            return "Uptrend"
        return "Uptrend"
    elif not above_50 and not above_200:
        if pct_sma50 < -5 and pct_sma200 < -10:
            if rsi is not None and rsi < 45:
                return "Strong Downtrend"
            return "Downtrend"
        return "Downtrend"
    else:
        return "Sideways / Mixed"
