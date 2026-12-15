"""
Market Breadth indicators — measures the overall health of the market,
not just the index level.

A market can be up while 70% of stocks are falling (breadth divergence).
When breadth and price align, moves are more trustworthy.
"""
import pandas as pd
import numpy as np
from app.shared.data_sources import get_daily_history
from app.shared.utils import safe_float

# Macro tickers for context
MACRO_TICKERS = {
    "SPY": "S&P 500",
    "QQQ": "NASDAQ-100",
    "IWM": "Russell 2000 (Small Cap)",
    "DIA": "Dow Jones 30",
    "^VIX": "VIX (Fear Index)",
    "TLT": "20yr Treasuries",
    "GLD": "Gold",
}

# Sector ETFs for rotation heatmap
SECTOR_ETFS = {
    "XLK":  "Technology",
    "XLF":  "Financials",
    "XLV":  "Healthcare",
    "XLE":  "Energy",
    "XLI":  "Industrials",
    "XLB":  "Materials",
    "XLP":  "Consumer Staples",
    "XLY":  "Consumer Discret.",
    "XLU":  "Utilities",
    "XLRE": "Real Estate",
    "XLC":  "Communication",
}

US_BREADTH_SAMPLE = [
    "AAPL","MSFT","NVDA","GOOGL","META","AMZN","TSLA","AMD","AVGO","INTC",
    "CRM","ADBE","ORCL","CSCO","QCOM","TXN","NOW","IBM","ACN","CTSH",
    "JPM","BAC","GS","MS","C","WFC","V","MA","AXP","SCHW","BLK",
    "JNJ","LLY","UNH","PFE","MRK","ABT","AMGN","GILD","ABBV","REGN",
    "XOM","CVX","COP","OXY","EOG","SLB","HAL","DVN",
    "CAT","DE","HON","GE","RTX","LMT","BA","UNP","UPS",
    "HD","WMT","COST","TGT","NKE","MCD","SBUX","AMZN",
    "NEE","DUK","SO","AEP","XEL","PEG","WEC",
    "PG","KO","PEP","MO","EL","CL","KR",
    "LIN","APD","NEM","FCX","NUE","SHW",
    "SPG","AMT","PLD","EQIX","PSA","DLR",
]


def compute_breadth(symbols: list, period: str = "60d") -> dict:
    """
    Compute market breadth: % of stocks above SMA50 and SMA200,
    advance/decline ratio, new highs/lows.
    Returns dict with breadth metrics.
    """
    above_50 = above_200 = advances = declines = new_highs = new_lows = total = 0

    for sym in symbols:
        try:
            df = get_daily_history(sym, period=period)
            if df.empty or len(df) < 10:
                continue

            close = df["Close"]
            last  = safe_float(close.iloc[-1])
            prev  = safe_float(close.iloc[-2]) if len(close) >= 2 else last

            total += 1
            if last > prev:  advances += 1
            elif last < prev: declines += 1

            if len(close) >= 50:
                s50 = safe_float(close.rolling(50).mean().iloc[-1])
                if last > s50: above_50 += 1

            if len(close) >= 200:
                s200 = safe_float(close.rolling(200).mean().iloc[-1])
                if last > s200: above_200 += 1

            # 52w high/low (approximate from available data)
            h52 = safe_float(close.max())
            l52 = safe_float(close.min())
            if h52 > 0 and last >= h52 * 0.97: new_highs += 1
            if l52 > 0 and last <= l52 * 1.03: new_lows  += 1

        except Exception:
            pass

    if total == 0:
        return {}

    return {
        "total":          total,
        "above_sma50":    above_50,
        "above_sma200":   above_200,
        "pct_above_50":   round(above_50  / total * 100, 1),
        "pct_above_200":  round(above_200 / total * 100, 1),
        "advances":       advances,
        "declines":       declines,
        "ad_ratio":       round(advances / max(declines, 1), 2),
        "new_highs":      new_highs,
        "new_lows":       new_lows,
    }


def compute_sector_rotation(period: str = "6mo") -> pd.DataFrame:
    """
    Compute 5d, 20d, 60d returns for each sector ETF.
    Returns a DataFrame for the heatmap.
    """
    rows = []
    for etf, name in SECTOR_ETFS.items():
        try:
            df = get_daily_history(etf, period=period)
            if df.empty or len(df) < 10:
                continue

            close = df["Close"]
            last  = safe_float(close.iloc[-1])
            prev  = lambda n: safe_float(close.iloc[-(n+1)]) if len(close) >= n+1 else last

            row = {
                "Sector":  name,
                "ETF":     etf,
                "Price":   round(last, 2),
                "1D%":     round((last / prev(1) - 1) * 100, 2) if prev(1) > 0 else 0,
                "5D%":     round((last / prev(5) - 1) * 100, 2) if len(close) >= 6 else 0,
                "20D%":    round((last / prev(20) - 1) * 100, 2) if len(close) >= 21 else 0,
                "60D%":    round((last / prev(60) - 1) * 100, 2) if len(close) >= 61 else 0,
            }
            rows.append(row)
        except Exception:
            pass

    return pd.DataFrame(rows) if rows else pd.DataFrame()


def get_macro_snapshot(period: str = "60d") -> list[dict]:
    """
    Get current price + returns for macro ETFs (SPY, QQQ, VIX, etc.).
    """
    rows = []
    for ticker, name in MACRO_TICKERS.items():
        try:
            df = get_daily_history(ticker, period=period)
            if df.empty or len(df) < 2:
                continue
            close = df["Close"]
            last  = safe_float(close.iloc[-1])
            prev1 = safe_float(close.iloc[-2]) if len(close) >= 2 else last
            prev20 = safe_float(close.iloc[-21]) if len(close) >= 21 else last
            rows.append({
                "name":  name,
                "ticker": ticker,
                "price":  round(last, 2),
                "chg_1d": round((last / prev1  - 1) * 100, 2) if prev1  > 0 else 0,
                "chg_20d": round((last / prev20 - 1) * 100, 2) if prev20 > 0 else 0,
            })
        except Exception:
            pass
    return rows
