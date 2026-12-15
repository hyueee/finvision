"""
strategy_selector.py — Strategy scoring, ranking, and filtering.

No trade instructions. Output is research-oriented.
All strategies are framed as "worth studying" or "potential setup".
"""
from .config import (
    STRATEGIES, TREND_BULLISH, TREND_BEARISH, TREND_NEUTRAL, TREND_RANGE,
    TREND_EXTENDED, IV_HIGH, IV_LOW, IV_NORMAL_LOW, IV_NORMAL_HIGH,
)
from .utils import safe_float, clamp


# ---------------------------------------------------------------------------
# Direction fit lookup tables
# ---------------------------------------------------------------------------

_DIRECTION_FIT: dict[str, dict[str, int]] = {
    TREND_BULLISH: {
        "Long Call":               85,
        "Long Put":                10,
        "Bull Call Debit Spread":  90,
        "Bear Put Debit Spread":   10,
        "Bull Put Credit Spread":  80,
        "Bear Call Credit Spread": 10,
        "Iron Condor":             40,
        "Iron Butterfly":          40,
        "Calendar Spread":         40,
        "Long Straddle":           40,
        "Long Strangle":           40,
    },
    TREND_BEARISH: {
        "Long Call":               10,
        "Long Put":                85,
        "Bull Call Debit Spread":  10,
        "Bear Put Debit Spread":   90,
        "Bull Put Credit Spread":  10,
        "Bear Call Credit Spread": 80,
        "Iron Condor":             40,
        "Iron Butterfly":          40,
        "Calendar Spread":         40,
        "Long Straddle":           40,
        "Long Strangle":           40,
    },
    TREND_NEUTRAL: {
        "Long Call":               30,
        "Long Put":                30,
        "Bull Call Debit Spread":  30,
        "Bear Put Debit Spread":   30,
        "Bull Put Credit Spread":  40,
        "Bear Call Credit Spread": 40,
        "Iron Condor":             90,
        "Iron Butterfly":          80,
        "Calendar Spread":         70,
        "Long Straddle":           50,
        "Long Strangle":           50,
    },
    TREND_RANGE: {
        "Long Call":               30,
        "Long Put":                30,
        "Bull Call Debit Spread":  30,
        "Bear Put Debit Spread":   30,
        "Bull Put Credit Spread":  50,
        "Bear Call Credit Spread": 50,
        "Iron Condor":             90,
        "Iron Butterfly":          80,
        "Calendar Spread":         75,
        "Long Straddle":           35,
        "Long Strangle":           35,
    },
    TREND_EXTENDED: {
        "Long Call":               40,
        "Long Put":                50,
        "Bull Call Debit Spread":  40,
        "Bear Put Debit Spread":   50,
        "Bull Put Credit Spread":  40,
        "Bear Call Credit Spread": 50,
        "Iron Condor":             40,
        "Iron Butterfly":          40,
        "Calendar Spread":         45,
        "Long Straddle":           45,
        "Long Strangle":           45,
    },
}

_CREDIT_STRATEGIES = {
    "Bull Put Credit Spread", "Bear Call Credit Spread", "Iron Condor", "Iron Butterfly",
}
_DEBIT_STRATEGIES = {
    "Bull Call Debit Spread", "Bear Put Debit Spread", "Calendar Spread",
}
_LONG_PREMIUM = {"Long Call", "Long Put", "Long Straddle", "Long Strangle"}
_MULTI_LEG = {"Iron Condor", "Iron Butterfly", "Calendar Spread"}

_THETA_FIT: dict[str, int] = {
    "Long Call":               20,
    "Long Put":                20,
    "Bull Call Debit Spread":  50,
    "Bear Put Debit Spread":   50,
    "Bull Put Credit Spread":  80,
    "Bear Call Credit Spread": 80,
    "Iron Condor":             80,
    "Iron Butterfly":          80,
    "Calendar Spread":         65,
    "Long Straddle":           20,
    "Long Strangle":           20,
}

_RISK_FIT: dict[str, int] = {
    "Long Call":               70,
    "Long Put":                70,
    "Bull Call Debit Spread":  90,
    "Bear Put Debit Spread":   90,
    "Bull Put Credit Spread":  90,
    "Bear Call Credit Spread": 90,
    "Iron Condor":             90,
    "Iron Butterfly":          90,
    "Calendar Spread":         75,
    "Long Straddle":           70,
    "Long Strangle":           70,
}

_BEGINNER: dict[str, int] = {
    "Long Call":               60,
    "Long Put":                60,
    "Bull Call Debit Spread":  90,
    "Bear Put Debit Spread":   90,
    "Bull Put Credit Spread":  75,
    "Bear Call Credit Spread": 75,
    "Iron Condor":             65,
    "Iron Butterfly":          60,
    "Calendar Spread":         40,
    "Long Straddle":           55,
    "Long Strangle":           50,
}

_STRATEGY_WEIGHTS = {
    "direction_fit":            25,
    "volatility_fit":           25,
    "liquidity_fit":            15,
    "event_fit":                10,
    "theta_fit":                10,
    "risk_fit":                 10,
    "beginner_suitability_score": 5,
}


# ---------------------------------------------------------------------------
# Scoring helpers
# ---------------------------------------------------------------------------

def _volatility_fit(strategy_name: str, avg_iv: float | None) -> int:
    if avg_iv is None:
        return 50  # unknown — neutral

    is_credit = strategy_name in _CREDIT_STRATEGIES
    is_debit = strategy_name in _DEBIT_LONG_GROUP

    if avg_iv > IV_NORMAL_HIGH:         # HIGH IV
        if is_credit:
            return 90
        elif strategy_name in _LONG_PREMIUM:
            return 20
        else:
            return 50

    elif avg_iv < IV_NORMAL_LOW:        # LOW IV
        if strategy_name in _LONG_DEBIT_GROUP:
            return 90
        elif is_credit:
            return 20
        else:
            return 50

    else:                               # NORMAL IV
        return 65

_LONG_DEBIT_GROUP = _LONG_PREMIUM | _DEBIT_STRATEGIES
_LONG_LONG_GROUP = _LONG_PREMIUM
_LONG_DEBIT_GROUP = _LONG_PREMIUM | _DEBIT_STRATEGIES  # redefine to include debit spreads


def _volatility_fit_v2(strategy_name: str, avg_iv: float | None) -> int:
    """Corrected volatility fit that references the fully-defined sets."""
    if avg_iv is None:
        return 50

    is_credit = strategy_name in _CREDIT_STRATEGIES
    is_long_premium = strategy_name in _LONG_PREMIUM

    # High IV environment
    if avg_iv > IV_NORMAL_HIGH:
        if is_credit:
            return 90
        elif is_long_premium:
            return 20
        elif strategy_name in _DEBIT_STRATEGIES:
            return 40
        else:
            return 50

    # Low IV environment
    elif avg_iv < IV_NORMAL_LOW:
        if strategy_name in (_LONG_PREMIUM | _DEBIT_STRATEGIES):
            return 90
        elif is_credit:
            return 20
        else:
            return 50

    # Normal IV
    else:
        return 65


def _liquidity_fit(strategy_name: str, chain_summary: dict) -> int:
    liq = safe_float(chain_summary.get("liquidity_score"), 0)
    is_multi = strategy_name in _MULTI_LEG

    if is_multi and liq < 60:
        return 20  # multi-leg needs higher liquidity
    if liq >= 70:
        return 90
    elif liq >= 50:
        return 70
    elif liq >= 30:
        return 50
    else:
        return 20


def _event_fit(strategy_name: str, event_data: dict) -> int:
    days = safe_float(event_data.get("days_to_earnings"))
    near_event = days is not None and 0 <= days <= 7

    if near_event:
        if strategy_name in ("Long Straddle", "Long Strangle"):
            return 80
        elif strategy_name in _CREDIT_STRATEGIES:
            return 30
        else:
            return 40
    else:
        # No near event
        if strategy_name in _CREDIT_STRATEGIES:
            return 80
        elif strategy_name in _LONG_PREMIUM:
            return 60
        else:
            return 65


def _should_avoid(
    strategy_name: str,
    avg_iv: float | None,
    chain_summary: dict,
    event_data: dict,
) -> tuple[bool, str]:
    """Return (should_avoid, avoid_reason)."""
    liq = safe_float(chain_summary.get("liquidity_score"), 0)
    days = safe_float(event_data.get("days_to_earnings"))
    near_event = days is not None and 0 <= days <= 7
    iv = safe_float(avg_iv)

    # Long Straddle/Strangle with HIGH IV
    if strategy_name in ("Long Straddle", "Long Strangle") and iv is not None and iv > IV_HIGH:
        return True, "IV is too high — premium is expensive for long straddle/strangle. Risk is high."

    # Any strategy with very low liquidity
    if liq < 30:
        return True, "Option chain liquidity is too low. Avoid for now — spreads may be too wide to enter safely."

    # Iron Condor/Butterfly near earnings
    if strategy_name in ("Iron Condor", "Iron Butterfly") and near_event:
        return True, "Earnings within 7 days create gap risk. Iron Condor/Butterfly can lose the full width on a gap. Avoid for now."

    # Long Call/Put with HIGH IV
    if strategy_name in ("Long Call", "Long Put") and iv is not None and iv > IV_HIGH:
        return True, "IV is elevated — you may be overpaying for premium. This setup carries higher breakeven risk."

    return False, ""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def score_strategy(
    strategy_name: str,
    trend: str,
    avg_iv: float | None,
    chain_summary: dict,
    event_data: dict,
    market_context: dict,
) -> dict:
    """
    Score a single strategy across multiple dimensions.

    Returns a dict with per-dimension scores and a total_strategy_score.
    """
    dir_map = _DIRECTION_FIT.get(trend, _DIRECTION_FIT[TREND_NEUTRAL])
    direction_fit = dir_map.get(strategy_name, 40)
    volatility_fit = _volatility_fit_v2(strategy_name, avg_iv)
    liquidity_fit = _liquidity_fit(strategy_name, chain_summary)
    event_fit = _event_fit(strategy_name, event_data)
    theta_fit = _THETA_FIT.get(strategy_name, 50)
    risk_fit = _RISK_FIT.get(strategy_name, 50)
    beginner_score = _BEGINNER.get(strategy_name, 50)

    avoid, avoid_reason = _should_avoid(strategy_name, avg_iv, chain_summary, event_data)

    # Weighted total
    components = {
        "direction_fit":            direction_fit,
        "volatility_fit":           volatility_fit,
        "liquidity_fit":            liquidity_fit,
        "event_fit":                event_fit,
        "theta_fit":                theta_fit,
        "risk_fit":                 risk_fit,
        "beginner_suitability_score": beginner_score,
    }
    total = sum(
        components[k] * _STRATEGY_WEIGHTS[k] / 100
        for k in _STRATEGY_WEIGHTS
    )

    return {
        "strategy_name": strategy_name,
        "direction_fit": direction_fit,
        "volatility_fit": volatility_fit,
        "liquidity_fit": liquidity_fit,
        "event_fit": event_fit,
        "theta_fit": theta_fit,
        "risk_fit": risk_fit,
        "beginner_suitability_score": beginner_score,
        "total_strategy_score": round(total, 1),
        "should_avoid": avoid,
        "avoid_reason": avoid_reason,
    }


def rank_strategies(
    trend: str,
    avg_iv: float | None,
    chain_summary: dict,
    event_data: dict,
    market_context: dict,
) -> list[dict]:
    """
    Score and rank all STRATEGIES from config.

    Returns a list of strategy score dicts sorted by total_strategy_score descending.
    """
    ranked = []
    for strategy in STRATEGIES:
        scored = score_strategy(
            strategy, trend, avg_iv, chain_summary, event_data, market_context
        )
        ranked.append(scored)
    ranked.sort(key=lambda x: x["total_strategy_score"], reverse=True)
    return ranked


def get_top_strategies(ranked: list, n: int = 3) -> list:
    """
    Return the top N strategies that are not flagged as should_avoid
    and have a total_strategy_score >= 50.

    Results are framed as worth studying, not as trade signals.
    """
    top = [
        s for s in ranked
        if not s["should_avoid"] and s["total_strategy_score"] >= 50
    ]
    return top[:n]


def get_avoid_list(ranked: list) -> list:
    """
    Return all strategies that should be avoided now.

    Includes both should_avoid=True and very low scoring strategies.
    """
    return [
        s for s in ranked
        if s["should_avoid"] or s["total_strategy_score"] < 35
    ]
