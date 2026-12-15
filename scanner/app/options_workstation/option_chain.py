"""
option_chain.py — Option chain fetching and liquidity analysis.

All yfinance calls wrapped in try/except. Returns empty DataFrame on failure.
Never emits trade signals.
"""
from datetime import datetime, date

try:
    import yfinance as yf
except ImportError:
    yf = None

try:
    import pandas as pd
except ImportError:
    pd = None

from .config import (
    MIN_OPTION_VOLUME, MIN_OPEN_INTEREST, MAX_SPREAD_PCT, MIN_DTE, MAX_DTE,
)
from .utils import safe_float
from app.shared.parallel import ttl_cache


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _empty_chain() -> "pd.DataFrame":
    """Return an empty DataFrame with the expected chain columns."""
    cols = [
        "contractSymbol", "strike", "bid", "ask", "volume", "openInterest",
        "impliedVolatility", "spread_pct", "moneyness_pct", "expiry", "dte",
        "option_type",
    ]
    if pd is not None:
        return pd.DataFrame(columns=cols)
    return None


def _parse_date(expiry_str: str) -> date | None:
    """Parse a yfinance expiry string (YYYY-MM-DD) into a date object."""
    try:
        return datetime.strptime(expiry_str, "%Y-%m-%d").date()
    except Exception:
        return None


def _dte(expiry_str: str) -> int | None:
    """Return calendar days to expiry from today."""
    d = _parse_date(expiry_str)
    if d is None:
        return None
    delta = (d - datetime.utcnow().date()).days
    return delta


def _process_leg(df: "pd.DataFrame", expiry: str, dte_val: int, option_type: str,
                 current_price: float) -> "pd.DataFrame":
    """
    Clean and enrich one expiry leg (calls or puts).
    """
    if df is None or df.empty:
        return _empty_chain()

    # Rename columns to canonical names
    rename_map = {
        "contractSymbol": "contractSymbol",
        "strike": "strike",
        "bid": "bid",
        "ask": "ask",
        "volume": "volume",
        "openInterest": "openInterest",
        "impliedVolatility": "impliedVolatility",
    }
    # Keep only columns that exist
    keep = {k: v for k, v in rename_map.items() if k in df.columns}
    df = df[list(keep.keys())].copy()
    df = df.rename(columns=keep)

    # Coerce numeric types
    for col in ["strike", "bid", "ask", "volume", "openInterest", "impliedVolatility"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Basic filters
    df = df[df["bid"] > 0].copy()
    df = df[df["volume"] >= MIN_OPTION_VOLUME].copy()
    df = df[df["openInterest"] >= MIN_OPEN_INTEREST].copy()

    if df.empty:
        return _empty_chain()

    # Spread
    mid = (df["bid"] + df["ask"]) / 2
    df["spread_pct"] = (df["ask"] - df["bid"]) / mid.replace(0, float("nan"))
    df = df[df["spread_pct"] <= MAX_SPREAD_PCT].copy()

    # Moneyness
    if current_price and current_price > 0:
        df["moneyness_pct"] = (df["strike"] - current_price).abs() / current_price
    else:
        df["moneyness_pct"] = None

    # Metadata
    df["expiry"] = expiry
    df["dte"] = dte_val
    df["option_type"] = option_type

    return df


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

@ttl_cache(600)
def fetch_option_chain(ticker: str, min_dte: int = MIN_DTE, max_dte: int = MAX_DTE,
                       current_price: float = None) -> "pd.DataFrame":
    """
    Fetch and filter an option chain for a given ticker within the DTE window.

    Parameters
    ----------
    ticker       : stock symbol
    min_dte      : minimum days to expiry (inclusive)
    max_dte      : maximum days to expiry (inclusive)
    current_price: used for moneyness calculation; auto-fetched if None

    Returns
    -------
    pd.DataFrame with filtered calls and puts, or an empty DataFrame on failure.
    """
    if yf is None or pd is None:
        return _empty_chain()

    try:
        t = yf.Ticker(ticker)

        # Auto-fetch price for moneyness if not supplied
        if current_price is None:
            try:
                info = t.info or {}
                current_price = (
                    safe_float(info.get("currentPrice"))
                    or safe_float(info.get("regularMarketPrice"))
                    or safe_float(info.get("previousClose"))
                )
            except Exception:
                current_price = None

        # Available expiry dates
        try:
            expiries = t.options  # tuple of date strings
        except Exception:
            return _empty_chain()

        if not expiries:
            return _empty_chain()

        legs = []
        for expiry in expiries:
            dte_val = _dte(expiry)
            if dte_val is None:
                continue
            if dte_val < min_dte or dte_val > max_dte:
                continue

            try:
                chain = t.option_chain(expiry)
            except Exception:
                continue

            calls = _process_leg(
                getattr(chain, "calls", None), expiry, dte_val, "CALL", current_price
            )
            puts = _process_leg(
                getattr(chain, "puts", None), expiry, dte_val, "PUT", current_price
            )

            if calls is not None and not calls.empty:
                legs.append(calls)
            if puts is not None and not puts.empty:
                legs.append(puts)

        if not legs:
            return _empty_chain()

        combined = pd.concat(legs, ignore_index=True)
        return combined

    except Exception:
        return _empty_chain()


def get_atm_options(chain_df: "pd.DataFrame", current_price: float) -> dict:
    """
    Find the closest-to-ATM call and put from the chain.

    Returns
    -------
    dict with keys: atm_call, atm_put, avg_iv, best_expiry_dte.
    All values may be None if chain is empty or price is unavailable.
    """
    result = {
        "atm_call": None,
        "atm_put": None,
        "avg_iv": None,
        "best_expiry_dte": None,
    }

    if pd is None or chain_df is None or chain_df.empty:
        return result
    if not current_price or current_price <= 0:
        return result

    try:
        calls = chain_df[chain_df["option_type"] == "CALL"].copy()
        puts = chain_df[chain_df["option_type"] == "PUT"].copy()

        def find_atm(df):
            if df.empty:
                return None
            df = df.copy()
            df["_distance"] = (df["strike"] - current_price).abs()
            row = df.loc[df["_distance"].idxmin()]
            return row.to_dict()

        result["atm_call"] = find_atm(calls)
        result["atm_put"] = find_atm(puts)

        # Average IV from ATM call and put
        ivs = []
        for side in [result["atm_call"], result["atm_put"]]:
            if side:
                iv = safe_float(side.get("impliedVolatility"))
                if iv and iv > 0:
                    ivs.append(iv)
        result["avg_iv"] = sum(ivs) / len(ivs) if ivs else None

        # Best expiry: the DTE with most combined volume
        if "dte" in chain_df.columns and "volume" in chain_df.columns:
            dte_vol = chain_df.groupby("dte")["volume"].sum()
            if not dte_vol.empty:
                result["best_expiry_dte"] = int(dte_vol.idxmax())

    except Exception:
        pass

    return result


def chain_liquidity_summary(chain_df: "pd.DataFrame") -> dict:
    """
    Summarise the liquidity characteristics of the option chain.

    Returns
    -------
    dict with: total_contracts, avg_volume, avg_oi, avg_spread_pct,
               pct_liquid, best_dte, liquidity_score.
    """
    defaults = {
        "total_contracts": 0,
        "avg_volume": 0.0,
        "avg_oi": 0.0,
        "avg_spread_pct": 1.0,
        "pct_liquid": 0.0,
        "best_dte": None,
        "liquidity_score": 0.0,
    }

    if pd is None or chain_df is None or chain_df.empty:
        return defaults

    try:
        total = len(chain_df)
        avg_vol = float(chain_df["volume"].mean()) if "volume" in chain_df.columns else 0.0
        avg_oi = float(chain_df["openInterest"].mean()) if "openInterest" in chain_df.columns else 0.0
        avg_spread = float(chain_df["spread_pct"].mean()) if "spread_pct" in chain_df.columns else 1.0

        # Percent with tight spread (<= 5%)
        if "spread_pct" in chain_df.columns:
            tight = (chain_df["spread_pct"] <= 0.05).sum()
            pct_liquid = float(tight / total * 100) if total > 0 else 0.0
        else:
            pct_liquid = 0.0

        # Best DTE by volume
        best_dte = None
        if "dte" in chain_df.columns and "volume" in chain_df.columns:
            dte_vol = chain_df.groupby("dte")["volume"].sum()
            if not dte_vol.empty:
                best_dte = int(dte_vol.idxmax())

        # Liquidity score (0-100)
        score = 0.0

        # Volume component (40 pts)
        if avg_vol > 1000:
            score += 40
        elif avg_vol > 500:
            score += 30
        elif avg_vol > 100:
            score += 20
        elif avg_vol > 50:
            score += 10

        # OI component (30 pts)
        if avg_oi > 5000:
            score += 30
        elif avg_oi > 1000:
            score += 20
        elif avg_oi > 100:
            score += 10

        # Spread tightness component (30 pts)
        if pct_liquid > 80:
            score += 30
        elif pct_liquid > 60:
            score += 20
        elif pct_liquid > 40:
            score += 10

        return {
            "total_contracts": total,
            "avg_volume": round(avg_vol, 1),
            "avg_oi": round(avg_oi, 1),
            "avg_spread_pct": round(avg_spread * 100, 2),  # expressed as percent (e.g. 3.5%)
            "pct_liquid": round(pct_liquid, 1),
            "best_dte": best_dte,
            "liquidity_score": round(score, 1),
        }

    except Exception:
        return defaults
