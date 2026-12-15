from typing import Optional
import pandas as pd


def compute_sma(close: pd.Series, window: int) -> Optional[float]:
    """Return the last value of a simple moving average."""
    try:
        if close is None or len(close) < window:
            return None
        result = close.rolling(window=window).mean().iloc[-1]
        if pd.isna(result):
            return None
        return float(result)
    except Exception:
        return None


def compute_ema(close: pd.Series, span: int) -> Optional[float]:
    """Return the last value of an exponential moving average."""
    try:
        if close is None or len(close) < span:
            return None
        result = close.ewm(span=span, adjust=False).mean().iloc[-1]
        if pd.isna(result):
            return None
        return float(result)
    except Exception:
        return None


def compute_rsi(close: pd.Series, window: int = 14) -> Optional[float]:
    """
    Compute Wilder RSI and return the last value.
    Uses exponential smoothing (Wilder method).
    """
    try:
        if close is None or len(close) < window + 1:
            return None
        delta = close.diff()
        gain = delta.clip(lower=0)
        loss = (-delta).clip(lower=0)
        avg_gain = gain.ewm(com=window - 1, min_periods=window, adjust=False).mean()
        avg_loss = loss.ewm(com=window - 1, min_periods=window, adjust=False).mean()
        last_loss = avg_loss.iloc[-1]
        last_gain = avg_gain.iloc[-1]
        if last_loss == 0:
            return 100.0
        rs = last_gain / last_loss
        rsi = 100.0 - (100.0 / (1.0 + rs))
        if pd.isna(rsi):
            return None
        return float(rsi)
    except Exception:
        return None


def compute_atr(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14) -> Optional[float]:
    """
    Compute Average True Range and return the last value.
    TR = max(high-low, |high-prev_close|, |low-prev_close|)
    """
    try:
        if high is None or low is None or close is None:
            return None
        if len(close) < window + 1:
            return None
        prev_close = close.shift(1)
        tr1 = high - low
        tr2 = (high - prev_close).abs()
        tr3 = (low - prev_close).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(window=window).mean().iloc[-1]
        if pd.isna(atr):
            return None
        return float(atr)
    except Exception:
        return None


def compute_returns(close: pd.Series, days: int) -> Optional[float]:
    """Return the percentage change over the last N days."""
    try:
        if close is None or len(close) < days + 1:
            return None
        old_price = close.iloc[-(days + 1)]
        new_price = close.iloc[-1]
        if old_price == 0 or pd.isna(old_price) or pd.isna(new_price):
            return None
        return float(((new_price - old_price) / abs(old_price)) * 100.0)
    except Exception:
        return None


def compute_volume_ratio(volume: pd.Series, window: int = 20) -> Optional[float]:
    """Return the last volume divided by the rolling mean volume over window periods."""
    try:
        if volume is None or len(volume) < window + 1:
            return None
        rolling_mean = volume.rolling(window=window).mean().iloc[-1]
        if rolling_mean == 0 or pd.isna(rolling_mean):
            return None
        last_vol = volume.iloc[-1]
        if pd.isna(last_vol):
            return None
        return float(last_vol / rolling_mean)
    except Exception:
        return None
