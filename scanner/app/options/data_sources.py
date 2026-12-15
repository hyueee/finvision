import pandas as pd
import yfinance as yf
from datetime import date, datetime

from app.shared.utils import safe_float
from app.options.config import SCAN_FILTERS
from app.shared.parallel import ttl_cache


def _dte(expiry_str: str) -> int:
    try:
        expiry = datetime.strptime(expiry_str, "%Y-%m-%d").date()
        return max(0, (expiry - date.today()).days)
    except Exception:
        return 0


def _spread_pct(bid: float, ask: float, last: float) -> float:
    mid = (bid + ask) / 2.0 if bid > 0 and ask > 0 else last
    if mid <= 0:
        return 1.0
    return min((ask - bid) / mid, 1.0)


def _moneyness_pct(strike: float, spot: float) -> float:
    if spot <= 0:
        return 1.0
    return abs(strike - spot) / spot


@ttl_cache(600)
def fetch_option_chain(symbol: str, filters: dict = None) -> pd.DataFrame:
    if filters is None:
        filters = SCAN_FILTERS
    try:
        ticker = yf.Ticker(symbol)
        spot = safe_float(getattr(ticker.fast_info, "last_price", 0))
        if spot <= 0:
            return pd.DataFrame()

        expirations = ticker.options
        if not expirations:
            return pd.DataFrame()

        batches = []
        for expiry in expirations:
            dte = _dte(expiry)
            if not (filters["min_dte"] <= dte <= filters["max_dte"]):
                continue
            try:
                chain = ticker.option_chain(expiry)
            except Exception:
                continue
            for opt_type, raw in [("CALL", chain.calls), ("PUT", chain.puts)]:
                if raw is None or raw.empty:
                    continue
                df = raw.copy()
                df["option_type"] = opt_type
                df["expiry"] = expiry
                df["dte"] = dte
                df["spot_price"] = spot
                df["underlying"] = symbol
                batches.append(df)

        if not batches:
            return pd.DataFrame()

        combined = pd.concat(batches, ignore_index=True)
        return _normalize(combined, filters)

    except Exception:
        return pd.DataFrame()


def _normalize(df: pd.DataFrame, filters: dict) -> pd.DataFrame:
    col_map = {
        "lastPrice": "last_price",
        "openInterest": "open_interest",
        "impliedVolatility": "implied_volatility",
    }
    df = df.rename(columns=col_map)

    for col, default in [
        ("bid", 0.0), ("ask", 0.0), ("last_price", 0.0),
        ("volume", 0.0), ("open_interest", 0.0),
        ("implied_volatility", 0.0), ("strike", 0.0),
    ]:
        if col in df.columns:
            df[col] = df[col].apply(lambda x: safe_float(x, default))
        else:
            df[col] = default

    df["spread_pct"] = df.apply(
        lambda r: _spread_pct(r["bid"], r["ask"], r["last_price"]), axis=1
    )
    df["moneyness_pct"] = df.apply(
        lambda r: _moneyness_pct(r["strike"], r["spot_price"]), axis=1
    )
    df["current_iv"] = df["implied_volatility"]
    df["iv_rank"] = None
    df["iv_percentile"] = None

    df["volume"] = df["volume"].fillna(0)
    df["open_interest"] = df["open_interest"].fillna(0)

    df = df[df["volume"] >= filters["min_volume"]]
    df = df[df["open_interest"] >= filters["min_open_interest"]]
    df = df[df["spread_pct"] <= filters["max_spread_pct"]]
    df = df[df["moneyness_pct"] <= filters["max_moneyness_pct"]]
    df = df[df["implied_volatility"] > 0]

    return df.reset_index(drop=True)
