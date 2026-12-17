from __future__ import annotations

import yfinance as yf
import pandas as pd
from typing import Optional

from .utils import safe_float, safe_str, safe_int
from app.shared.parallel import ttl_cache


class YFinanceSource:
    _SHARED: dict = {}

    @classmethod
    def shared(cls, ticker: str) -> "YFinanceSource":
        """One source per ticker for 5 minutes, so the research steps reuse info/history."""
        import time
        key = ticker.upper()
        hit = cls._SHARED.get(key)
        if hit and time.time() - hit[0] < 300:
            return hit[1]
        src = cls(key)
        cls._SHARED[key] = (time.time(), src)
        return src

    def __init__(self, ticker: str):
        self.ticker = ticker.upper()
        self._ticker_obj = None
        self._info = None
        self._hist_cache: dict = {}

    def _get_ticker_obj(self):
        if self._ticker_obj is None:
            self._ticker_obj = yf.Ticker(self.ticker)
        return self._ticker_obj

    def get_info(self) -> dict:
        if self._info is None:
            try:
                self._info = self._get_ticker_obj().info or {}
            except Exception:
                self._info = {}
        return self._info

    def get_history(self, period: str = "1y", interval: str = "1d") -> pd.DataFrame:
        cache_key = f"{period}_{interval}"
        if cache_key not in self._hist_cache:
            try:
                df = self._get_ticker_obj().history(period=period, interval=interval)
                self._hist_cache[cache_key] = df if df is not None else pd.DataFrame()
            except Exception:
                self._hist_cache[cache_key] = pd.DataFrame()
        return self._hist_cache[cache_key]

    def get_options_dates(self) -> list:
        try:
            dates = self._get_ticker_obj().options
            return list(dates) if dates else []
        except Exception:
            return []

    def get_earnings_calendar(self) -> dict:
        try:
            cal = self._get_ticker_obj().calendar
            if isinstance(cal, dict):
                return cal
            return {}
        except Exception:
            return {}

    def get_quarterly_financials(self) -> pd.DataFrame:
        try:
            df = self._get_ticker_obj().quarterly_financials
            return df if df is not None else pd.DataFrame()
        except Exception:
            return pd.DataFrame()


@ttl_cache(900)
def fetch_all(ticker: str) -> dict:
    src = YFinanceSource.shared(ticker)
    info = src.get_info()
    hist_1y = src.get_history(period="1y", interval="1d")
    if hist_1y is not None and not hist_1y.empty:  # 60 calendar days, sliced instead of a second request
        cutoff = hist_1y.index.max() - pd.Timedelta(days=60)
        hist_60d = hist_1y[hist_1y.index > cutoff]
    else:
        hist_60d = src.get_history(period="60d", interval="1d")

    result: dict = {}

    # Identity
    result["ticker"] = ticker.upper()
    result["long_name"] = safe_str(info.get("longName") or info.get("shortName"), ticker.upper())
    result["sector"]   = safe_str(info.get("sector"), "")
    result["industry"] = safe_str(info.get("industry"), "")
    try:
        from app.shared.universe import fill_my_sector
        result = fill_my_sector(ticker.upper(), result)
    except Exception:
        pass
    result["country"] = safe_str(info.get("country"), "")
    result["currency"] = safe_str(info.get("currency"), "USD")
    result["exchange"] = safe_str(info.get("exchange"), "")
    result["long_business_summary"] = safe_str(info.get("longBusinessSummary"), "")

    # Price
    current_price = (
        safe_float(info.get("currentPrice"))
        or safe_float(info.get("regularMarketPrice"))
        or safe_float(info.get("previousClose"))
    )
    result["current_price"] = current_price

    prev_close = safe_float(info.get("regularMarketPreviousClose")) or safe_float(info.get("previousClose"))
    result["prev_close"] = prev_close

    if current_price and prev_close and prev_close != 0:
        result["daily_return_pct"] = (current_price - prev_close) / prev_close * 100.0
    else:
        result["daily_return_pct"] = None

    result["market_cap"] = safe_float(info.get("marketCap"))
    result["beta"] = safe_float(info.get("beta"))
    result["fifty_two_week_high"] = safe_float(info.get("fiftyTwoWeekHigh"))
    result["fifty_two_week_low"] = safe_float(info.get("fiftyTwoWeekLow"))
    result["shares_outstanding"] = safe_float(info.get("sharesOutstanding"))

    # 52-week distance
    try:
        if current_price and result["fifty_two_week_high"] and result["fifty_two_week_high"] > 0:
            result["pct_from_52w_high"] = (current_price - result["fifty_two_week_high"]) / result["fifty_two_week_high"] * 100.0
        else:
            result["pct_from_52w_high"] = None
    except Exception:
        result["pct_from_52w_high"] = None

    try:
        if current_price and result["fifty_two_week_low"] and result["fifty_two_week_low"] > 0:
            result["pct_from_52w_low"] = (current_price - result["fifty_two_week_low"]) / result["fifty_two_week_low"] * 100.0
        else:
            result["pct_from_52w_low"] = None
    except Exception:
        result["pct_from_52w_low"] = None

    # Fundamentals — Growth
    result["total_revenue"] = safe_float(info.get("totalRevenue"))
    result["revenue_growth"] = safe_float(info.get("revenueGrowth"))
    result["earnings_growth"] = safe_float(info.get("earningsGrowth"))
    result["trailing_eps"] = safe_float(info.get("trailingEps"))
    result["forward_eps"] = safe_float(info.get("forwardEps"))

    # Margins
    result["gross_margins"] = safe_float(info.get("grossMargins"))
    result["operating_margins"] = safe_float(info.get("operatingMargins"))
    result["profit_margins"] = safe_float(info.get("profitMargins"))

    # Returns
    result["return_on_equity"] = safe_float(info.get("returnOnEquity"))
    result["return_on_assets"] = safe_float(info.get("returnOnAssets"))

    # Cash
    result["free_cashflow"] = safe_float(info.get("freeCashflow"))
    result["operating_cashflow"] = safe_float(info.get("operatingCashflow"))

    # Balance sheet
    result["total_cash"] = safe_float(info.get("totalCash"))
    result["total_debt"] = safe_float(info.get("totalDebt"))
    result["debt_to_equity"] = safe_float(info.get("debtToEquity"))
    result["current_ratio"] = safe_float(info.get("currentRatio"))
    result["quick_ratio"] = safe_float(info.get("quickRatio"))

    # Valuation
    result["trailing_pe"] = safe_float(info.get("trailingPE"))
    result["forward_pe"] = safe_float(info.get("forwardPE"))
    result["peg_ratio"] = safe_float(info.get("pegRatio"))
    result["price_to_book"] = safe_float(info.get("priceToBook"))
    result["price_to_sales"] = safe_float(info.get("priceToSalesTrailing12Months"))
    result["ev_to_ebitda"] = safe_float(info.get("enterpriseToEbitda"))

    # Dividend
    result["dividend_yield"] = safe_float(info.get("dividendYield"))
    result["payout_ratio"] = safe_float(info.get("payoutRatio"))

    # Analyst
    result["target_mean_price"] = safe_float(info.get("targetMeanPrice"))
    result["analyst_count"] = safe_int(info.get("numberOfAnalystOpinions"))

    # Recent quarterly change monitor (when Yahoo supplies comparable periods).
    result["quarterly_changes"] = []
    try:
        qf = src.get_quarterly_financials()
        if qf is not None and not qf.empty and qf.shape[1] >= 2:
            latest_col, prior_col = qf.columns[0], qf.columns[1]
            for label, candidates in [
                ("Revenue", ["Total Revenue"]),
                ("Operating income", ["Operating Income"]),
                ("Net income", ["Net Income"]),
            ]:
                row = next((name for name in candidates if name in qf.index), None)
                if row is None:
                    continue
                latest = safe_float(qf.loc[row, latest_col])
                prior = safe_float(qf.loc[row, prior_col])
                if latest is None or prior is None:
                    continue
                change = (latest / abs(prior) - 1) * 100 if prior else None
                result["quarterly_changes"].append({
                    "Metric": label, "Latest quarter": latest, "Prior quarter": prior,
                    "Change %": round(change, 1) if change is not None else None,
                })
    except Exception:
        pass

    # History reference
    result["_hist_1y"] = hist_1y
    result["_hist_60d"] = hist_60d

    return result
