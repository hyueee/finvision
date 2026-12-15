from __future__ import annotations

from typing import List, Tuple

from .models import ScoreBreakdown
from .utils import safe_float, safe_str, fmt_pct, fmt_money, fmt_num


# ---------------------------------------------------------------------------
# Investment bucket classification
# ---------------------------------------------------------------------------

def classify_investment_bucket(
    data: dict, scores: ScoreBreakdown
) -> Tuple[str, str, str, str, str]:
    name = safe_str(data.get("long_name") or data.get("company_name"), "The company")
    sector = safe_str(data.get("sector"), "its sector")
    dy = safe_float(data.get("dividend_yield"))
    total = scores.total_score or 0
    q_s = scores.quality_score or 0
    g_s = scores.growth_score or 0
    v_s = scores.valuation_score or 0
    p_s = scores.profitability_score or 0
    b_s = scores.balance_sheet_score or 0

    has_upcoming = data.get("has_upcoming_earnings", False)
    e_s = scores.event_score or 0

    investment_bucket: str
    strategy_hint: str
    signal_regime: str

    if dy is not None and dy > 3 and total >= 50:
        investment_bucket = "DIVIDEND_INCOME"
        strategy_hint = "Hold for income. Monitor payout ratio and dividend coverage."
        signal_regime = "INCOME"
    elif v_s >= 70 and total >= 55:
        investment_bucket = "VALUE"
        strategy_hint = "Consider accumulation. Set alerts for valuation expansion triggers."
        signal_regime = "VALUE"
    elif q_s >= 70 and p_s >= 65 and g_s >= 60:
        investment_bucket = "COMPOUNDER"
        strategy_hint = "Long-term hold candidate. Focus on business quality and reinvestment rate."
        signal_regime = "COMPOUNDER"
    elif q_s >= 70 and p_s >= 65:
        investment_bucket = "QUALITY"
        strategy_hint = "Quality hold. Revisit on price weakness for better entry."
        signal_regime = "QUALITY"
    elif g_s >= 70 and v_s >= 50:
        investment_bucket = "GROWTH_AT_REASONABLE_PRICE"
        strategy_hint = "Monitor for entry on pullbacks. Growth at reasonable price."
        signal_regime = "GROWTH"
    elif g_s >= 70 and v_s < 50:
        investment_bucket = "OVERVALUED_CAUTION"
        strategy_hint = "High growth but stretched valuation. Wait for better entry or multiple contraction."
        signal_regime = "CAUTION"
    elif b_s < 40 and total < 55:
        investment_bucket = "TURNAROUND_WATCH"
        strategy_hint = "Balance sheet risk present. Watch for improving cash flow and debt reduction."
        signal_regime = "TURNAROUND"
    elif e_s > 60 and has_upcoming:
        investment_bucket = "EVENT_DRIVEN_RESEARCH"
        strategy_hint = "Upcoming catalyst. Review before earnings; manage position sizing around event."
        signal_regime = "EVENT"
    elif total >= 50:
        investment_bucket = "QUALITY"
        strategy_hint = "Reasonable quality. Continue monitoring for clearer entry signal."
        signal_regime = "BALANCED"
    else:
        investment_bucket = "OVERVALUED_CAUTION"
        strategy_hint = "Score below threshold. Avoid initiating position until fundamentals improve."
        signal_regime = "CAUTION"

    # Build thesis
    pm = safe_float(data.get("profit_margin"))
    rg = safe_float(data.get("revenue_growth"))
    pe = safe_float(data.get("trailing_pe"))

    thesis_parts = [f"{name} operates in the {sector} sector."]
    if rg is not None:
        thesis_parts.append(f"Revenue is {'growing' if rg > 0 else 'contracting'} at {fmt_pct(rg)}.")
    if pm is not None:
        thesis_parts.append(f"Net margin stands at {fmt_pct(pm)}.")
    if pe is not None:
        thesis_parts.append(f"The stock trades at {fmt_num(pe)}x trailing earnings.")
    thesis = " ".join(thesis_parts[:3])

    investment_note = f"Classification: {investment_bucket}. {strategy_hint}"

    return investment_bucket, strategy_hint, thesis, investment_note, signal_regime


# ---------------------------------------------------------------------------
# Caution flags
# ---------------------------------------------------------------------------

def detect_caution_flags(
    data: dict, scores: ScoreBreakdown
) -> Tuple[List[str], str]:
    flags: List[str] = []

    de = safe_float(data.get("debt_to_equity"))
    pm = safe_float(data.get("profit_margin"))
    fcf = safe_float(data.get("free_cash_flow"))
    trailing_pe = safe_float(data.get("trailing_pe"))
    forward_pe = safe_float(data.get("forward_pe"))
    days = safe_float(data.get("days_to_earnings"))
    beta = safe_float(data.get("beta"))
    pct_52h = safe_float(data.get("pct_from_52w_high"))
    pct_52l = safe_float(data.get("pct_from_52w_low"))

    if de is not None and de > 2:
        flags.append("HIGH_DEBT")
    if pm is not None and pm < 5:
        flags.append("WEAK_MARGINS")
    if fcf is not None and fcf < 0:
        flags.append("NEGATIVE_FCF")
    if (trailing_pe is not None and trailing_pe > 40) or (forward_pe is not None and forward_pe > 35):
        flags.append("STRETCHED_VALUATION")
    if days is not None and 0 <= days <= 7:
        flags.append("EARNINGS_NEAR")
    if beta is not None and beta > 1.8:
        flags.append("HIGH_BETA")

    # Check for missing data
    key_fields = ["revenue_growth", "profit_margin", "trailing_pe", "debt_to_equity", "free_cash_flow"]
    missing = sum(1 for f in key_fields if data.get(f) is None)
    if missing >= 3:
        flags.append("MISSING_DATA")

    if pct_52h is not None and pct_52h > -5:
        flags.append("NEAR_52W_HIGH")
    if pct_52l is not None and pct_52l < 10:
        flags.append("NEAR_52W_LOW")

    if not flags:
        caution_note = "No significant caution flags detected. Standard monitoring applies."
    else:
        readable = {
            "HIGH_DEBT": "elevated leverage",
            "WEAK_MARGINS": "thin profit margins",
            "NEGATIVE_FCF": "negative free cash flow",
            "STRETCHED_VALUATION": "stretched valuation multiples",
            "EARNINGS_NEAR": "earnings catalyst within 7 days",
            "HIGH_BETA": "high price volatility (beta > 1.8)",
            "MISSING_DATA": "insufficient financial data",
            "NEAR_52W_HIGH": "trading near 52-week high",
            "NEAR_52W_LOW": "trading near 52-week low",
        }
        flag_descriptions = [readable.get(f, f) for f in flags]
        caution_note = f"Caution areas identified: {', '.join(flag_descriptions)}. Review each before committing capital."

    return flags, caution_note


# ---------------------------------------------------------------------------
# Narrative generators
# ---------------------------------------------------------------------------

def generate_executive_summary(
    data: dict, scores: ScoreBreakdown, bucket: str, thesis: str
) -> str:
    name = safe_str(data.get("long_name") or data.get("company_name"), "This company")
    sector = safe_str(data.get("sector"), "its sector")
    price = safe_float(data.get("current_price"))
    mkt_cap = safe_float(data.get("market_cap"))
    total = scores.total_score
    grade = safe_str(scores.signal_quality, "N/A")
    mode = safe_str(scores.mode_used, "balanced_mode")

    p1 = (
        f"{name} is a publicly listed company operating in the {sector} sector. "
        f"This research report was generated under the **{mode.replace('_', ' ')}** framework "
        f"and evaluates the investment case across quality, growth, valuation, balance sheet strength, "
        f"and profitability dimensions."
    )

    price_str = f"${fmt_num(price)}" if price else "N/A"
    cap_str = fmt_money(mkt_cap) if mkt_cap else "N/A"
    score_str = fmt_num(total) if total is not None else "N/A"

    p2 = (
        f"At the time of this report, {name} trades at {price_str} with a market capitalisation of {cap_str}. "
        f"The composite research score is **{score_str}/100** (Signal Quality: **{grade}**), "
        f"classifying this stock as **{bucket.replace('_', ' ')}**."
    )

    p3 = thesis

    quality_s = fmt_num(scores.quality_score) if scores.quality_score is not None else "N/A"
    growth_s = fmt_num(scores.growth_score) if scores.growth_score is not None else "N/A"
    val_s = fmt_num(scores.valuation_score) if scores.valuation_score is not None else "N/A"
    bs_s = fmt_num(scores.balance_sheet_score) if scores.balance_sheet_score is not None else "N/A"
    prof_s = fmt_num(scores.profitability_score) if scores.profitability_score is not None else "N/A"

    p4 = (
        f"Dimension breakdown: Quality {quality_s} | Growth {growth_s} | Valuation {val_s} | "
        f"Balance Sheet {bs_s} | Profitability {prof_s}. "
        f"Sections below provide detailed analysis across each dimension."
    )

    return "\n\n".join([p1, p2, p3, p4])


def generate_price_narrative(data: dict) -> str:
    name = safe_str(data.get("long_name") or data.get("company_name"), "The stock")
    price = safe_float(data.get("current_price"))
    r1y = safe_float(data.get("return_1y_pct"))
    r60d = safe_float(data.get("return_60d_pct"))
    r20d = safe_float(data.get("return_20d_pct"))
    rsi = safe_float(data.get("rsi_14"))
    sma50 = safe_float(data.get("pct_vs_sma50"))
    sma200 = safe_float(data.get("pct_vs_sma200"))
    p52h = safe_float(data.get("pct_from_52w_high"))
    p52l = safe_float(data.get("pct_from_52w_low"))

    parts = []

    # Long-term trend
    if r1y is not None and sma200 is not None:
        trend_dir = "uptrend" if r1y > 0 and sma200 > 0 else ("downtrend" if r1y < 0 and sma200 < 0 else "mixed trend")
        parts.append(
            f"{name} is in a long-term {trend_dir}, returning {fmt_pct(r1y)} over the past year "
            f"and trading {fmt_pct(sma200)} {'above' if sma200 > 0 else 'below'} its 200-day simple moving average."
        )
    elif r1y is not None:
        parts.append(f"{name} has returned {fmt_pct(r1y)} over the trailing 12 months.")

    # Medium-term
    if r60d is not None and sma50 is not None:
        parts.append(
            f"On a medium-term view, the 60-day return stands at {fmt_pct(r60d)}, "
            f"with the price {fmt_pct(sma50)} {'above' if sma50 > 0 else 'below'} its 50-day moving average."
        )

    # Short-term momentum
    if r20d is not None and rsi is not None:
        rsi_condition = "neutral"
        if rsi > 70:
            rsi_condition = "overbought"
        elif rsi < 30:
            rsi_condition = "oversold"
        parts.append(
            f"Short-term momentum shows a 20-day return of {fmt_pct(r20d)} with RSI at {fmt_num(rsi, 1)}, "
            f"indicating {rsi_condition} conditions."
        )

    # 52-week context
    if p52h is not None and p52l is not None:
        parts.append(
            f"The stock is {fmt_pct(abs(p52h))} {'below' if p52h < 0 else 'above'} its 52-week high "
            f"and {fmt_pct(p52l)} above its 52-week low, providing context on current positioning in its range."
        )

    if not parts:
        return "Price history data is insufficient to generate a technical trend narrative."

    return "\n\n".join(parts)


def generate_fundamentals_narrative(data: dict) -> str:
    from .fundamentals import fundamentals_summary
    return fundamentals_summary(data)


def generate_balance_sheet_narrative(data: dict) -> str:
    from .fundamentals import balance_sheet_summary
    return balance_sheet_summary(data)


def generate_valuation_narrative(data: dict) -> str:
    name = safe_str(data.get("long_name") or data.get("company_name"), "The company")
    pe = safe_float(data.get("trailing_pe"))
    fpe = safe_float(data.get("forward_pe"))
    ptb = safe_float(data.get("price_to_book"))
    pts = safe_float(data.get("price_to_sales"))
    peg = safe_float(data.get("peg_ratio"))
    ev_ebitda = safe_float(data.get("ev_to_ebitda"))
    target = safe_float(data.get("target_mean_price"))
    price = safe_float(data.get("current_price"))
    analyst_count = data.get("analyst_count")

    parts = []

    # PE discussion
    if pe is not None and fpe is not None:
        if fpe < pe:
            parts.append(
                f"{name} trades at {fmt_num(pe)}x trailing earnings and {fmt_num(fpe)}x forward earnings, "
                f"implying consensus expects earnings growth ahead."
            )
        else:
            parts.append(
                f"The stock is priced at {fmt_num(pe)}x trailing and {fmt_num(fpe)}x forward earnings. "
                f"The forward multiple expansion suggests the market expects near-term earnings pressure."
            )
    elif pe is not None:
        parts.append(f"{name} trades at {fmt_num(pe)}x trailing earnings. Forward P/E data is not available.")
    elif fpe is not None:
        parts.append(f"Forward P/E of {fmt_num(fpe)}x is available; trailing P/E data is not provided.")

    # Other multiples
    mult_parts = []
    if ptb is not None:
        mult_parts.append(f"Price/Book of {fmt_num(ptb)}x")
    if pts is not None:
        mult_parts.append(f"Price/Sales of {fmt_num(pts)}x")
    if ev_ebitda is not None:
        mult_parts.append(f"EV/EBITDA of {fmt_num(ev_ebitda)}x")
    if peg is not None:
        peg_note = "below 1 (growth at a reasonable price)" if peg < 1 else f"{fmt_num(peg)} (above 1)"
        mult_parts.append(f"PEG ratio of {peg_note}")
    if mult_parts:
        parts.append(f"Additional valuation context: {', '.join(mult_parts)}.")

    # Analyst target
    if target is not None and price is not None:
        upside = (target - price) / price * 100.0
        ac_str = f" ({analyst_count} analysts)" if analyst_count else ""
        direction = "upside" if upside > 0 else "downside"
        parts.append(
            f"Analyst consensus target of ${fmt_num(target)}{ac_str} implies {fmt_pct(abs(upside))} {direction} "
            f"from the current price of ${fmt_num(price)}."
        )

    if not parts:
        return "Valuation data is not available for this security."

    return "\n\n".join(parts)


def generate_dividend_narrative(data: dict) -> str:
    name = safe_str(data.get("long_name") or data.get("company_name"), "The company")
    dy = safe_float(data.get("dividend_yield"))
    pr = safe_float(data.get("payout_ratio"))
    fcf = safe_float(data.get("free_cash_flow"))

    if dy is None or dy == 0:
        return (
            f"{name} does not currently pay a dividend. "
            "Capital returns to shareholders, if any, are likely through buybacks or reinvestment into growth initiatives."
        )

    parts = []
    parts.append(f"{name} currently offers a dividend yield of {fmt_pct(dy)}.")

    if pr is not None:
        if pr < 40:
            sustainability = "well-covered and sustainable based on the payout ratio"
        elif pr < 70:
            sustainability = "moderately sustainable; room exists but is narrowing"
        elif pr < 100:
            sustainability = "high relative to earnings; sustained only if earnings grow"
        else:
            sustainability = "at risk — payout exceeds reported earnings"
        parts.append(f"The payout ratio of {fmt_pct(pr)} suggests the dividend is {sustainability}.")

    if fcf is not None:
        fcf_note = "positive free cash flow provides additional support for dividend continuity" if fcf > 0 else \
                   "negative free cash flow raises questions about long-term dividend sustainability"
        parts.append(f"The company generates {fmt_money(fcf)} in free cash flow; {fcf_note}.")

    return " ".join(parts)


def generate_risk_section(data: dict, flags: list, scores: ScoreBreakdown) -> str:
    name = safe_str(data.get("long_name") or data.get("company_name"), "The company")
    risks = []

    de = safe_float(data.get("debt_to_equity"))
    if de is not None and de > 2:
        risks.append(f"**Leverage risk**: Debt-to-equity of {fmt_num(de)} is elevated. Refinancing pressure in a rising-rate environment could impair earnings.")

    pm = safe_float(data.get("profit_margin"))
    if pm is not None and pm < 5:
        risks.append(f"**Margin compression risk**: Net profit margin of {fmt_pct(pm)} leaves little buffer against revenue slowdown or cost increases.")

    fcf = safe_float(data.get("free_cash_flow"))
    if fcf is not None and fcf < 0:
        risks.append(f"**Free cash flow risk**: Negative FCF of {fmt_money(fcf)} requires external financing or asset sales to fund operations.")

    pe = safe_float(data.get("trailing_pe"))
    fpe = safe_float(data.get("forward_pe"))
    if (pe is not None and pe > 40) or (fpe is not None and fpe > 35):
        risks.append("**Valuation risk**: Elevated multiples leave little margin of safety; any earnings miss could result in sharp de-rating.")

    beta = safe_float(data.get("beta"))
    if beta is not None and beta > 1.8:
        risks.append(f"**Volatility risk**: Beta of {fmt_num(beta)} indicates the stock is significantly more volatile than the broader market.")

    pct_52h = safe_float(data.get("pct_from_52w_high"))
    if pct_52h is not None and pct_52h > -5:
        risks.append("**Momentum risk**: Stock is trading near its 52-week high; limited upside buffer and vulnerable to profit-taking.")

    rsi = safe_float(data.get("rsi_14"))
    if rsi is not None and rsi > 70:
        risks.append(f"**Technical risk**: RSI at {fmt_num(rsi, 1)} signals overbought conditions; a near-term consolidation or pullback is possible.")

    if "MISSING_DATA" in flags:
        risks.append("**Data risk**: Several key financial metrics are unavailable. Investment decisions should be made with incomplete information awareness.")

    days = safe_float(data.get("days_to_earnings"))
    if days is not None and 0 <= days <= 30:
        risks.append(f"**Event risk**: Earnings expected in ~{int(days)} day(s). Pre-earnings positioning carries binary outcome risk.")

    # Macro / sector generic
    sector = safe_str(data.get("sector"), "")
    if sector:
        risks.append(f"**Sector risk**: Macro headwinds, regulatory changes, or competitive shifts in the {sector} sector could affect performance.")

    if not risks:
        risks.append("No material risk flags identified through automated analysis. Standard market, liquidity, and regulatory risks apply.")

    return "\n".join(f"- {r}" for r in risks[:8])


def generate_opportunity_section(data: dict, scores: ScoreBreakdown) -> str:
    name = safe_str(data.get("long_name") or data.get("company_name"), "The company")
    opportunities = []

    rg = safe_float(data.get("revenue_growth"))
    if rg is not None and rg > 10:
        opportunities.append(f"**Revenue growth momentum**: {fmt_pct(rg)} YoY revenue growth provides a strong organic growth foundation.")

    eg = safe_float(data.get("earnings_growth"))
    if eg is not None and eg > 10:
        opportunities.append(f"**Earnings expansion**: Earnings growth of {fmt_pct(eg)} YoY indicates improving profitability leverage.")

    de = safe_float(data.get("debt_to_equity"))
    cash = safe_float(data.get("total_cash"))
    debt = safe_float(data.get("total_debt"))
    if de is not None and de < 0.5:
        opportunities.append("**Balance sheet capacity**: Low leverage provides headroom for strategic acquisitions, buybacks, or increased dividends.")
    elif cash is not None and debt is not None and cash > debt:
        opportunities.append(f"**Net cash position**: Cash of {fmt_money(cash)} exceeds total debt, enabling opportunistic capital deployment.")

    if scores.valuation_score is not None and scores.valuation_score >= 60:
        opportunities.append("**Valuation support**: Valuation metrics are attractive relative to fundamentals, reducing downside risk at current prices.")

    target = safe_float(data.get("target_mean_price"))
    price = safe_float(data.get("current_price"))
    if target is not None and price is not None and target > price * 1.10:
        upside = (target - price) / price * 100.0
        opportunities.append(f"**Analyst upside**: Consensus target of ${fmt_num(target)} implies {fmt_pct(upside)} potential upside.")

    gm = safe_float(data.get("gross_margin"))
    if gm is not None and gm > 50:
        opportunities.append(f"**High gross margins ({fmt_pct(gm)})**: Structural pricing power or low variable cost base supports margin resilience.")

    if not opportunities:
        opportunities.append("No strong positive catalysts identified through automated analysis at current metrics. Monitor for fundamental improvement.")

    return "\n".join(f"- {o}" for o in opportunities[:6])


def generate_swot(data: dict, scores: ScoreBreakdown) -> dict:
    name = safe_str(data.get("long_name") or data.get("company_name"), "The company")
    sector = safe_str(data.get("sector"), "its sector")

    strengths_list = []
    weaknesses_list = []
    opportunities_list = []
    threats_list = []

    # Strengths
    if scores.quality_score is not None and scores.quality_score >= 60:
        strengths_list.append(f"High quality score ({fmt_num(scores.quality_score)}/100) reflecting strong management and business model.")
    pm = safe_float(data.get("profit_margin"))
    if pm is not None and pm > 10:
        strengths_list.append(f"Above-average net profit margin of {fmt_pct(pm)}.")
    gm = safe_float(data.get("gross_margin"))
    if gm is not None and gm > 40:
        strengths_list.append(f"Strong gross margin of {fmt_pct(gm)}, indicating pricing power.")
    de = safe_float(data.get("debt_to_equity"))
    if de is not None and de < 1.0:
        strengths_list.append(f"Conservative balance sheet (D/E: {fmt_num(de)}).")
    if not strengths_list:
        strengths_list.append("Specific strengths require deeper qualitative research.")

    # Weaknesses
    if pm is not None and pm < 5:
        weaknesses_list.append(f"Thin net margin of {fmt_pct(pm)} leaves limited cushion.")
    if de is not None and de > 2:
        weaknesses_list.append(f"High leverage ratio of {fmt_num(de)}x D/E.")
    rg = safe_float(data.get("revenue_growth"))
    if rg is not None and rg < 0:
        weaknesses_list.append(f"Revenue is contracting ({fmt_pct(rg)} YoY).")
    fcf = safe_float(data.get("free_cash_flow"))
    if fcf is not None and fcf < 0:
        weaknesses_list.append(f"Negative free cash flow ({fmt_money(fcf)}).")
    if not weaknesses_list:
        weaknesses_list.append("No material weaknesses identified through automated data. Qualitative review recommended.")

    # Opportunities
    if rg is not None and rg > 10:
        opportunities_list.append(f"Sustained revenue growth ({fmt_pct(rg)}) suggests addressable market expansion.")
    target = safe_float(data.get("target_mean_price"))
    price = safe_float(data.get("current_price"))
    if target and price and target > price * 1.1:
        opportunities_list.append(f"Analyst upside potential to ${fmt_num(target)} (current: ${fmt_num(price)}).")
    if scores.valuation_score is not None and scores.valuation_score >= 65:
        opportunities_list.append("Attractive valuation may draw value-oriented institutional flows.")
    opportunities_list.append(f"Sector tailwinds in {sector} may support re-rating.")
    if not opportunities_list:
        opportunities_list.append("Opportunities are limited at current conditions. Monitor macro environment.")

    # Threats
    beta = safe_float(data.get("beta"))
    if beta is not None and beta > 1.5:
        threats_list.append(f"High market beta ({fmt_num(beta)}) amplifies downside in risk-off environments.")
    pe = safe_float(data.get("trailing_pe"))
    if pe is not None and pe > 40:
        threats_list.append(f"Rich P/E of {fmt_num(pe)}x is vulnerable to earnings disappointments or rate rises.")
    threats_list.append(f"Competitive pressures and market share shifts within the {sector} sector.")
    threats_list.append("Macroeconomic slowdown or tighter credit conditions could weigh on earnings.")
    if not threats_list:
        threats_list.append("Standard macro, regulatory, and competitive threats apply.")

    return {
        "strengths": "\n".join(f"- {s}" for s in strengths_list),
        "weaknesses": "\n".join(f"- {w}" for w in weaknesses_list),
        "opportunities": "\n".join(f"- {o}" for o in opportunities_list),
        "threats": "\n".join(f"- {t}" for t in threats_list),
    }


def generate_scenarios(data: dict, scores: ScoreBreakdown, bucket: str) -> dict:
    name = safe_str(data.get("long_name") or data.get("company_name"), "The company")
    price = safe_float(data.get("current_price"))
    target = safe_float(data.get("target_mean_price"))
    rg = safe_float(data.get("revenue_growth"))
    pe = safe_float(data.get("trailing_pe"))
    total = scores.total_score or 0

    price_str = f"${fmt_num(price)}" if price else "current levels"

    # Bull
    bull_parts = []
    if rg is not None and rg > 5:
        bull_parts.append(
            f"If {name} sustains revenue growth near {fmt_pct(rg)} and margin improvement continues, "
            f"earnings power could expand meaningfully above current expectations."
        )
    else:
        bull_parts.append(
            f"A re-acceleration of revenue growth driven by market expansion or new product cycles "
            f"could materially improve {name}'s earnings trajectory."
        )
    if target and price and target > price:
        bull_parts.append(f"Analyst consensus at ${fmt_num(target)} may prove conservative if execution delivers above-trend results.")
    bull_parts.append(
        "Bull case indicators to monitor: accelerating revenue growth, margin expansion, positive earnings surprises, "
        "and multiple re-rating to peer averages."
    )
    bull_parts.append("Invalidation: sustained revenue deceleration or structural margin compression.")

    # Base
    base_parts = [
        f"The base case assumes {name} continues executing on its current strategy near {price_str}, "
        f"with revenue growth broadly in line with recent trends and margins stable."
    ]
    if total >= 60:
        base_parts.append("Score profile suggests the company has adequate quality fundamentals to sustain current business performance.")
    else:
        base_parts.append("Moderate quality signals suggest execution risk remains a factor in base case outcomes.")
    base_parts.append(
        "Base case indicators to monitor: revenue in line with guidance, stable margins, "
        "and no unexpected balance sheet deterioration."
    )

    # Bear
    bear_parts = []
    de = safe_float(data.get("debt_to_equity"))
    fcf = safe_float(data.get("free_cash_flow"))
    if de is not None and de > 2:
        bear_parts.append(
            f"A bear case may materialise if rising interest rates pressure debt servicing costs, "
            f"given the current D/E of {fmt_num(de)}."
        )
    elif fcf is not None and fcf < 0:
        bear_parts.append(
            "Negative free cash flow means the company relies on external financing; "
            "a credit tightening environment could accelerate cash burn and force dilutive capital raises."
        )
    else:
        bear_parts.append(
            f"A bear case could emerge from a sector-wide multiple contraction or macro slowdown "
            f"compressing revenue growth and margins simultaneously."
        )
    bear_parts.append(
        "Bear case indicators: revenue miss, margin deterioration, rising leverage, "
        "loss of key customers or market share, or regulatory headwinds."
    )
    bear_parts.append("Invalidation of bear case: sustained positive FCF and improving return on equity.")

    return {
        "bull": " ".join(bull_parts),
        "base": " ".join(base_parts),
        "bear": " ".join(bear_parts),
    }


def generate_conclusion(data: dict, scores: ScoreBreakdown, bucket: str) -> str:
    name = safe_str(data.get("long_name") or data.get("company_name"), "This company")
    total = scores.total_score
    grade = safe_str(scores.signal_quality, "N/A")
    mode = safe_str(scores.mode_used, "balanced_mode")

    score_str = fmt_num(total) if total is not None else "N/A"
    bucket_readable = bucket.replace("_", " ").title()

    if total is not None and total >= 70:
        action = "warrants deeper fundamental due diligence and may merit a position for long-term investors"
    elif total is not None and total >= 55:
        action = "is worth monitoring — consider building a position on pullbacks or improved entry conditions"
    elif total is not None and total >= 40:
        action = "requires watchlist placement with revisit on improving fundamentals"
    else:
        action = "does not meet minimum threshold criteria — avoid initiating a position until the score improves"

    p1 = (
        f"{name} scores **{score_str}/100** (Grade: **{grade}**) under the {mode.replace('_', ' ')} framework "
        f"and is classified as **{bucket_readable}**. Based on this analysis, the stock {action}."
    )

    p2 = (
        "This report is generated from publicly available financial data and automated narrative generation. "
        "It is intended as a structured starting point for research, not a final investment recommendation. "
        "Investors should conduct additional qualitative analysis, including management quality, moat assessment, "
        "industry dynamics, and personal risk tolerance, before making any investment decision."
    )

    return "\n\n".join([p1, p2])
