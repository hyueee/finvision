from app.shared.utils import safe_float

BUCKET_MAPPING = {
    "VALUE": {
        "strategy_hint": "Value research candidate",
        "thesis": "Trading at a low valuation relative to earnings or book value with positive FCF.",
        "investment_note": "Screen P/E, P/B, EV/EBITDA vs sector peers. Verify FCF quality and business durability.",
        "signal_regime": "VALUE",
    },
    "QUALITY": {
        "strategy_hint": "Quality business watchlist",
        "thesis": "Strong profitability and operational quality — durable competitive moat.",
        "investment_note": "High margins and ROE indicate pricing power. Watch for multiple expansion.",
        "signal_regime": "QUALITY",
    },
    "GROWTH_AT_REASONABLE_PRICE": {
        "strategy_hint": "Growth at reasonable price (GARP)",
        "thesis": "Meaningful growth without excessive valuation premium — balanced risk/reward.",
        "investment_note": "PEG ratio is key. Watch for margin expansion as revenue scales.",
        "signal_regime": "GROWTH",
    },
    "DIVIDEND_INCOME": {
        "strategy_hint": "Dividend / income candidate",
        "thesis": "Attractive dividend yield with sustainable payout — income-generating position.",
        "investment_note": "Verify FCF coverage of dividend. Check D/E and payout ratio sustainability.",
        "signal_regime": "INCOME",
    },
    "COMPOUNDER": {
        "strategy_hint": "Long-term compounding candidate",
        "thesis": "Quality + growth + reasonable valuation — all three together. The rarest combination.",
        "investment_note": "Strong ROIC + reinvestment = compounding machine. Hold through volatility.",
        "signal_regime": "COMPOUNDER",
    },
    "TURNAROUND_WATCH": {
        "strategy_hint": "Turnaround watchlist",
        "thesis": "Fundamentals potentially in recovery — but confirmation of improvement is still needed.",
        "investment_note": "Watch for margin improvement, FCF turning positive, debt reduction milestones.",
        "signal_regime": "TURNAROUND",
    },
    "OVERVALUED_CAUTION": {
        "strategy_hint": "Valuation caution — wait for pullback",
        "thesis": "Rich valuation demands flawless execution. Better to watch than chase.",
        "investment_note": "High multiple leaves little margin for error. Set a price target and be patient.",
        "signal_regime": "CAUTION",
    },
    "EVENT_DRIVEN_RESEARCH": {
        "strategy_hint": "Event-driven research — upcoming catalyst",
        "thesis": "Earnings or key event approaching — elevated volatility, direction binary.",
        "investment_note": "Review consensus estimates. Position sizing should reflect event uncertainty.",
        "signal_regime": "EVENT",
    },
}


def classify_investment_bucket(data: dict, mode: str) -> str:
    pe      = safe_float(data.get("trailing_pe"))
    pb      = safe_float(data.get("price_to_book"))
    peg     = safe_float(data.get("peg_ratio"))
    div_y   = safe_float(data.get("dividend_yield"))
    payout  = safe_float(data.get("payout_ratio"))
    roe     = safe_float(data.get("roe"))
    pm      = safe_float(data.get("profit_margin"))
    de      = safe_float(data.get("debt_to_equity"))
    fcf     = safe_float(data.get("free_cash_flow"))

    def _pct(key):
        v = safe_float(data.get(key))
        return v * 100 if abs(v) <= 5 else v

    rev_g  = _pct("revenue_growth")
    earn_g = _pct("earnings_growth")

    is_high_quality  = roe > 15 and pm > 10 and (de < 150 or de == 0)
    is_good_growth   = rev_g > 10 or earn_g > 10
    is_stretched     = (pe > 50 and pe > 0) or (pb > 20 and pb > 0) or (peg > 3 and peg > 0)
    is_value         = (0 < pe < 20 or 0 < pb < 2.5) and pm > 0 and fcf >= 0
    is_dividend      = div_y >= 2.0 and (payout < 80 or payout == 0) and pm > 0
    is_turnaround    = pm < 0 or (rev_g < 0 and earn_g < 0)
    is_reasonable_val= (0 < pe < 35 or 0 < peg < 2) and not is_stretched

    if data.get("has_upcoming_earnings"):
        return "EVENT_DRIVEN_RESEARCH"

    if mode == "value_mode":
        if is_value:      return "VALUE"
        if is_turnaround: return "TURNAROUND_WATCH"
        if is_stretched:  return "OVERVALUED_CAUTION"
        return "VALUE"

    if mode == "quality_mode":
        if is_high_quality and is_good_growth: return "COMPOUNDER"
        if is_high_quality:                    return "QUALITY"
        if is_turnaround:                      return "TURNAROUND_WATCH"
        return "QUALITY"

    if mode == "growth_mode":
        if is_good_growth and is_reasonable_val and is_high_quality: return "COMPOUNDER"
        if is_good_growth and is_reasonable_val:                     return "GROWTH_AT_REASONABLE_PRICE"
        if is_good_growth and is_stretched:                          return "OVERVALUED_CAUTION"
        return "GROWTH_AT_REASONABLE_PRICE"

    if mode == "dividend_mode":
        if is_dividend:   return "DIVIDEND_INCOME"
        if is_value:      return "VALUE"
        return "DIVIDEND_INCOME"

    # balanced
    if is_high_quality and is_good_growth and is_reasonable_val: return "COMPOUNDER"
    if is_high_quality and not is_stretched:                     return "QUALITY"
    if is_value:                                                 return "VALUE"
    if is_dividend:                                              return "DIVIDEND_INCOME"
    if is_good_growth and is_reasonable_val:                     return "GROWTH_AT_REASONABLE_PRICE"
    if is_stretched:                                             return "OVERVALUED_CAUTION"
    if is_turnaround:                                            return "TURNAROUND_WATCH"
    return "QUALITY"


def get_strategy_mapping(bucket: str) -> dict:
    return BUCKET_MAPPING.get(bucket, BUCKET_MAPPING["VALUE"])
