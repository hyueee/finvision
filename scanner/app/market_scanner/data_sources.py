import logging
from typing import Optional, Callable
import pandas as pd
from app.shared.parallel import parallel_map, attach_report

from app.market_scanner.utils import safe_float, safe_str, batch_list
from app.market_scanner.indicators import (
    compute_sma, compute_ema, compute_rsi, compute_atr,
    compute_returns, compute_volume_ratio,
)
from app.market_scanner.cache import load_ticker_cache, save_ticker_cache, is_cached_today

log = logging.getLogger(__name__)


def fetch_ticker_data(ticker: str, market: str = "US", hist_override: "pd.DataFrame | None" = None) -> dict:
    """
    Fetch fundamental + technical data for a single ticker.
    If hist_override is provided (pre-downloaded in batch), skip the individual download.
    """
    return _fetch_ticker_data_inner(ticker, market, hist_override)


def _fetch_ticker_data_inner(ticker: str, market: str = "US", hist_override: "pd.DataFrame | None" = None) -> dict:
    """Core implementation — separated so batch_fetch can pass hist_override."""
    import yfinance as yf

    data: dict = {
        "ticker": ticker,
        "market": market,
    }

    # --- Info ---
    info = {}
    try:
        yf_ticker = yf.Ticker(ticker)
        info = yf_ticker.info or {}
    except Exception as e:
        log.debug(f"[{ticker}] info fetch failed: {e}")

    # Identity
    data["company_name"] = safe_str(info.get("longName") or info.get("shortName"), ticker)
    data["sector"]       = safe_str(info.get("sector"), "")
    data["industry"]     = safe_str(info.get("industry"), "")
    # MY stocks often return empty sector/industry — fill from curated map
    try:
        from app.shared.universe import fill_my_sector
        data = fill_my_sector(ticker, data)
    except Exception:
        pass
    if not data["sector"]:  data["sector"]   = "Unknown"
    if not data["industry"]: data["industry"] = "Unknown"
    data["currency"]     = safe_str(info.get("currency"), "USD" if market == "US" else "MYR")
    data["exchange"]     = safe_str(info.get("exchange"), "")

    # Price data
    data["current_price"]  = safe_float(info.get("currentPrice") or info.get("regularMarketPrice"))
    data["prev_close"]     = safe_float(info.get("previousClose") or info.get("regularMarketPreviousClose"))
    data["market_cap"]     = safe_float(info.get("marketCap"))
    data["beta"]           = safe_float(info.get("beta"))
    data["high_52w"]       = safe_float(info.get("fiftyTwoWeekHigh"))
    data["low_52w"]        = safe_float(info.get("fiftyTwoWeekLow"))
    data["volume"]         = safe_float(info.get("volume") or info.get("regularMarketVolume"))
    data["avg_volume_20d"] = safe_float(info.get("averageVolume"))
    data["avg_volume_50d"] = safe_float(info.get("averageVolume10days") or info.get("averageDailyVolume10Day"))

    # Daily return
    if data["current_price"] and data["prev_close"] and data["prev_close"] != 0:
        data["daily_return_pct"] = ((data["current_price"] - data["prev_close"]) / abs(data["prev_close"])) * 100
    else:
        data["daily_return_pct"] = None

    # Fundamentals
    def _pct_fix(raw_val) -> Optional[float]:
        """yfinance returns margins as 0.xx, convert to xx if less than 5."""
        v = safe_float(raw_val)
        if v is None:
            return None
        return v * 100 if abs(v) < 5 else v

    data["trailing_pe"]      = safe_float(info.get("trailingPE"))
    data["forward_pe"]       = safe_float(info.get("forwardPE"))
    data["peg_ratio"]        = safe_float(info.get("pegRatio") or info.get("trailingPegRatio"))
    data["price_to_sales"]   = safe_float(info.get("priceToSalesTrailing12Months"))
    data["price_to_book"]    = safe_float(info.get("priceToBook"))
    data["ev_to_ebitda"]     = safe_float(info.get("enterpriseToEbitda"))
    data["gross_margin"]     = _pct_fix(info.get("grossMargins"))
    data["operating_margin"] = _pct_fix(info.get("operatingMargins"))
    data["profit_margin"]    = _pct_fix(info.get("profitMargins"))
    data["revenue_growth"]   = _pct_fix(info.get("revenueGrowth"))
    data["earnings_growth"]  = _pct_fix(info.get("earningsGrowth"))
    data["debt_to_equity"]   = safe_float(info.get("debtToEquity"))
    data["total_cash"]       = safe_float(info.get("totalCash"))
    data["total_debt"]       = safe_float(info.get("totalDebt"))
    data["free_cash_flow"]   = safe_float(info.get("freeCashflow"))
    data["operating_cash_flow"] = safe_float(info.get("operatingCashflow"))
    data["dividend_yield"]   = _pct_fix(info.get("dividendYield"))
    data["payout_ratio"]     = _pct_fix(info.get("payoutRatio"))
    data["roe"]              = _pct_fix(info.get("returnOnEquity"))
    data["roa"]              = _pct_fix(info.get("returnOnAssets"))

    # Earnings
    data["earnings_date"]         = None
    data["days_to_earnings"]      = None
    data["has_upcoming_earnings"] = False
    try:
        from datetime import date
        cal = yf_ticker.calendar
        if cal is not None and not cal.empty:
            if hasattr(cal, "columns"):
                if "Earnings Date" in cal.columns:
                    ed = cal["Earnings Date"].iloc[0]
                elif "Earnings High" in cal.index:
                    ed = None
                else:
                    ed = None
            elif isinstance(cal, dict):
                ed = cal.get("Earnings Date")
                if isinstance(ed, list) and ed:
                    ed = ed[0]
            else:
                ed = None
            if ed is not None:
                try:
                    import pandas as pd_inner
                    ed_ts = pd_inner.Timestamp(ed)
                    today = pd_inner.Timestamp(date.today())
                    days_to = (ed_ts - today).days
                    data["earnings_date"] = str(ed_ts.date())
                    data["days_to_earnings"] = int(days_to)
                    data["has_upcoming_earnings"] = 0 <= days_to <= 30
                except Exception:
                    pass
    except Exception as e:
        log.debug(f"[{ticker}] earnings date fetch failed: {e}")

    # --- Historical data: use pre-downloaded batch history if available ---
    hist = pd.DataFrame()
    if hist_override is not None and not hist_override.empty:
        hist = hist_override
    else:
        try:
            hist = yf.download(
                ticker,
                period="1y",
                interval="1d",
                auto_adjust=True,
                progress=False,
            )
        except Exception as e:
            log.debug(f"[{ticker}] history fetch failed: {e}")

    data = _compute_technicals_from_hist(data, hist)

    # Defaults for missing technical fields
    for field in [
        "return_5d_pct", "return_20d_pct", "return_60d_pct", "return_1y_pct",
        "sma_20", "sma_50", "sma_200", "ema_21", "rsi_14", "atr_14",
        "pct_vs_sma50", "pct_vs_sma200", "high_20d", "low_20d",
        "pct_from_20d_high", "pct_from_52w_high", "pct_from_52w_low",
        "volume_ratio", "avg_volume_20d",
    ]:
        if field not in data:
            data[field] = None

    return data


def _batch_download_histories(tickers: list, period: str = "1y") -> dict:
    """
    Download price histories for multiple tickers in one yf.download() call.
    Returns dict: ticker -> DataFrame (OHLCV). Empty DF for tickers that failed.
    yf.download accepts space-separated tickers and returns a MultiIndex DataFrame.
    """
    import yfinance as yf
    histories: dict = {t: pd.DataFrame() for t in tickers}
    if not tickers:
        return histories

    # Download in chunks of 100 to avoid URL length limits
    CHUNK = 100
    for chunk in batch_list(tickers, CHUNK):
        try:
            raw = yf.download(
                " ".join(chunk),
                period=period,
                interval="1d",
                auto_adjust=True,
                progress=False,
                group_by="ticker",
                threads=True,
            )
            if raw.empty:
                continue
            # Single ticker: flat columns; multiple: MultiIndex (field, ticker)
            if isinstance(raw.columns, pd.MultiIndex):
                for t in chunk:
                    try:
                        hist = raw[t].dropna(how="all")
                        if not hist.empty:
                            histories[t] = hist
                    except KeyError:
                        pass
            else:
                # Only one ticker in chunk
                if len(chunk) == 1:
                    histories[chunk[0]] = raw.dropna(how="all")
        except Exception as e:
            log.warning(f"Batch history download failed for chunk: {e}")

    return histories


def _compute_technicals_from_hist(data: dict, hist: pd.DataFrame) -> dict:
    """Fill technical fields into data dict from a pre-fetched history DataFrame."""
    if hist is None or hist.empty:
        return data
    try:
        if isinstance(hist.columns, pd.MultiIndex):
            hist.columns = [c[0] for c in hist.columns]
        close  = hist["Close"].dropna()
        volume = hist["Volume"].dropna() if "Volume" in hist.columns else pd.Series(dtype=float)
        high   = hist["High"].dropna()   if "High"   in hist.columns else pd.Series(dtype=float)
        low    = hist["Low"].dropna()    if "Low"    in hist.columns else pd.Series(dtype=float)

        data["return_5d_pct"]  = compute_returns(close, 5)
        data["return_20d_pct"] = compute_returns(close, 20)
        data["return_60d_pct"] = compute_returns(close, 60)
        data["return_1y_pct"]  = compute_returns(close, 252) or compute_returns(close, len(close) - 1)
        data["sma_20"]  = compute_sma(close, 20)
        data["sma_50"]  = compute_sma(close, 50)
        data["sma_200"] = compute_sma(close, 200)
        data["ema_21"]  = compute_ema(close, 21)
        data["rsi_14"]  = compute_rsi(close, 14)
        data["atr_14"]  = compute_atr(high, low, close, 14)

        cp = data.get("current_price") or (float(close.iloc[-1]) if len(close) > 0 else None)
        for sma_key, sma_val in [("sma_50", data.get("sma_50")), ("sma_200", data.get("sma_200"))]:
            pct_key = f"pct_vs_{sma_key}"
            if cp and sma_val and sma_val != 0:
                data[pct_key] = ((cp - sma_val) / sma_val) * 100
            else:
                data[pct_key] = None

        w20 = close.tail(20)
        data["high_20d"] = float(w20.max()) if len(w20) > 0 else None
        data["low_20d"]  = float(w20.min()) if len(w20) > 0 else None

        if cp and data.get("high_20d") and data["high_20d"] != 0:
            data["pct_from_20d_high"] = ((cp - data["high_20d"]) / data["high_20d"]) * 100
        if cp and data.get("high_52w") and data["high_52w"] != 0:
            data["pct_from_52w_high"] = ((cp - data["high_52w"]) / data["high_52w"]) * 100
        if cp and data.get("low_52w") and data["low_52w"] != 0:
            data["pct_from_52w_low"] = ((cp - data["low_52w"]) / data["low_52w"]) * 100

        if len(volume) >= 20:
            avg_20 = float(volume.tail(20).mean())
            data["avg_volume_20d"] = data.get("avg_volume_20d") or avg_20
            data["volume_ratio"]   = float(volume.iloc[-1]) / avg_20 if avg_20 > 0 else None
        if len(volume) >= 50:
            data["avg_volume_50d"] = data.get("avg_volume_50d") or float(volume.tail(50).mean())

    except Exception as e:
        log.debug(f"[{data.get('ticker')}] technicals failed: {e}")
    return data


def batch_fetch(
    tickers: list,
    market: str,
    progress_cb: Optional[Callable] = None,
    use_cache: bool = True,
) -> pd.DataFrame:
    """
    Batch-fetch ticker data efficiently:
    1. Return cached tickers instantly (no network call)
    2. Pre-download all remaining price histories in one batched yf.download() call
    3. Fetch per-ticker fundamentals (info) individually — no batch API for this
    """
    results = []
    total   = len(tickers)
    need_fetch: list = []

    # Pass 1: serve from cache
    for i, ticker in enumerate(tickers):
        if use_cache and is_cached_today(ticker):
            cached = load_ticker_cache(ticker)
            if cached:
                results.append(cached)
                if progress_cb:
                    progress_cb(i + 1, total, f"{ticker} (cached)")
                continue
        need_fetch.append(ticker)

    if not need_fetch:
        return pd.DataFrame(results) if results else pd.DataFrame()

    # Pass 2: batch download all price histories at once
    if progress_cb:
        progress_cb(len(results), total, f"Batch downloading {len(need_fetch)} price histories...")
    histories = _batch_download_histories(need_fetch)

    # Pass 3: per-ticker info fetch + combine with pre-downloaded history
    offset = len(results)

    def _one(ticker):
        row = _fetch_ticker_data_inner(ticker, market, hist_override=histories.get(ticker, pd.DataFrame()))
        if use_cache:
            try:
                save_ticker_cache(ticker, row)
            except Exception:
                pass
        return row

    fetched, report = parallel_map(
        _one, need_fetch,
        (lambda done, _n, label: progress_cb(offset + done, total, label)) if progress_cb else None,
    )
    for t, err in report.failed.items():
        log.warning(f"[{t}] skipped: {err}")
    results.extend(fetched)
    out = pd.DataFrame(results) if results else pd.DataFrame()
    return attach_report(out, report)
