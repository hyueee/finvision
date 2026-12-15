"""
Kelly Criterion Position Sizing.

The Kelly formula tells you what fraction of your capital to risk
on each trade to maximize long-run growth.

Full Kelly: f* = (W × b - L) / b
  W = win rate (e.g. 0.60)
  L = loss rate = 1 - W
  b = avg_win / avg_loss (reward-to-risk ratio)

Half-Kelly (recommended): f* / 2
  Smoother equity curve, more practical for real trading.

Quarter-Kelly (conservative): f* / 4
  For strategies with fewer than 100 backtest trades.
"""
from app.shared.utils import safe_float


def compute_kelly(win_rate: float, avg_win_pct: float, avg_loss_pct: float) -> dict:
    """
    Compute full Kelly, half-Kelly, quarter-Kelly position sizes.

    Args:
        win_rate: fraction 0-1 (e.g. 0.60)
        avg_win_pct: average % gain on winning trades (positive, e.g. 3.5)
        avg_loss_pct: average % loss on losing trades (positive magnitude, e.g. 1.8)

    Returns dict with:
        full_kelly_pct, half_kelly_pct, quarter_kelly_pct,
        edge, expected_value_pct, suggested_pct, recommendation
    """
    W = safe_float(win_rate)
    L = 1 - W
    avg_win  = abs(safe_float(avg_win_pct))
    avg_loss = abs(safe_float(avg_loss_pct))

    if avg_loss == 0 or avg_win == 0 or W <= 0:
        return _no_edge()

    b = avg_win / avg_loss  # reward/risk ratio

    # Kelly formula
    full_kelly = (W * b - L) / b
    half_kelly    = full_kelly / 2
    quarter_kelly = full_kelly / 4

    # Expected value per trade
    ev = W * avg_win - L * avg_loss

    # Edge (risk-adjusted expected value)
    edge = ev / avg_loss if avg_loss > 0 else 0

    # Clamp to realistic range
    full_kelly    = max(-1.0, min(1.0, full_kelly))
    half_kelly    = max(0.0,  min(0.5, half_kelly))
    quarter_kelly = max(0.0,  min(0.25, quarter_kelly))

    # Recommendation based on confidence
    if full_kelly <= 0 or ev <= 0:
        suggested = 0.0
        rec = "NO EDGE — do not trade this strategy. Expected value is negative or zero."
    elif full_kelly < 0.05:
        suggested = 0.01
        rec = "Tiny edge — bet minimum 1% per trade. Build more data to confirm."
    elif full_kelly < 0.15:
        suggested = round(half_kelly, 3)
        rec = f"Moderate edge — use half-Kelly: {half_kelly*100:.1f}% per trade."
    else:
        suggested = round(half_kelly, 3)
        rec = f"Strong edge — half-Kelly: {half_kelly*100:.1f}% per trade. Never exceed full Kelly ({full_kelly*100:.1f}%)."

    return {
        "full_kelly_pct":    round(full_kelly    * 100, 2),
        "half_kelly_pct":    round(half_kelly    * 100, 2),
        "quarter_kelly_pct": round(quarter_kelly * 100, 2),
        "suggested_pct":     round(suggested     * 100, 2),
        "expected_value_pct": round(ev, 3),
        "edge":               round(edge, 3),
        "reward_risk_ratio":  round(b, 2),
        "win_rate_pct":       round(W * 100, 1),
        "recommendation":     rec,
        "has_edge":           full_kelly > 0 and ev > 0,
    }


def _no_edge() -> dict:
    return {
        "full_kelly_pct": 0, "half_kelly_pct": 0, "quarter_kelly_pct": 0,
        "suggested_pct": 0, "expected_value_pct": 0, "edge": 0,
        "reward_risk_ratio": 0, "win_rate_pct": 0,
        "recommendation": "Insufficient data to compute Kelly. Need win rate and avg win/loss.",
        "has_edge": False,
    }


def dollar_size(kelly_pct: float, account_size: float,
                entry_price: float, stop_price: float) -> dict:
    """
    Convert Kelly % to actual shares and dollar amount.

    Kelly % → dollar risk → shares to buy.
    """
    risk_per_share = abs(entry_price - stop_price)
    if risk_per_share <= 0:
        return {}

    dollar_risk   = account_size * (kelly_pct / 100)
    shares        = int(dollar_risk / risk_per_share)
    position_size = shares * entry_price
    pct_of_acct   = position_size / account_size * 100

    return {
        "dollar_risk":     round(dollar_risk, 2),
        "shares":          shares,
        "position_size":   round(position_size, 2),
        "pct_of_account":  round(pct_of_acct, 1),
        "stop_price":      round(stop_price, 2),
        "target_1r":       round(entry_price + risk_per_share, 2),
        "target_2r":       round(entry_price + 2 * risk_per_share, 2),
    }
