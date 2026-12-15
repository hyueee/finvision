from __future__ import annotations
import pandas as pd
import yfinance as yf
from .utils import safe_float, safe_str
from app.shared.parallel import ttl_cache


class YFinanceSource:
    """Wrapper around yfinance for safe data extraction."""

    def __init__(self, ticker: str):
        self.ticker = ticker.upper()
        self._ticker_obj = yf.Ticker(self.ticker)
        self._info: dict = {}

    def _load_info(self) -> dict:
        if not self._info:
            try:
                self._info = self._ticker_obj.info or {}
            except Exception:
                self._info = {}
        return self._info

    def get_info(self) -> dict:
        return self._load_info()

    def get_history(self, period: str = "1y") -> pd.DataFrame:
        try:
            hist = self._ticker_obj.history(period=period, auto_adjust=True)
            return hist if hist is not None and not hist.empty else pd.DataFrame()
        except Exception:
            return pd.DataFrame()


@ttl_cache(900)
def fetch_all(ticker: str) -> dict:
    """
    Fetch all relevant data for a given ticker from Yahoo Finance.
    Returns a flat dict with safe values (None when data is unavailable).
    """
    src = YFinanceSource(ticker)
    info = src.get_info()
    data: dict = {}

    # --- Identity ---
    data["ticker"] = ticker.upper()

    try:
        data["long_name"] = info.get("longName") or info.get("shortName") or ticker.upper()
    except Exception:
        data["long_name"] = ticker.upper()

    for field_name, key in [
        ("sector", "sector"),
        ("industry", "industry"),
        ("country", "country"),
        ("currency", "currency"),
        ("exchange", "exchange"),
    ]:
        try:
            data[field_name] = safe_str(info.get(key), default="")
        except Exception:
            data[field_name] = ""

    try:
        data["long_business_summary"] = safe_str(info.get("longBusinessSummary"), default="")
    except Exception:
        data["long_business_summary"] = ""

    # --- Price ---
    try:
        cp = (
            info.get("currentPrice")
            or info.get("regularMarketPrice")
            or info.get("previousClose")
        )
        data["current_price"] = safe_float(cp)
    except Exception:
        data["current_price"] = None

    try:
        prev = info.get("regularMarketPreviousClose") or info.get("previousClose")
        data["prev_close"] = safe_float(prev)
    except Exception:
        data["prev_close"] = None

    try:
        data["market_cap"] = safe_float(info.get("marketCap"))
    except Exception:
        data["market_cap"] = None

    try:
        data["beta"] = safe_float(info.get("beta"))
    except Exception:
        data["beta"] = None

    try:
        data["high_52w"] = safe_float(info.get("fiftyTwoWeekHigh"))
    except Exception:
        data["high_52w"] = None

    try:
        data["low_52w"] = safe_float(info.get("fiftyTwoWeekLow"))
    except Exception:
        data["low_52w"] = None

    try:
        cp = data.get("current_price")
        pc = data.get("prev_close")
        if cp is not None and pc is not None and pc != 0:
            data["daily_return_pct"] = ((cp - pc) / pc) * 100
        else:
            data["daily_return_pct"] = None
    except Exception:
        data["daily_return_pct"] = None

    # --- Fundamentals ---
    try:
        data["total_revenue"] = safe_float(info.get("totalRevenue"))
    except Exception:
        data["total_revenue"] = None

    try:
        data["revenue_growth"] = safe_float(info.get("revenueGrowth"))
    except Exception:
        data["revenue_growth"] = None

    try:
        data["earnings_growth"] = safe_float(info.get("earningsGrowth"))
    except Exception:
        data["earnings_growth"] = None

    try:
        data["gross_margin"] = safe_float(info.get("grossMargins"))
    except Exception:
        data["gross_margin"] = None

    try:
        data["operating_margin"] = safe_float(info.get("operatingMargins"))
    except Exception:
        data["operating_margin"] = None

    try:
        data["profit_margin"] = safe_float(info.get("profitMargins"))
    except Exception:
        data["profit_margin"] = None

    try:
        data["roe"] = safe_float(info.get("returnOnEquity"))
    except Exception:
        data["roe"] = None

    try:
        data["roa"] = safe_float(info.get("returnOnAssets"))
    except Exception:
        data["roa"] = None

    try:
        data["free_cash_flow"] = safe_float(info.get("freeCashflow"))
    except Exception:
        data["free_cash_flow"] = None

    try:
        data["operating_cash_flow"] = safe_float(info.get("operatingCashflow"))
    except Exception:
        data["operating_cash_flow"] = None

    try:
        data["total_cash"] = safe_float(info.get("totalCash"))
    except Exception:
        data["total_cash"] = None

    try:
        data["total_debt"] = safe_float(info.get("totalDebt"))
    except Exception:
        data["total_debt"] = None

    try:
        data["debt_to_equity"] = safe_float(info.get("debtToEquity"))
    except Exception:
        data["debt_to_equity"] = None

    try:
        data["current_ratio"] = safe_float(info.get("currentRatio"))
    except Exception:
        data["current_ratio"] = None

    try:
        data["quick_ratio"] = safe_float(info.get("quickRatio"))
    except Exception:
        data["quick_ratio"] = None

    # --- Valuation ---
    try:
        data["trailing_pe"] = safe_float(info.get("trailingPE"))
    except Exception:
        data["trailing_pe"] = None

    try:
        data["forward_pe"] = safe_float(info.get("forwardPE"))
    except Exception:
        data["forward_pe"] = None

    try:
        data["peg_ratio"] = safe_float(info.get("pegRatio"))
    except Exception:
        data["peg_ratio"] = None

    try:
        data["price_to_book"] = safe_float(info.get("priceToBook"))
    except Exception:
        data["price_to_book"] = None

    try:
        data["price_to_sales"] = safe_float(info.get("priceToSalesTrailing12Months"))
    except Exception:
        data["price_to_sales"] = None

    try:
        data["ev_to_ebitda"] = safe_float(info.get("enterpriseToEbitda"))
    except Exception:
        data["ev_to_ebitda"] = None

    try:
        data["analyst_target"] = safe_float(info.get("targetMeanPrice"))
    except Exception:
        data["analyst_target"] = None

    try:
        data["analyst_count"] = safe_float(info.get("numberOfAnalystOpinions"))
    except Exception:
        data["analyst_count"] = None

    # --- Dividend & EPS ---
    try:
        data["dividend_yield"] = safe_float(info.get("dividendYield"))
    except Exception:
        data["dividend_yield"] = None

    try:
        data["payout_ratio"] = safe_float(info.get("payoutRatio"))
    except Exception:
        data["payout_ratio"] = None

    try:
        data["trailing_eps"] = safe_float(info.get("trailingEps"))
    except Exception:
        data["trailing_eps"] = None

    try:
        data["forward_eps"] = safe_float(info.get("forwardEps"))
    except Exception:
        data["forward_eps"] = None

    return data


@ttl_cache(900)
def get_history(ticker: str, period: str = "1y") -> pd.DataFrame:
    """Fetch price history for a ticker. Returns empty DataFrame on failure."""
    try:
        src = YFinanceSource(ticker)
        return src.get_history(period=period)
    except Exception:
        return pd.DataFrame()
