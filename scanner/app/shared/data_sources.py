import yfinance as yf
import pandas as pd
import datetime
from app.shared.utils import safe_float, safe_str
from app.shared.parallel import ttl_cache
from app.shared.marketdata import disk_cache


@ttl_cache(3600)
def get_short_interest(symbol: str) -> dict:
    """Fetch short interest data from yfinance .info."""
    try:
        info = yf.Ticker(symbol).info
        short_pct  = safe_float(info.get("shortPercentOfFloat", 0)) * 100
        days_cover = safe_float(info.get("shortRatio", 0))
        return {
            "short_pct_float":   round(short_pct, 1),
            "short_days_cover":  round(days_cover, 1),
            "squeeze_candidate": short_pct > 15 and days_cover > 3,
        }
    except Exception:
        return {"short_pct_float": 0.0, "short_days_cover": 0.0, "squeeze_candidate": False}


@ttl_cache(900)
def get_daily_history(symbol: str, period: str = "400d") -> pd.DataFrame:
    from app.shared.marketdata import from_store
    stored = from_store(symbol, period)  # bulk-downloaded by a scan's prescreen
    if stored is not None and not stored.empty:
        return stored
    try:
        df = yf.Ticker(symbol).history(period=period, interval="1d", auto_adjust=True)
        if df is None or df.empty:
            return pd.DataFrame()
        df.index = pd.to_datetime(df.index)
        return df
    except Exception:
        return pd.DataFrame()


@ttl_cache(120)
def get_intraday_history(symbol: str, period: str = "1d", interval: str = "5m") -> pd.DataFrame:
    from app.shared.marketdata import intraday_from_store
    stored = intraday_from_store(symbol, period, interval)
    if stored is not None and not stored.empty:
        return stored
    try:
        df = yf.Ticker(symbol).history(period=period, interval=interval, auto_adjust=True)
        if df is None or df.empty:
            return pd.DataFrame()
        df.index = pd.to_datetime(df.index)
        return df
    except Exception:
        return pd.DataFrame()


@ttl_cache(3600)
@disk_cache("info", 20)
def get_ticker_info(symbol: str) -> dict:
    try:
        info = yf.Ticker(symbol).info
        return info if info else {}
    except Exception:
        return {}


@ttl_cache(3600)
@disk_cache("earnings", 12)
def get_earnings_date(symbol: str) -> tuple:
    try:
        cal = yf.Ticker(symbol).calendar
        if cal is None:
            return None, None
        if isinstance(cal, pd.DataFrame):
            if "Earnings Date" in cal.index:
                val = cal.loc["Earnings Date"]
                if hasattr(val, "iloc"):
                    val = val.iloc[0]
                ed = pd.to_datetime(val, errors="coerce")
                if pd.isnull(ed):
                    return None, None
                delta = (ed.date() - datetime.datetime.now().date()).days
                return ed.strftime("%Y-%m-%d"), delta
        if isinstance(cal, dict):
            ed_raw = cal.get("Earnings Date")
            if ed_raw is None:
                return None, None
            if isinstance(ed_raw, (list, tuple)) and len(ed_raw) > 0:
                ed_raw = ed_raw[0]
            ed = pd.to_datetime(ed_raw, errors="coerce")
            if pd.isnull(ed):
                return None, None
            delta = (ed.date() - datetime.datetime.now().date()).days
            return ed.strftime("%Y-%m-%d"), delta
        return None, None
    except Exception:
        return None, None


def extract_fundamentals(info: dict) -> dict:
    def _pct(key):
        value = safe_float(info.get(key), None)
        return value * 100 if value is not None else None

    def _optional(key):
        return safe_float(info.get(key), None)

    return {
        "company_name": safe_str(info.get("longName") or info.get("shortName")),
        "sector": safe_str(info.get("sector")),
        "industry": safe_str(info.get("industry")),
        "country": safe_str(info.get("country")),
        "currency": safe_str(info.get("currency"), "USD"),
        "current_price": safe_float(info.get("currentPrice") or info.get("regularMarketPrice")),
        "market_cap": _optional("marketCap"),
        "trailing_pe": _optional("trailingPE"),
        "forward_pe": _optional("forwardPE"),
        "peg_ratio": _optional("pegRatio"),
        "price_to_book": _optional("priceToBook"),
        "price_to_sales": _optional("priceToSalesTrailing12Months"),
        "ev_to_ebitda": _optional("enterpriseToEbitda"),
        "dividend_yield": _pct("dividendYield"),
        "payout_ratio": _pct("payoutRatio"),
        "beta": safe_float(info.get("beta"), 1.0),
        "revenue": _optional("totalRevenue"),
        "revenue_growth": _optional("revenueGrowth"),
        "earnings_growth": _optional("earningsGrowth"),
        "gross_margin": _pct("grossMargins"),
        "operating_margin": _pct("operatingMargins"),
        "profit_margin": _pct("profitMargins"),
        "roe": _pct("returnOnEquity"),
        "roa": _pct("returnOnAssets"),
        "free_cash_flow": _optional("freeCashflow"),
        "operating_cash_flow": _optional("operatingCashflow"),
        "total_cash": _optional("totalCash"),
        "total_debt": _optional("totalDebt"),
        "debt_to_equity": _optional("debtToEquity"),
        "current_ratio": _optional("currentRatio"),
        "quick_ratio": _optional("quickRatio"),
        "eps_trailing": _optional("trailingEps"),
        "eps_forward": _optional("forwardEps"),
        "high_52w": _optional("fiftyTwoWeekHigh"),
        "low_52w": _optional("fiftyTwoWeekLow"),
        "enterprise_value": _optional("enterpriseValue"),
        "ebit": _optional("ebit"),
        "operating_income": _optional("operatingIncome"),
        "net_income": _optional("netIncomeToCommon"),
        "total_assets": _optional("totalAssets"),
        "current_liabilities": _optional("totalCurrentLiabilities"),
        "analyst_target_mean": _optional("targetMeanPrice"),
        "analyst_opinions": _optional("numberOfAnalystOpinions"),
        # Explicit aliases used by the financial-health layer.
        "target_mean_price": _optional("targetMeanPrice"),
        "number_of_analyst_opinions": _optional("numberOfAnalystOpinions"),
        "shares_outstanding": _optional("sharesOutstanding"),
    }
