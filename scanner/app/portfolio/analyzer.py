"""
Portfolio Risk Analyzer.
Input: list of holdings (ticker, shares, avg_cost).
Output: current value, P&L, sector exposure, correlation, weighted beta, VaR.
"""
import pandas as pd
import numpy as np
from app.shared.data_sources import get_daily_history, get_ticker_info
from app.shared.utils import safe_float


def analyze_portfolio(holdings: list[dict], period: str = "6mo") -> dict:
    """
    holdings: [{"ticker": "AAPL", "shares": 10, "avg_cost": 175.0}, ...]
    Returns comprehensive portfolio analytics dict.
    """
    if not holdings:
        return {}

    positions = []
    returns_data = {}

    for h in holdings:
        ticker   = str(h.get("ticker", "")).strip().upper()
        shares   = safe_float(h.get("shares", 0))
        avg_cost = safe_float(h.get("avg_cost", 0))
        if not ticker or shares <= 0:
            continue

        try:
            info = get_ticker_info(ticker)
            df   = get_daily_history(ticker, period=period)

            current_price = safe_float(info.get("current_price") or
                                       (df["Close"].iloc[-1] if not df.empty else 0))
            sector        = info.get("sector") or "Unknown"
            beta          = safe_float(info.get("beta", 1.0)) or 1.0

            cost_basis    = avg_cost * shares
            market_value  = current_price * shares
            pnl           = market_value - cost_basis
            pnl_pct       = (pnl / cost_basis * 100) if cost_basis > 0 else 0

            positions.append({
                "ticker":        ticker,
                "shares":        shares,
                "avg_cost":      avg_cost,
                "current_price": round(current_price, 2),
                "cost_basis":    round(cost_basis, 2),
                "market_value":  round(market_value, 2),
                "pnl":           round(pnl, 2),
                "pnl_pct":       round(pnl_pct, 2),
                "sector":        sector,
                "beta":          round(beta, 2),
                "weight":        0.0,  # filled after total computed
            })

            if not df.empty and len(df) >= 20:
                returns_data[ticker] = df["Close"].pct_change().dropna()

        except Exception:
            continue

    if not positions:
        return {}

    total_value = sum(p["market_value"] for p in positions)
    total_cost  = sum(p["cost_basis"]   for p in positions)

    # Weights
    for p in positions:
        p["weight"] = round(p["market_value"] / total_value * 100, 1) if total_value > 0 else 0

    # Weighted beta
    port_beta = sum(p["beta"] * p["weight"] / 100 for p in positions)

    # Sector exposure
    sector_exp = {}
    for p in positions:
        sec = p["sector"]
        sector_exp[sec] = sector_exp.get(sec, 0) + p["weight"]

    # Correlation matrix
    corr_matrix = None
    if len(returns_data) >= 2:
        try:
            returns_df = pd.DataFrame(returns_data).dropna()
            corr_matrix = returns_df.corr().round(2)
        except Exception:
            pass

    # Simple VaR (95%, 1-day) — parametric
    port_returns = None
    daily_var_95 = None
    if returns_data:
        try:
            # Portfolio return series: weighted sum of individual returns
            ret_df = pd.DataFrame(returns_data).dropna()
            weights_vec = [p["weight"] / 100 for p in positions if p["ticker"] in ret_df.columns]
            tickers_in_df = [p["ticker"] for p in positions if p["ticker"] in ret_df.columns]
            if len(tickers_in_df) > 0:
                w = pd.Series({t: p["weight"]/100 for p in positions for t in [p["ticker"]] if t in ret_df.columns})
                port_returns_series = (ret_df[tickers_in_df] * w[tickers_in_df]).sum(axis=1)
                daily_var_95 = round(abs(port_returns_series.quantile(0.05)) * total_value, 2)
        except Exception:
            pass

    # Top concentration risk
    top_positions = sorted(positions, key=lambda x: x["weight"], reverse=True)

    return {
        "positions":     positions,
        "total_value":   round(total_value, 2),
        "total_cost":    round(total_cost, 2),
        "total_pnl":     round(total_value - total_cost, 2),
        "total_pnl_pct": round((total_value / total_cost - 1) * 100, 2) if total_cost > 0 else 0,
        "port_beta":     round(port_beta, 2),
        "sector_exposure": sector_exp,
        "corr_matrix":   corr_matrix,
        "daily_var_95":  daily_var_95,
        "num_positions": len(positions),
        "top_positions": top_positions[:5],
    }
