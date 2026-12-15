from app.market_scanner.utils import safe_float


def classify_fundamental_quality(data: dict) -> str:
    """
    Classify overall fundamental quality as STRONG, GOOD, MODERATE, WEAK, or UNCLEAR.
    Based on profit_margin, revenue_growth, free_cash_flow, debt_to_equity.
    """
    profit_margin   = safe_float(data.get("profit_margin"))
    revenue_growth  = safe_float(data.get("revenue_growth"))
    free_cash_flow  = safe_float(data.get("free_cash_flow"))
    debt_to_equity  = safe_float(data.get("debt_to_equity"))

    available = sum(v is not None for v in [profit_margin, revenue_growth, free_cash_flow, debt_to_equity])

    if available < 2:
        return "UNCLEAR"

    score = 0

    # Profit margin
    if profit_margin is not None:
        if profit_margin > 20:
            score += 3
        elif profit_margin > 10:
            score += 2
        elif profit_margin > 0:
            score += 1
        else:
            score -= 1

    # Revenue growth
    if revenue_growth is not None:
        if revenue_growth > 15:
            score += 3
        elif revenue_growth > 5:
            score += 2
        elif revenue_growth > 0:
            score += 1
        else:
            score -= 1

    # Free cash flow
    if free_cash_flow is not None:
        if free_cash_flow > 0:
            score += 2
        else:
            score -= 1

    # Debt to equity — yfinance percentage units (50 = 50% = 0.5 ratio)
    if debt_to_equity is not None:
        if debt_to_equity < 50:
            score += 2
        elif debt_to_equity < 150:
            score += 1
        elif debt_to_equity > 300:
            score -= 2
        elif debt_to_equity > 200:
            score -= 1

    if score >= 8:
        return "STRONG"
    if score >= 5:
        return "GOOD"
    if score >= 2:
        return "MODERATE"
    if score >= 0:
        return "WEAK"
    return "WEAK"


def is_profitable(data: dict) -> bool:
    """Return True if the company shows positive profit margin."""
    profit_margin = safe_float(data.get("profit_margin"))
    if profit_margin is None:
        return False
    return profit_margin > 0


def has_positive_fcf(data: dict) -> bool:
    """Return True if the company has positive free cash flow."""
    fcf = safe_float(data.get("free_cash_flow"))
    if fcf is None:
        return False
    return fcf > 0


def is_debt_heavy(data: dict, threshold: float = 200.0) -> bool:
    """
    Return True if debt-to-equity exceeds the threshold.
    Default threshold 200 = 200% D/E = 2.0 ratio in yfinance percentage units.
    """
    dte = safe_float(data.get("debt_to_equity"))
    if dte is None:
        return False
    return dte > threshold
