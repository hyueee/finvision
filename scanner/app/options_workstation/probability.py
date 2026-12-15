"""Simple, educational option probability estimates based on implied volatility."""

import math


def _normal_cdf(value: float) -> float:
    return 0.5 * (1 + math.erf(value / math.sqrt(2)))


def _probability_above(spot: float, strike: float, iv: float, dte: int) -> float | None:
    if spot <= 0 or strike <= 0 or iv <= 0 or dte <= 0:
        return None
    sigma = iv * math.sqrt(dte / 365)
    if sigma <= 0:
        return None
    # Zero-rate lognormal approximation. This is deliberately labelled as an estimate.
    z = (math.log(spot / strike) - .5 * sigma * sigma) / sigma
    return _normal_cdf(z)


def strategy_probability(legs: list[dict], spot: float, iv: float | None) -> dict:
    """Return an approximate expiry condition probability for a selected setup."""
    valid = [leg for leg in legs if leg and leg.get("strike") is not None]
    if not valid or not iv:
        return {"available": False, "message": "Probability estimate needs option legs and implied volatility."}
    dte = int(valid[0].get("dte") or 0)
    short_puts = [leg for leg in valid if leg["action"].startswith("SELL") and leg.get("option_type") == "PUT"]
    short_calls = [leg for leg in valid if leg["action"].startswith("SELL") and leg.get("option_type") == "CALL"]
    buy_calls = [leg for leg in valid if leg["action"].startswith("BUY") and leg.get("option_type") == "CALL"]
    buy_puts = [leg for leg in valid if leg["action"].startswith("BUY") and leg.get("option_type") == "PUT"]

    if short_puts and short_calls:
        low = max(float(leg["strike"]) for leg in short_puts)
        high = min(float(leg["strike"]) for leg in short_calls)
        p_low = _probability_above(spot, low, iv, dte)
        p_high = _probability_above(spot, high, iv, dte)
        if p_low is not None and p_high is not None:
            return {"available": True, "probability": round((p_low - p_high) * 100, 1), "condition": f"stock finishes between ${low:.2f} and ${high:.2f}", "dte": dte}
    if short_puts:
        strike = max(float(leg["strike"]) for leg in short_puts)
        p = _probability_above(spot, strike, iv, dte)
        if p is not None:
            return {"available": True, "probability": round(p * 100, 1), "condition": f"stock finishes above the ${strike:.2f} short put", "dte": dte}
    if short_calls:
        strike = min(float(leg["strike"]) for leg in short_calls)
        p = _probability_above(spot, strike, iv, dte)
        if p is not None:
            return {"available": True, "probability": round((1 - p) * 100, 1), "condition": f"stock finishes below the ${strike:.2f} short call", "dte": dte}
    if buy_calls:
        strike = min(float(leg["strike"]) for leg in buy_calls)
        p = _probability_above(spot, strike, iv, dte)
        if p is not None:
            return {"available": True, "probability": round(p * 100, 1), "condition": f"stock finishes above the ${strike:.2f} call strike", "dte": dte}
    if buy_puts:
        strike = max(float(leg["strike"]) for leg in buy_puts)
        p = _probability_above(spot, strike, iv, dte)
        if p is not None:
            return {"available": True, "probability": round((1 - p) * 100, 1), "condition": f"stock finishes below the ${strike:.2f} put strike", "dte": dte}
    return {"available": False, "message": "No directional strike was available for a probability estimate."}
