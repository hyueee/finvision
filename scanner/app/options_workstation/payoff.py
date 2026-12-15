"""Educational payoff calculations for defined option setups.

Values are per one contract (100 shares). They use quoted mid-prices and are
illustrative only; commissions, assignment, early exercise, and changing IV
before expiry are not included.
"""

from __future__ import annotations

import math

import numpy as np


def _leg_payoff(leg: dict, stock_prices: np.ndarray) -> np.ndarray:
    strike = float(leg.get("strike") or 0)
    bid = float(leg.get("bid") or 0)
    ask = float(leg.get("ask") or 0)
    premium = (bid + ask) / 2
    kind = str(leg.get("option_type", "")).upper()
    action = str(leg.get("action", "")).upper()
    intrinsic = np.maximum(stock_prices - strike, 0) if kind == "CALL" else np.maximum(strike - stock_prices, 0)
    per_share = intrinsic - premium if action.startswith("BUY") else premium - intrinsic
    return per_share * 100


def payoff_profile(legs: list[dict], spot_price: float) -> dict:
    """Calculate an expiry payoff curve, approximate break-evens and risk."""
    valid_legs = [leg for leg in legs if leg and leg.get("strike") is not None]
    if not valid_legs or not spot_price or spot_price <= 0:
        return {"available": False, "message": "Insufficient contract data for a payoff profile."}

    strikes = [float(leg["strike"]) for leg in valid_legs]
    low = max(0.01, min(min(strikes), spot_price) * .65)
    high = max(max(strikes), spot_price) * 1.35
    prices = np.linspace(low, high, 201)
    pnl = sum((_leg_payoff(leg, prices) for leg in valid_legs), np.zeros_like(prices))

    crossings = []
    for i in range(len(prices) - 1):
        if pnl[i] == 0:
            crossings.append(prices[i])
        elif pnl[i] * pnl[i + 1] < 0:
            ratio = abs(pnl[i]) / (abs(pnl[i]) + abs(pnl[i + 1]))
            crossings.append(prices[i] + (prices[i + 1] - prices[i]) * ratio)
    break_evens = []
    for price in crossings:
        if not break_evens or abs(price - break_evens[-1]) > .05:
            break_evens.append(round(float(price), 2))

    max_profit = float(np.max(pnl))
    max_loss = float(np.min(pnl))
    return {
        "available": True,
        "stock_prices": prices,
        "pnl": pnl,
        "break_evens": break_evens,
        "max_profit": None if max_profit > 100000 else round(max_profit, 2),
        "max_loss": None if max_loss < -100000 else round(abs(max_loss), 2),
        "pnl_at_spot": round(float(np.interp(spot_price, prices, pnl)), 2),
        "message": "At-expiry estimate using current quoted mid-prices; excludes fees, assignment, and changes in implied volatility.",
    }


def contracts_for_risk(max_loss: float | None, risk_budget: float) -> int | None:
    """Return maximum whole contracts for a user-defined loss budget."""
    if max_loss is None or not math.isfinite(max_loss) or max_loss <= 0 or risk_budget <= 0:
        return None
    return max(0, int(risk_budget // max_loss))
