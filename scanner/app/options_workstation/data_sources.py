"""
data_sources.py — yfinance data fetching for the Options Research Workstation.

All network calls are wrapped in try/except. Returns None for any missing field
rather than raising exceptions. This module is purely read-only and never emits
trade signals.
"""
import math
from datetime import datetime, timedelta

try:
    import yfinance as yf
except ImportError:
    yf = None

try:
    import pandas as pd
    import numpy as np
except ImportError:
    pd = None
    np = None

from .utils import safe_float
from app.shared.parallel import ttl_cache


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _calc_rsi(series, period: int = 14):
    """Calculate RSI from a pandas Series of closing prices."""
    if pd is None or len(series) < period + 1:
        return None
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(window=period, min_periods=period).mean()
    avg_loss = loss.rolling(window=period, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, float("nan"))
    rsi = 100 - (100 / (1 + rs))
    val = rsi.iloc[-1]
    return float(val) if not (math.isnan(val) or math.isinf(val)) else None


def _calc_atr(hist, period: int = 14):
    """Calculate ATR from a DataFrame with High, Low, Close columns."""
    if pd is None or hist is None or len(hist) < period + 1:
        return None
    try:
        high = hist["High"]
        low = hist["Low"]
        close = hist["Close"]
        prev_close = close.shift(1)
        tr = pd.concat([
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ], axis=1).max(axis=1)
        atr = tr.rolling(window=period, min_periods=period).mean()
        val = atr.iloc[-1]
        return float(val) if not (math.isnan(val) or math.isinf(val)) else None
    except Exception:
        return None


def _safe_sma(series, window: int):
    """Return the latest SMA value or None."""
    try:
        if len(series) < window:
            return None
        val = series.rolling(window=window, min_periods=window).mean().iloc[-1]
        return float(val) if not (math.isnan(val) or math.isinf(val)) else None
    except Exception:
        return None


def _pct_change(new_val, old_val):
    """Return (new - old) / old as a fraction, or None."""
    n = safe_float(new_val)
    o = safe_float(old_val)
    if n is None or o is None or o == 0:
        return None
    return (n - o) / abs(o)


# ---------------------------------------------------------------------------
# Main fetch functions
# ---------------------------------------------------------------------------

@ttl_cache(600)
def fetch_stock_data(ticker: str) -> dict:
    """
    Fetch comprehensive stock data for a single ticker via yfinance.

    Returns a dict with fundamental, price, and technical fields.
    All fields default to None on failure — never raises.
    """
    result = {
        "ticker": ticker.upper(),
        "company_name": None,
        "sector": None,
        "industry": None,
        "exchange": None,
        "current_price": None,
        "market_cap": None,
        "beta": None,
        "high_52w": None,
        "low_52w": None,
        "volume": None,
        "avg_volume": None,
        "sma_20": None,
        "sma_50": None,
        "sma_200": None,
        "rsi_14": None,
        "atr_14": None,
        "return_5d_pct": None,
        "return_20d_pct": None,
        "return_60d_pct": None,
        "high_20d": None,
        "low_20d": None,
        "pct_from_20d_high": None,
        "pct_vs_sma50": None,
        "pct_vs_sma200": None,
        "earnings_date": None,
        "days_to_earnings": None,
        "has_upcoming_earnings": False,
    }

    if yf is None:
        result["_error"] = "yfinance not installed"
        return result

    try:
        t = yf.Ticker(ticker)
        info = t.info or {}

        # --- Fundamental fields ---
        result["company_name"] = (
            info.get("longName") or info.get("shortName") or ticker
        )
        result["sector"] = info.get("sector")
        result["industry"] = info.get("industry")
        result["exchange"] = info.get("exchange")
        result["market_cap"] = safe_float(info.get("marketCap"))
        result["beta"] = safe_float(info.get("beta"))
        result["high_52w"] = safe_float(info.get("fiftyTwoWeekHigh"))
        result["low_52w"] = safe_float(info.get("fiftyTwoWeekLow"))
        result["volume"] = safe_float(info.get("regularMarketVolume"))
        result["avg_volume"] = safe_float(info.get("averageVolume"))

        # --- Current price (multiple fallbacks) ---
        price = (
            safe_float(info.get("currentPrice"))
            or safe_float(info.get("regularMarketPrice"))
            or safe_float(info.get("previousClose"))
        )
        result["current_price"] = price

    except Exception as e:
        result["_info_error"] = str(e)

    # --- Historical price data ---
    try:
        hist = yf.download(ticker, period="1y", interval="1d", progress=False, auto_adjust=True)

        if hist is not None and not hist.empty and pd is not None:
            # Flatten MultiIndex columns if present (yfinance v0.2+)
            if isinstance(hist.columns, pd.MultiIndex):
                hist.columns = hist.columns.get_level_values(0)

            close = hist["Close"].dropna()
            current = float(close.iloc[-1]) if len(close) > 0 else result["current_price"]
            if result["current_price"] is None:
                result["current_price"] = current

            # SMAs
            result["sma_20"] = _safe_sma(close, 20)
            result["sma_50"] = _safe_sma(close, 50)
            result["sma_200"] = _safe_sma(close, 200)

            # RSI
            result["rsi_14"] = _calc_rsi(close, 14)

            # ATR
            result["atr_14"] = _calc_atr(hist, 14)

            # Returns
            if len(close) >= 6:
                result["return_5d_pct"] = _pct_change(close.iloc[-1], close.iloc[-6])
            if len(close) >= 21:
                result["return_20d_pct"] = _pct_change(close.iloc[-1], close.iloc[-21])
            if len(close) >= 61:
                result["return_60d_pct"] = _pct_change(close.iloc[-1], close.iloc[-61])

            # 20-day high/low
            recent_20 = hist["High"].dropna().iloc[-20:] if len(hist) >= 20 else hist["High"].dropna()
            recent_20_low = hist["Low"].dropna().iloc[-20:] if len(hist) >= 20 else hist["Low"].dropna()
            if len(recent_20) > 0:
                h20 = float(recent_20.max())
                l20 = float(recent_20_low.min())
                result["high_20d"] = h20
                result["low_20d"] = l20
                cp = result["current_price"]
                if cp and h20 and h20 > 0:
                    result["pct_from_20d_high"] = (cp - h20) / h20

            # % vs SMA
            cp = result["current_price"]
            if cp and result["sma_50"] and result["sma_50"] > 0:
                result["pct_vs_sma50"] = (cp - result["sma_50"]) / result["sma_50"] * 100
            if cp and result["sma_200"] and result["sma_200"] > 0:
                result["pct_vs_sma200"] = (cp - result["sma_200"]) / result["sma_200"] * 100

    except Exception as e:
        result["_hist_error"] = str(e)

    # --- Earnings info ---
    try:
        t2 = yf.Ticker(ticker)
        cal = t2.calendar
        if cal is not None:
            # calendar can be a dict or DataFrame depending on yfinance version
            earnings_dt = None
            if isinstance(cal, dict):
                ed = cal.get("Earnings Date")
                if ed:
                    if isinstance(ed, (list, tuple)) and len(ed) > 0:
                        earnings_dt = ed[0]
                    else:
                        earnings_dt = ed
            elif pd is not None and isinstance(cal, pd.DataFrame):
                if "Earnings Date" in cal.columns:
                    vals = cal["Earnings Date"].dropna()
                    if len(vals) > 0:
                        earnings_dt = vals.iloc[0]

            if earnings_dt is not None:
                if hasattr(earnings_dt, "date"):
                    earnings_dt = earnings_dt.date()
                elif isinstance(earnings_dt, str):
                    try:
                        earnings_dt = datetime.strptime(earnings_dt, "%Y-%m-%d").date()
                    except Exception:
                        earnings_dt = None

            if earnings_dt is not None:
                result["earnings_date"] = str(earnings_dt)
                delta = (earnings_dt - datetime.utcnow().date()).days
                result["days_to_earnings"] = delta
                result["has_upcoming_earnings"] = 0 <= delta <= 45
    except Exception as e:
        result["_earnings_error"] = str(e)

    return result


@ttl_cache(300)
def fetch_market_context() -> dict:
    """
    Fetch macro market context from ^VIX, SPY, and QQQ.

    Returns a summary dict describing the current market environment.
    Never raises — all errors produce sensible defaults.
    """
    context = {
        "vix_level": None,
        "vix_label": "UNKNOWN",
        "spy_return_20d": None,
        "qqq_return_20d": None,
        "spy_above_sma50": None,
        "qqq_above_sma50": None,
        "market_regime": "NEUTRAL",
        "market_note": "Market context unavailable — proceed with caution.",
    }

    if yf is None or pd is None:
        return context

    try:
        vix_hist = yf.download("^VIX", period="5d", interval="1d", progress=False, auto_adjust=True)
        if vix_hist is not None and not vix_hist.empty:
            if isinstance(vix_hist.columns, pd.MultiIndex):
                vix_hist.columns = vix_hist.columns.get_level_values(0)
            vix_close = vix_hist["Close"].dropna()
            if len(vix_close) > 0:
                vix = float(vix_close.iloc[-1])
                context["vix_level"] = vix
                if vix > 35:
                    context["vix_label"] = "EXTREME"
                elif vix > 28:
                    context["vix_label"] = "HIGH"
                elif vix >= 18:
                    context["vix_label"] = "NORMAL"
                else:
                    context["vix_label"] = "LOW"
    except Exception:
        pass

    def _fetch_etf(symbol):
        try:
            hist = yf.download(symbol, period="3mo", interval="1d", progress=False, auto_adjust=True)
            if hist is None or hist.empty:
                return None, None, None
            if isinstance(hist.columns, pd.MultiIndex):
                hist.columns = hist.columns.get_level_values(0)
            close = hist["Close"].dropna()
            if len(close) < 21:
                return None, None, None
            ret_20d = _pct_change(close.iloc[-1], close.iloc[-21])
            sma50 = _safe_sma(close, min(50, len(close)))
            above_sma50 = bool(float(close.iloc[-1]) > sma50) if sma50 else None
            return ret_20d, above_sma50, float(close.iloc[-1])
        except Exception:
            return None, None, None

    spy_ret, spy_sma, _ = _fetch_etf("SPY")
    qqq_ret, qqq_sma, _ = _fetch_etf("QQQ")

    context["spy_return_20d"] = spy_ret
    context["qqq_return_20d"] = qqq_ret
    context["spy_above_sma50"] = spy_sma
    context["qqq_above_sma50"] = qqq_sma

    # --- Market regime classification ---
    vix = context["vix_level"]
    vix_label = context["vix_label"]

    if vix_label == "EXTREME":
        regime = "STRESSED"
    elif vix_label == "HIGH":
        regime = "RISK_OFF"
    elif vix_label == "LOW" and spy_ret is not None and spy_ret > 0 and spy_sma:
        regime = "RISK_ON"
    elif vix_label == "NORMAL":
        if spy_sma and qqq_sma:
            regime = "RISK_ON" if (spy_sma and qqq_sma) else "NEUTRAL"
        else:
            regime = "NEUTRAL"
    else:
        regime = "NEUTRAL"

    context["market_regime"] = regime

    # --- Market note ---
    vix_str = f"{vix:.1f}" if vix is not None else "unknown"
    spy_str = f"{spy_ret * 100:+.1f}%" if spy_ret is not None else "N/A"
    qqq_str = f"{qqq_ret * 100:+.1f}%" if qqq_ret is not None else "N/A"

    notes = {
        "RISK_ON": (
            f"Markets appear broadly constructive. VIX is at {vix_str} (low), "
            f"SPY 20-day return is {spy_str}, and QQQ is {qqq_str}. "
            "This environment may favour directional or premium-selling setups worth studying."
        ),
        "NEUTRAL": (
            f"Markets are in a mixed state. VIX sits at {vix_str}, "
            f"SPY 20-day return is {spy_str}. "
            "Neutral or range-bound strategies may be worth studying in this environment."
        ),
        "RISK_OFF": (
            f"Market conditions appear cautious. VIX is elevated at {vix_str}. "
            f"SPY 20-day return is {spy_str}. "
            "Premium is more expensive, and options risk is higher than normal."
        ),
        "STRESSED": (
            f"Markets are showing stress. VIX is very high at {vix_str}. "
            "Options premium is expensive across the board. "
            "Avoid new setups unless you have a clear thesis and defined risk."
        ),
    }
    context["market_note"] = notes.get(regime, "Market context unavailable.")

    return context
