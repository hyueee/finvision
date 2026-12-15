"""Explainable confidence, conflict, and market-regime helpers."""

from .utils import safe_float


def data_confidence(data: dict) -> dict:
    """Score completeness of the research inputs, not investment quality."""
    key_fields = ["current_price", "revenue_growth", "profit_margin", "trailing_pe", "debt_to_equity", "free_cash_flow"]
    available = sum(1 for field in key_fields if data.get(field) is not None)
    score = round(available / len(key_fields) * 70)
    if data.get("earnings_date"):
        score += 10
    if data.get("relative_return_20d") is not None:
        score += 10
    if data.get("sma_50") is not None and data.get("atr_14") is not None:
        score += 10
    missing = [field.replace("_", " ") for field in key_fields if data.get(field) is None]
    label = "High" if score >= 85 else "Moderate" if score >= 60 else "Low"
    return {"score": min(score, 100), "label": label, "missing": missing}


def detect_idea_conflicts(data: dict, scores) -> list[dict]:
    """Return plain-language situations where a headline score needs caution."""
    conflicts = []
    total = safe_float(getattr(scores, "total_score", 0), 0) or 0
    valuation = safe_float(getattr(scores, "valuation_score", 0), 0) or 0
    quality = safe_float(getattr(scores, "quality_score", 0), 0) or 0
    trend = safe_float(data.get("pct_vs_sma50"))
    relative = safe_float(data.get("relative_return_20d"))
    days = safe_float(data.get("days_to_earnings"))
    debt = safe_float(data.get("debt_to_equity"))
    fcf = safe_float(data.get("free_cash_flow"))

    if total >= 65 and valuation < 45:
        conflicts.append({"title": "Strong business, expensive valuation", "detail": "Quality/growth may support the idea, but valuation is weak. A good company can still be a poor entry at an inflated price."})
    if total >= 60 and trend is not None and trend < -5:
        conflicts.append({"title": "Strong fundamentals, weak price trend", "detail": "The business score is constructive while price is below its 50-day trend. Look for confirmation before assuming the market agrees."})
    if quality >= 65 and relative is not None and relative < -5:
        conflicts.append({"title": "Quality company, lagging benchmark", "detail": "The company may be sound, but it has materially underperformed its benchmark over 20 days. Check sector and catalyst reasons."})
    if days is not None and 0 <= days <= 7:
        conflicts.append({"title": "Near-term earnings risk", "detail": "Earnings can invalidate technical levels and change valuation expectations quickly. Treat pre-event price ranges cautiously."})
    if debt is not None and debt > 2 and fcf is not None and fcf < 0:
        conflicts.append({"title": "Leverage plus negative cash flow", "detail": "Debt becomes more concerning when free cash flow is negative because repayment capacity may be weaker."})
    return conflicts


def market_regime(data: dict) -> dict:
    """Give a simple ticker-context regime, not a market forecast."""
    relative = safe_float(data.get("relative_return_20d"))
    trend = safe_float(data.get("pct_vs_sma50"))
    rsi = safe_float(data.get("rsi_14"))
    if trend is not None and trend > 3 and relative is not None and relative > 0:
        return {"label": "Risk-on / leadership", "guidance": "Momentum and pullback setups are more aligned; still watch for extension if RSI is high."}
    if trend is not None and trend < -3 and relative is not None and relative < 0:
        return {"label": "Risk-off / lagging", "guidance": "Prioritise capital preservation, smaller risk, or wait for a base rather than forcing bullish entries."}
    if rsi is not None and 45 <= rsi <= 55:
        return {"label": "Range-bound / undecided", "guidance": "Demand clearer support/resistance confirmation; premium-selling option strategies need event and liquidity checks."}
    return {"label": "Mixed", "guidance": "Signals are not aligned. Use the conflict checks and wait for a clearer catalyst or price confirmation."}
