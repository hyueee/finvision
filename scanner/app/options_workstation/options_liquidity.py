"""
options_liquidity.py — Scoring functions for stock and options liquidity.

All scores return values in the 0-100 range.
"""
from .utils import safe_float, clamp


def score_stock_liquidity(data: dict) -> float:
    """
    Score stock-level liquidity based on average daily volume and market cap.

    Returns a score from 0 to 100 (capped).
    """
    avg_vol = safe_float(data.get("avg_volume"), 0)
    market_cap = safe_float(data.get("market_cap"), 0)

    # Base volume score
    if avg_vol > 2_000_000:
        score = 100.0
    elif avg_vol > 1_000_000:
        score = 80.0
    elif avg_vol > 500_000:
        score = 60.0
    elif avg_vol > 200_000:
        score = 40.0
    else:
        score = 10.0

    # Market cap bonus
    if market_cap and market_cap > 10_000_000_000:
        score = min(100.0, score + 10.0)

    return clamp(score, 0, 100)


def score_options_liquidity(chain_summary: dict) -> float:
    """
    Score options-level liquidity based only on chain volume and open interest.

    Spread quality is deliberately scored separately so it is not counted twice.

    Returns a score from 0 to 100.
    """
    avg_vol = safe_float(chain_summary.get("avg_volume"), 0)
    avg_oi = safe_float(chain_summary.get("avg_oi"), 0)
    score = 0.0

    # Volume component (max 55 pts)
    if avg_vol > 1000:
        score += 55
    elif avg_vol > 500:
        score += 42
    elif avg_vol > 100:
        score += 28
    elif avg_vol > 50:
        score += 14

    # Open interest component (max 45 pts)
    if avg_oi > 5000:
        score += 45
    elif avg_oi > 1000:
        score += 30
    elif avg_oi > 100:
        score += 15

    return clamp(score, 0, 100)


def score_spread_quality(chain_summary: dict) -> float:
    """
    Score the average bid-ask spread quality of the option chain.

    avg_spread_pct is stored as a percentage (e.g. 3.5 means 3.5%).
    Returns a score from 0 to 100.
    """
    avg_spread = safe_float(chain_summary.get("avg_spread_pct"), 100)

    if avg_spread < 2:
        return 100.0
    elif avg_spread < 5:
        return 80.0
    elif avg_spread < 8:
        return 60.0
    elif avg_spread < 12:
        return 35.0
    else:
        return 0.0
