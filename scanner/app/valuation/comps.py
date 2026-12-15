"""
Comparable Company Analysis (Trading Comps).
Builds a peer multiples table and derives implied valuation ranges.
"""
import yfinance as yf
import pandas as pd
import numpy as np
from app.shared.utils import safe_float

MULTIPLES = {
    "P/E":      "trailingPE",
    "Fwd P/E":  "forwardPE",
    "P/B":      "priceToBook",
    "P/S":      "priceToSalesTrailing12Months",
    "EV/EBITDA":"enterpriseToEbitda",
    "EV/Rev":   "enterpriseToRevenue",
}


def _fetch(ticker: str) -> dict:
    try:
        return yf.Ticker(ticker).info or {}
    except Exception:
        return {}


def _get_peers(ticker: str, sector: str) -> list:
    """Derive a reasonable peer list. Prefer research module if available."""
    try:
        from app.research.peers import get_peers
        return get_peers(ticker, sector)
    except Exception:
        pass
    # Fallback: broad sector sample from universe
    try:
        from app.shared.universe import _US_TECH, _US_FINANCIALS, _US_HEALTHCARE
        sector_lower = sector.lower()
        if "tech" in sector_lower:
            candidates = _US_TECH
        elif "financial" in sector_lower:
            candidates = _US_FINANCIALS
        elif "health" in sector_lower:
            candidates = _US_HEALTHCARE
        else:
            candidates = []
        return [t for t in candidates if t != ticker][:8]
    except Exception:
        return []


def fetch_peer_multiples(tickers: list) -> pd.DataFrame:
    rows = []
    for ticker in tickers:
        info = _fetch(ticker)
        if not info:
            continue
        price  = safe_float(info.get("currentPrice") or info.get("regularMarketPrice", 0))
        mcap   = safe_float(info.get("marketCap", 0))
        fcf    = safe_float(info.get("freeCashflow", 0))
        dy     = safe_float(info.get("dividendYield", 0)) * 100

        row = {
            "ticker": ticker,
            "name":   (info.get("shortName", ticker) or ticker)[:22],
            "price":  round(price, 2),
            "mktcap_b": round(mcap / 1e9, 1),
            "sector": info.get("sector", "")[:20],
            "div_yield": round(dy, 2),
        }
        for label, field in MULTIPLES.items():
            v = safe_float(info.get(field, None))
            row[label] = round(v, 1) if v and v > 0 else None

        # FCF Yield = FCF / Market Cap × 100
        row["FCF Yield"] = round(fcf / mcap * 100, 2) if mcap > 0 and fcf > 0 else None
        rows.append(row)

    return pd.DataFrame(rows) if rows else pd.DataFrame()


def build_comps(ticker: str) -> dict:
    """
    Full comps analysis:
    1. Fetch target and peer data
    2. Build multiples table with medians
    3. Derive implied prices from each multiple
    4. Return aggregated analysis
    """
    info   = _fetch(ticker)
    if not info:
        return {"error": f"No data for {ticker}"}

    sector = info.get("sector", "")
    peers  = _get_peers(ticker, sector)
    all_t  = [ticker] + [p for p in peers if p != ticker][:9]

    df = fetch_peer_multiples(all_t)
    if df.empty:
        return {"error": "Could not fetch peer data."}

    target_row = df[df["ticker"] == ticker]
    peers_df   = df[df["ticker"] != ticker].copy()

    if target_row.empty:
        return {"error": "Target company data not available."}

    tgt = target_row.iloc[0]

    # Financials for deriving implied price
    price  = safe_float(info.get("currentPrice") or info.get("regularMarketPrice", 0))
    eps    = safe_float(info.get("trailingEps", 0))
    fwd_eps= eps * (1 + safe_float(info.get("earningsGrowth", 0.10)))
    bvps   = safe_float(info.get("bookValue", 0))
    rev    = safe_float(info.get("totalRevenue", 0))
    ebitda = safe_float(info.get("ebitda", 0))
    fcf    = safe_float(info.get("freeCashflow", 0))
    debt   = safe_float(info.get("totalDebt", 0))
    cash   = safe_float(info.get("totalCash", 0))
    shares = safe_float(info.get("sharesOutstanding", 0))
    mcap   = safe_float(info.get("marketCap", 0))

    # Medians from peers
    peer_medians   = {}
    implied_prices = {}
    prem_disc      = {}

    for metric in MULTIPLES.keys():
        if metric not in peers_df.columns:
            continue
        valid = peers_df[metric].dropna()
        valid = valid[valid > 0]
        if len(valid) < 2:
            continue
        median = float(valid.median())
        peer_medians[metric] = round(median, 1)

        # Derive implied equity price
        implied = None
        if metric == "P/E" and eps > 0:
            implied = median * eps
        elif metric == "Fwd P/E" and fwd_eps > 0:
            implied = median * fwd_eps
        elif metric == "P/B" and bvps > 0:
            implied = median * bvps
        elif metric == "P/S" and rev > 0 and shares > 0:
            implied = median * (rev / shares)
        elif metric == "EV/EBITDA" and ebitda > 0 and shares > 0:
            implied_ev = median * ebitda
            implied = (implied_ev - debt + cash) / shares
        elif metric == "EV/Rev" and rev > 0 and shares > 0:
            implied_ev = median * rev
            implied = (implied_ev - debt + cash) / shares

        if implied and implied > 0:
            implied_prices[metric] = round(implied, 2)

        # Premium/discount of target vs peer median
        tgt_val = tgt.get(metric)
        if tgt_val and median > 0 and pd.notna(tgt_val):
            prem_disc[metric] = round((float(tgt_val) / median - 1) * 100, 1)

    # Summary implied price (equal-weighted average)
    avg_implied = float(np.mean(list(implied_prices.values()))) if implied_prices else None
    avg_upside  = ((avg_implied / price - 1) * 100) if avg_implied and price > 0 else None

    # FCF Yield comparison
    if "FCF Yield" in peers_df.columns:
        fy_valid = peers_df["FCF Yield"].dropna()
        fy_valid = fy_valid[fy_valid > 0]
        if len(fy_valid) >= 2:
            peer_medians["FCF Yield"] = round(float(fy_valid.median()), 2)

    return {
        "error": None,
        "ticker": ticker,
        "company_name": info.get("longName", ticker),
        "sector": sector,
        "current_price": price,
        "all_df": df,
        "peers_df": peers_df,
        "peer_medians": peer_medians,
        "implied_prices": implied_prices,
        "avg_implied_price": round(avg_implied, 2) if avg_implied else None,
        "avg_upside_pct": round(avg_upside, 1) if avg_upside else None,
        "premium_discount": prem_disc,
        "peer_count": len(peers_df),
    }
