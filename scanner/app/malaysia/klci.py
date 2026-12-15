"""
Bursa Malaysia (FBM KLCI) professional analytics.
- KLCI index performance and trend
- Constituent performance vs benchmark
- Sector heatmap (Bursa sectors)
- Bursa-specific financial ratios
"""
import yfinance as yf
import pandas as pd
import numpy as np
from app.shared.utils import safe_float
from app.shared.universe import MY_SECTOR_MAP

KLCI_TICKER = "^KLSE"

# FBM KLCI 30 constituents (approximate, by market cap)
KLCI_30 = [
    "1155.KL", "1023.KL", "1295.KL", "5347.KL", "5183.KL",
    "5225.KL", "6947.KL", "4197.KL", "1961.KL", "3182.KL",
    "4715.KL", "2445.KL", "4863.KL", "6888.KL", "1066.KL",
    "5819.KL", "6033.KL", "5398.KL", "2291.KL", "6012.KL",
    "3816.KL", "5175.KL", "3336.KL", "0166.KL", "4065.KL",
    "4707.KL", "7277.KL", "5109.KL", "1082.KL", "5235.KL",
]

BURSA_SECTORS = {
    "Financial Services": ["1155.KL","1023.KL","1295.KL","5819.KL","1082.KL","1066.KL","1015.KL","2488.KL","5258.KL","1724.KL"],
    "Technology":         ["0166.KL","0097.KL","1996.KL","0208.KL","3867.KL","5005.KL","7204.KL","5296.KL","0138.KL"],
    "Energy & Utilities": ["5347.KL","5183.KL","6033.KL","5681.KL","3816.KL","7277.KL","1619.KL","4677.KL"],
    "Healthcare":         ["5225.KL","7113.KL","5168.KL","7084.KL"],
    "Industrials":        ["4197.KL","5398.KL","3336.KL","2828.KL","6645.KL","3026.KL"],
    "Plantations":        ["2291.KL","1961.KL","2445.KL","4065.KL"],
    "Consumer":           ["4707.KL","6076.KL","2836.KL","5175.KL","5248.KL","0101.KL","1856.KL"],
    "Telecom":            ["6947.KL","6888.KL","6012.KL","4863.KL","5031.KL"],
    "Property & REIT":    ["5211.KL","8664.KL","5148.KL","3182.KL","4715.KL","5109.KL","5127.KL","5235.KL","6599.KL"],
}

MY_NAME_MAP = {
    "1155.KL": "Maybank", "1023.KL": "CIMB", "1295.KL": "Public Bank",
    "5347.KL": "Tenaga", "5183.KL": "PChem", "5225.KL": "IHH Healthcare",
    "6947.KL": "CelcomDigi", "4197.KL": "Sime Darby", "1961.KL": "IOI Corp",
    "3182.KL": "Genting", "4715.KL": "Genting Msia", "2445.KL": "KLK",
    "4863.KL": "TM", "6888.KL": "Axiata", "1066.KL": "RHB Bank",
    "5819.KL": "HL Bank", "6033.KL": "Petronas Gas", "5398.KL": "Gamuda",
    "2291.KL": "SD Plantation", "6012.KL": "Maxis", "3816.KL": "MISC",
    "5175.KL": "MR DIY", "3336.KL": "IJM", "0166.KL": "Inari",
    "4065.KL": "PPB Group", "4707.KL": "Nestle", "7277.KL": "Dialog",
    "5109.KL": "Pavilion REIT", "1082.KL": "HL Financial", "5235.KL": "Sunway REIT",
    "0097.KL": "Vitrox", "1996.KL": "Pentamaster", "5398.KL": "Gamuda",
    "5819.KL": "HL Bank", "1066.KL": "RHB Bank", "5127.KL": "IGB REIT",
    "6599.KL": "Axis REIT", "5211.KL": "Sunway", "8664.KL": "SP Setia",
    "5168.KL": "Hartalega", "7113.KL": "Top Glove",
}


def _rsi(close: pd.Series, n: int = 14) -> float:
    try:
        if len(close) < n + 1: return 50.0
        delta = close.diff()
        gain  = delta.clip(lower=0).ewm(span=n, adjust=False).mean()
        loss  = (-delta.clip(upper=0)).ewm(span=n, adjust=False).mean()
        rs    = gain / loss.replace(0, 1e-9)
        return round(float((100 - 100 / (1 + rs)).iloc[-1]), 1)
    except Exception:
        return 50.0


def fetch_klci_data(period: str = "1y") -> dict:
    """Fetch FBM KLCI index history and key metrics."""
    try:
        hist = yf.Ticker(KLCI_TICKER).history(period=period, interval="1d", auto_adjust=True)
        if hist.empty:
            return {}
        c = hist["Close"]
        latest = float(c.iloc[-1])
        n = len(c)

        yr_c   = c[c.index.year == c.index[-1].year]
        ytd_s  = float(yr_c.iloc[0]) if not yr_c.empty else float(c.iloc[0])

        sma50  = float(c.rolling(50).mean().iloc[-1]) if n >= 50 else None
        sma200 = float(c.rolling(200).mean().iloc[-1]) if n >= 200 else None

        trend = "Uptrend" if (sma50 and latest > sma50) else "Downtrend"
        if sma200:
            if latest > sma200 and sma50 and sma50 > sma200:
                trend = "Strong Uptrend (Golden Cross)"
            elif latest < sma200:
                trend = "Bear Market (Below SMA200)"

        return {
            "level":       round(latest, 2),
            "return_ytd":  round((latest / ytd_s - 1) * 100, 2),
            "return_1m":   round((latest / float(c.iloc[-22]) - 1) * 100, 2) if n >= 22 else 0,
            "return_5d":   round((latest / float(c.iloc[-6])  - 1) * 100, 2) if n >= 6  else 0,
            "return_1y":   round((latest / float(c.iloc[0])   - 1) * 100, 2),
            "sma50":       round(sma50, 2) if sma50 else None,
            "sma200":      round(sma200, 2) if sma200 else None,
            "rsi":         _rsi(c),
            "trend":       trend,
            "history":     hist,
        }
    except Exception:
        return {}


def fetch_constituent_snapshot(tickers: list = None, progress_cb=None) -> pd.DataFrame:
    """Fetch 60-day price data and fundamentals for constituents."""
    if tickers is None:
        tickers = KLCI_30

    try:
        klci_h = yf.Ticker(KLCI_TICKER).history(period="60d", interval="1d", auto_adjust=True)
        klci_ret20 = 0.0
        if not klci_h.empty and len(klci_h) >= 21:
            klci_ret20 = float(klci_h["Close"].iloc[-1] / klci_h["Close"].iloc[-21] - 1) * 100
    except Exception:
        klci_ret20 = 0.0

    rows = []
    for i, ticker in enumerate(tickers):
        if progress_cb:
            progress_cb(i, len(tickers), ticker)
        try:
            t    = yf.Ticker(ticker)
            info = t.info or {}
            hist = t.history(period="60d", interval="1d", auto_adjust=True)
            if hist.empty:
                continue
            c      = hist["Close"]
            price  = float(c.iloc[-1])
            n      = len(c)
            ret5   = (price / float(c.iloc[-6]) - 1) * 100  if n >= 6  else 0
            ret20  = (price / float(c.iloc[-21]) - 1) * 100 if n >= 21 else 0
            ret60  = (price / float(c.iloc[0])   - 1) * 100
            sma50  = float(c.rolling(50).mean().iloc[-1]) if n >= 50 else price

            sector = MY_SECTOR_MAP.get(ticker, info.get("sector", "Unknown"))
            name   = MY_NAME_MAP.get(ticker, info.get("shortName", ticker) or ticker)

            rows.append({
                "ticker":     ticker,
                "name":       name[:20],
                "sector":     sector,
                "price":      round(price, 3),
                "return_5d":  round(ret5, 2),
                "return_20d": round(ret20, 2),
                "return_60d": round(ret60, 2),
                "vs_klci":    round(ret20 - klci_ret20, 2),
                "above_sma50":price > sma50,
                "rsi":        _rsi(c),
                "pe":         safe_float(info.get("trailingPE")) or None,
                "pb":         safe_float(info.get("priceToBook")) or None,
                "div_yield":  round(safe_float(info.get("dividendYield", 0)) * 100, 2),
                "mktcap_b":   round(safe_float(info.get("marketCap", 0)) / 1e9, 2),
                "roe":        round(safe_float(info.get("returnOnEquity", 0)) * 100, 1),
            })
        except Exception:
            pass

    return pd.DataFrame(rows) if rows else pd.DataFrame()


def compute_sector_heatmap(days: int = 20, progress_cb=None) -> pd.DataFrame:
    """Compute average performance by Bursa sector."""
    period = "3mo"
    rows = []
    sector_items = list(BURSA_SECTORS.items())
    total = sum(len(v) for _, v in sector_items)
    done  = 0

    for sector, tickers in sector_items:
        returns = []
        for ticker in tickers:
            if progress_cb:
                progress_cb(done, total, ticker)
            done += 1
            try:
                hist = yf.Ticker(ticker).history(period=period, interval="1d", auto_adjust=True)
                if not hist.empty and len(hist) >= days:
                    c   = hist["Close"]
                    ret = float(c.iloc[-1] / c.iloc[-days] - 1) * 100
                    returns.append(ret)
            except Exception:
                pass

        if returns:
            avg = np.mean(returns)
            rows.append({
                "sector":      sector,
                "avg_return":  round(avg, 2),
                "best":        round(max(returns), 2),
                "worst":       round(min(returns), 2),
                "n":           len(returns),
                "status":      ("LEADING" if avg > 3 else "LAGGING" if avg < -3 else "NEUTRAL"),
            })

    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("avg_return", ascending=False).reset_index(drop=True)
