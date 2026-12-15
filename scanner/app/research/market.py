from __future__ import annotations

import pandas as pd
from typing import Optional

from .utils import safe_float, fmt_pct, fmt_num


def compute_market_metrics(ticker: str, raw: dict, hist: pd.DataFrame) -> dict:
    metrics: dict = {}

    if hist is None or hist.empty or "Close" not in hist.columns:
        return metrics

    close = hist["Close"].dropna()
    if close.empty:
        return metrics

    # SMAs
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

    # EMA 21
    try:
        metrics["ema_21"] = safe_float(close.ewm(span=21, adjust=False).mean().iloc[-1])
    except Exception:
        metrics["ema_21"] = None

    # RSI 14
    try:
        delta = close.diff()
        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)
        avg_gain = gain.ewm(com=13, adjust=False).mean()
        avg_loss = loss.ewm(com=13, adjust=False).mean()
        rs = avg_gain / avg_loss.replace(0, float("nan"))
        rsi = 100 - (100 / (1 + rs))
        metrics["rsi_14"] = safe_float(rsi.iloc[-1])
    except Exception:
        metrics["rsi_14"] = None

    # ATR 14
    try:
        if "High" in hist.columns and "Low" in hist.columns:
            high = hist["High"].dropna()
            low = hist["Low"].dropna()
            prev_close = close.shift(1)
            tr = pd.concat([
                high - low,
                (high - prev_close).abs(),
                (low - prev_close).abs(),
            ], axis=1).max(axis=1)
            atr = tr.ewm(com=13, adjust=False).mean()
            metrics["atr_14"] = safe_float(atr.iloc[-1])
        else:
            metrics["atr_14"] = None
    except Exception:
        metrics["atr_14"] = None

    # Daily return
    metrics["daily_return_pct"] = safe_float(raw.get("daily_return_pct"))

    # Period returns
    try:
        if len(close) >= 2:
            last = close.iloc[-1]
            idx_20 = max(0, len(close) - 21)
            idx_60 = max(0, len(close) - 61)
            idx_1y = 0
            p20 = close.iloc[idx_20]
            p60 = close.iloc[idx_60]
            p1y = close.iloc[idx_1y]
            metrics["return_20d_pct"] = (last - p20) / abs(p20) * 100.0 if p20 and p20 != 0 else None
            metrics["return_60d_pct"] = (last - p60) / abs(p60) * 100.0 if p60 and p60 != 0 else None
            metrics["return_1y_pct"] = (last - p1y) / abs(p1y) * 100.0 if p1y and p1y != 0 else None
        else:
            metrics["return_20d_pct"] = None
            metrics["return_60d_pct"] = None
            metrics["return_1y_pct"] = None
    except Exception:
        metrics["return_20d_pct"] = None
        metrics["return_60d_pct"] = None
        metrics["return_1y_pct"] = None

    # % vs moving averages
    try:
        last_close = safe_float(close.iloc[-1])
        sma50 = metrics.get("sma_50")
        sma200 = metrics.get("sma_200")
        if last_close and sma50 and sma50 != 0:
            metrics["pct_vs_sma50"] = (last_close - sma50) / sma50 * 100.0
        else:
            metrics["pct_vs_sma50"] = None
        if last_close and sma200 and sma200 != 0:
            metrics["pct_vs_sma200"] = (last_close - sma200) / sma200 * 100.0
        else:
            metrics["pct_vs_sma200"] = None
    except Exception:
        metrics["pct_vs_sma50"] = None
        metrics["pct_vs_sma200"] = None

    # % from 52-week extremes — prefer raw dict values
    metrics["pct_from_52w_high"] = safe_float(raw.get("pct_from_52w_high"))
    metrics["pct_from_52w_low"] = safe_float(raw.get("pct_from_52w_low"))

    return metrics


def compute_benchmark_context(ticker: str, hist: pd.DataFrame) -> dict:
    """Compare a ticker's recent return with a relevant broad-market proxy."""
    result = {"benchmark_ticker": "^KLSE" if ticker.upper().endswith(".KL") else "SPY",
              "benchmark_name": "FBM KLCI" if ticker.upper().endswith(".KL") else "S&P 500 ETF",
              "relative_return_20d": None, "benchmark_return_20d": None}
    if hist is None or hist.empty or "Close" not in hist.columns or len(hist) < 21:
        return result
    try:
        from app.shared.data_sources import get_daily_history
        bench = get_daily_history(result["benchmark_ticker"], period="3mo")
        if bench is None or bench.empty or "Close" not in bench.columns or len(bench) < 21:
            return result
        stock_return = (hist["Close"].iloc[-1] / hist["Close"].iloc[-21] - 1) * 100
        bench_return = (bench["Close"].iloc[-1] / bench["Close"].iloc[-21] - 1) * 100
        result["benchmark_return_20d"] = round(float(bench_return), 2)
        result["relative_return_20d"] = round(float(stock_return - bench_return), 2)
    except Exception:
        pass
    return result


def compute_timeframe_and_patterns(hist: pd.DataFrame) -> dict:
    """Summarise daily/weekly/monthly trend alignment and detected chart patterns."""
    result = {"timeframes": [], "patterns": []}
    if hist is None or hist.empty or "Close" not in hist.columns:
        return result
    try:
        frames = [("Daily", hist["Close"]), ("Weekly", hist["Close"].resample("W-FRI").last()), ("Monthly", hist["Close"].resample("ME").last())]
        for label, closes in frames:
            closes = closes.dropna()
            if len(closes) < 6:
                continue
            window = min(20, max(3, len(closes) // 3))
            average = closes.rolling(window).mean().iloc[-1]
            current = closes.iloc[-1]
            trend = "Above trend" if current >= average else "Below trend"
            result["timeframes"].append({"Timeframe": label, "Current": round(float(current), 2), "Trend average": round(float(average), 2), "Read": trend})
        try:
            from app.shared.chart_patterns import detect_all_patterns
            result["patterns"] = detect_all_patterns(hist)
        except Exception:
            pass
    except Exception:
        pass
    return result


def trend_summary(metrics: dict) -> str:
    parts = []

    rsi = safe_float(metrics.get("rsi_14"))
    sma50 = safe_float(metrics.get("pct_vs_sma50"))
    sma200 = safe_float(metrics.get("pct_vs_sma200"))
    r1y = safe_float(metrics.get("return_1y_pct"))
    r20d = safe_float(metrics.get("return_20d_pct"))
    p52h = safe_float(metrics.get("pct_from_52w_high"))
    p52l = safe_float(metrics.get("pct_from_52w_low"))

    # Trend stance
    if sma200 is not None:
        stance = "above" if sma200 > 0 else "below"
        parts.append(
            f"The stock is currently trading {stance} its 200-day SMA "
            f"({fmt_pct(sma200)} deviation), suggesting a {'positive' if sma200 > 0 else 'negative'} long-term price trend."
        )
    elif r1y is not None:
        direction = "gained" if r1y > 0 else "declined"
        parts.append(f"Over the past year the stock has {direction} {fmt_pct(r1y)}, indicating {'positive' if r1y > 0 else 'negative'} price momentum.")

    # RSI condition
    if rsi is not None:
        if rsi > 70:
            rsi_note = f"RSI at {fmt_num(rsi, 1)} signals overbought conditions, which may warrant caution near term."
        elif rsi < 30:
            rsi_note = f"RSI at {fmt_num(rsi, 1)} signals oversold conditions, which may present a mean-reversion opportunity."
        elif 40 <= rsi <= 60:
            rsi_note = f"RSI at {fmt_num(rsi, 1)} sits in neutral territory, indicating balanced buying and selling pressure."
        else:
            rsi_note = f"RSI at {fmt_num(rsi, 1)} is in a transitional zone."
        parts.append(rsi_note)

    # Short-term momentum
    if r20d is not None and p52h is not None:
        short_note = (
            f"Short-term, the stock has {'gained' if r20d > 0 else 'lost'} {fmt_pct(abs(r20d))} over the past 20 trading days "
            f"and sits {fmt_pct(abs(p52h))} {'below' if p52h < 0 else 'above'} its 52-week high."
        )
        parts.append(short_note)

    if not parts:
        return "Insufficient price history to generate a technical trend summary."

    return " ".join(parts)
