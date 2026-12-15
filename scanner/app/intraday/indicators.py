import pandas as pd
import numpy as np
from app.shared.utils import safe_float, pct_change


def compute_vwap(df: pd.DataFrame) -> pd.Series:
    try:
        tp = (df["High"] + df["Low"] + df["Close"]) / 3
        return (tp * df["Volume"]).cumsum() / df["Volume"].cumsum().replace(0, np.nan)
    except Exception:
        return pd.Series(dtype=float)


def compute_ema(series: pd.Series, period: int) -> pd.Series:
    try:
        return series.ewm(span=period, adjust=False).mean()
    except Exception:
        return pd.Series(dtype=float)


def compute_sma(series: pd.Series, period: int) -> pd.Series:
    try:
        return series.rolling(window=period).mean()
    except Exception:
        return pd.Series(dtype=float)


def compute_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    try:
        delta = series.diff()
        gain = delta.clip(lower=0).ewm(com=period - 1, adjust=False).mean()
        loss = (-delta.clip(upper=0)).ewm(com=period - 1, adjust=False).mean()
        return 100 - (100 / (1 + gain / loss.replace(0, np.nan)))
    except Exception:
        return pd.Series(dtype=float)


def compute_atr(df: pd.DataFrame, period: int = 14) -> float:
    try:
        if len(df) < period + 1:
            return 0.0
        prev_close = df["Close"].shift(1)
        tr = pd.concat([df["High"] - df["Low"],
                        (df["High"] - prev_close).abs(),
                        (df["Low"] - prev_close).abs()], axis=1).max(axis=1)
        return safe_float(tr.ewm(com=period - 1, adjust=False).mean().iloc[-1])
    except Exception:
        return 0.0


def get_intraday_metrics(intraday_df: pd.DataFrame, daily_df: pd.DataFrame) -> dict:
    result = {"last_price": 0.0, "intraday_open": 0.0, "intraday_high": 0.0, "intraday_low": 0.0,
              "volume": 0.0, "vwap": 0.0, "ema_9": 0.0, "ema_20": 0.0}
    if intraday_df.empty:
        if not daily_df.empty:
            last = daily_df.iloc[-1]
            result.update({"last_price": safe_float(last.get("Close")),
                           "intraday_high": safe_float(last.get("High")),
                           "intraday_low": safe_float(last.get("Low")),
                           "volume": safe_float(last.get("Volume"))})
        return result
    result["last_price"] = safe_float(intraday_df["Close"].iloc[-1])
    result["intraday_open"] = safe_float(intraday_df["Open"].iloc[0])
    result["intraday_high"] = safe_float(intraday_df["High"].max())
    result["intraday_low"] = safe_float(intraday_df["Low"].min())
    result["volume"] = safe_float(intraday_df["Volume"].sum())
    vwap = compute_vwap(intraday_df)
    if not vwap.empty:
        result["vwap"] = safe_float(vwap.iloc[-1])
    ema9 = compute_ema(intraday_df["Close"], 9)
    if not ema9.empty:
        result["ema_9"] = safe_float(ema9.iloc[-1])
    ema20 = compute_ema(intraday_df["Close"], 20)
    if not ema20.empty:
        result["ema_20"] = safe_float(ema20.iloc[-1])
    return result


def get_daily_metrics(daily_df: pd.DataFrame) -> dict:
    result = {"prev_close": 0.0, "prior_day_high": 0.0, "prior_day_low": 0.0,
              "sma_20": 0.0, "sma_50": 0.0, "atr_14": 0.0, "rsi_14": 50.0}
    if daily_df.empty or len(daily_df) < 2:
        return result
    prev = daily_df.iloc[-2]
    result["prev_close"] = safe_float(prev.get("Close"))
    result["prior_day_high"] = safe_float(prev.get("High"))
    result["prior_day_low"] = safe_float(prev.get("Low"))
    sma20 = compute_sma(daily_df["Close"], 20)
    if not sma20.empty:
        result["sma_20"] = safe_float(sma20.iloc[-1])
    sma50 = compute_sma(daily_df["Close"], 50)
    if not sma50.empty:
        result["sma_50"] = safe_float(sma50.iloc[-1])
    result["atr_14"] = compute_atr(daily_df, 14)
    rsi = compute_rsi(daily_df["Close"], 14)
    if not rsi.empty:
        result["rsi_14"] = safe_float(rsi.iloc[-1], 50.0)
    return result


def compute_relative_volume(current_vol: float, daily_df: pd.DataFrame) -> float:
    try:
        if daily_df.empty or len(daily_df) < 5:
            return 1.0
        avg = daily_df["Volume"].iloc[:-1].tail(20).mean()
        return round(current_vol / avg, 2) if avg > 0 else 1.0
    except Exception:
        return 1.0
