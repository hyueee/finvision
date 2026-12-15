import pandas as pd
from app.market_scanner.utils import safe_float, fmt_pct, fmt_num, fmt_money


def build_beginner_messages(data: dict) -> dict:
    """
    Build plain-English beginner messages for a single ticker's data dict.
    Returns a dict with five message keys.
    No "buy now", no guaranteed claims, no price targets.
    """
    ticker         = data.get("ticker", "This stock")
    company_name   = data.get("company_name") or ticker
    alert_category = data.get("alert_category", "")
    unusual_signal = data.get("unusual_signal", "")
    rating_label   = data.get("rating_label", "IGNORE")
    confidence     = data.get("confidence_label", "LOW")

    # Scores
    quality_score  = safe_float(data.get("quality_score"), 0)
    valuation_score = safe_float(data.get("valuation_score"), 0)
    growth_score   = safe_float(data.get("growth_score"), 0)
    trend_score    = safe_float(data.get("trend_score"), 0)
    momentum_score = safe_float(data.get("momentum_score"), 0)
    dividend_score = safe_float(data.get("dividend_score"), 0)
    total_score    = safe_float(data.get("total_score"), 0)
    risk_score     = safe_float(data.get("risk_score"), 0)

    # Key metrics
    profit_margin  = safe_float(data.get("profit_margin"))
    revenue_growth = safe_float(data.get("revenue_growth"))
    dividend_yield = safe_float(data.get("dividend_yield"))
    pe_ratio       = safe_float(data.get("trailing_pe"))
    volume_ratio   = safe_float(data.get("volume_ratio"))
    daily_ret      = safe_float(data.get("daily_return_pct"))
    return_20d     = safe_float(data.get("return_20d_pct"))
    pct_vs_sma200  = safe_float(data.get("pct_vs_sma200"))
    pct_from_high  = safe_float(data.get("pct_from_20d_high"))
    rsi            = safe_float(data.get("rsi_14"))
    debt_to_equity = safe_float(data.get("debt_to_equity"))
    free_cash_flow = safe_float(data.get("free_cash_flow"))
    mcap           = safe_float(data.get("market_cap"))

    # ---------------------------------------------------------------
    # why_it_appears
    # ---------------------------------------------------------------
    if alert_category == "BREAKOUT_WATCH":
        why_appears = (
            f"{company_name} ({ticker}) is trading near its highest level in the past 20 days "
            f"and trading volume is higher than usual{f' ({volume_ratio:.1f}x normal)' if volume_ratio else ''}. "
            "This combination can indicate renewed buying interest."
        )
    elif alert_category == "QUALITY_PULLBACK":
        why_appears = (
            f"{company_name} ({ticker}) looks like a quality business that has pulled back from recent highs "
            "to a more normal level. It remains above its long-term trend line, and the pullback may offer "
            "a better entry point for patient investors."
        )
    elif alert_category == "UNUSUAL_ACTIVITY" or unusual_signal:
        vol_text = f"{volume_ratio:.1f}x" if volume_ratio else "significantly more"
        why_appears = (
            f"{ticker} is being traded at {vol_text} its normal volume today. "
            "Unusual trading activity may mean new attention, news, or information is circulating."
        )
    elif alert_category == "VALUE_WATCH":
        pe_text = f"a P/E of {fmt_num(pe_ratio)}" if pe_ratio else "a low valuation"
        why_appears = (
            f"{company_name} ({ticker}) appears to be trading at {pe_text}, "
            "which is lower than many peers in its sector. "
            "This may represent undervaluation — or it may reflect known challenges."
        )
    elif alert_category == "GROWTH_WATCH":
        rev_text = f"{fmt_pct(revenue_growth)} revenue growth" if revenue_growth else "strong top-line growth"
        why_appears = (
            f"{company_name} ({ticker}) is showing {rev_text}, "
            "putting it in the higher-growth segment of its sector."
        )
    elif alert_category == "MOMENTUM_WATCH":
        ret_text = f"{fmt_pct(return_20d)} over the past 20 days" if return_20d else "sustained recent gains"
        why_appears = (
            f"{ticker} has posted {ret_text} and continues to trade above its moving averages — "
            "a sign of sustained price momentum."
        )
    elif alert_category == "DIVIDEND_QUALITY_WATCH":
        yield_text = f"{fmt_pct(dividend_yield)} dividend yield" if dividend_yield else "a meaningful dividend yield"
        why_appears = (
            f"{company_name} ({ticker}) offers {yield_text} and appears to have the financial strength "
            "to sustain it. Dividend-focused investors may find it worth reviewing."
        )
    elif alert_category == "VALUE_TRAP_RISK":
        why_appears = (
            f"{ticker} looks cheap on the surface, but multiple financial indicators suggest the "
            "low valuation may be justified by weak fundamentals. This is flagged as a potential value trap."
        )
    elif alert_category == "QUALITY_COMPOUNDER_WATCH":
        why_appears = (
            f"{company_name} ({ticker}) scored highly across quality, trend, and growth dimensions. "
            "It appears to be a steady business with improving financials."
        )
    else:
        why_appears = (
            f"{ticker} appeared in this scan based on its overall composite score of {fmt_num(total_score)}."
        )

    # ---------------------------------------------------------------
    # why_it_may_be_attractive
    # ---------------------------------------------------------------
    best_score = max(quality_score, growth_score, valuation_score, trend_score, momentum_score, dividend_score)
    if best_score == quality_score and quality_score > 50:
        attractive = (
            f"The business shows healthy profit margins{f' ({fmt_pct(profit_margin)})' if profit_margin else ''} "
            f"and{' positive free cash flow,' if free_cash_flow and free_cash_flow > 0 else ''} "
            "which indicates it generates real earnings without burning cash."
        )
    elif best_score == growth_score and growth_score > 50:
        attractive = (
            f"The company is growing its revenue"
            f"{f' at {fmt_pct(revenue_growth)} per year' if revenue_growth else ''}, "
            "suggesting an expanding business. Growth at a reasonable price can compound well over time."
        )
    elif best_score == valuation_score and valuation_score > 50:
        pe_str = f"a P/E ratio of {fmt_num(pe_ratio)}" if pe_ratio else "a below-average valuation multiple"
        attractive = (
            f"The stock trades at {pe_str}, which may offer a margin of safety "
            "relative to earnings if the business stays stable."
        )
    elif best_score == trend_score and trend_score > 50:
        sma_txt = f"{fmt_pct(pct_vs_sma200)} above its 200-day moving average" if pct_vs_sma200 else "above key trend lines"
        attractive = (
            f"The stock is {sma_txt}, signalling that the broader trend remains upward. "
            "Stocks above their long-term moving averages tend to attract ongoing institutional attention."
        )
    elif best_score == dividend_score and dividend_score > 40:
        attractive = (
            f"A dividend yield of {fmt_pct(dividend_yield)} provides income while you wait. "
            "Sustainable dividends from profitable companies can reduce the effective cost of holding."
        )
    else:
        attractive = (
            f"{ticker} has a composite score of {fmt_num(total_score)}/100, "
            "placing it in the top segment of the current scan. Worth a closer look at the fundamentals."
        )

    # ---------------------------------------------------------------
    # what_could_go_wrong
    # ---------------------------------------------------------------
    risks = []
    if alert_category == "VALUE_TRAP_RISK":
        risks.append("The low valuation may reflect permanently impaired fundamentals, not a temporary discount.")
    if debt_to_equity is not None and debt_to_equity > 2:
        risks.append(f"High debt-to-equity ratio ({fmt_num(debt_to_equity)}x) increases financial risk if earnings weaken.")
    if free_cash_flow is not None and free_cash_flow < 0:
        risks.append("Negative free cash flow means the company is consuming more cash than it generates.")
    if rsi is not None and rsi > 75:
        risks.append(f"RSI of {fmt_num(rsi)} suggests the stock may be overbought in the short term.")
    if revenue_growth is not None and revenue_growth < 0:
        risks.append("Revenue is declining, which puts future earnings under pressure.")
    if risk_score > 60:
        risks.append("The overall risk score is elevated — this stock has multiple caution flags.")
    if confidence == "LOW":
        risks.append("Data coverage is limited — many financial metrics are unavailable, making analysis less reliable.")
    if not risks:
        risks.append("No critical red flags detected, but all investments carry risk. Conditions can change quickly.")

    wrong = " ".join(risks)

    # ---------------------------------------------------------------
    # what_to_check_before_acting
    # ---------------------------------------------------------------
    checklist = [
        "- Latest earnings results: Did the company beat or miss? What did management say about the outlook?",
        "- Revenue trend: Is top-line growth accelerating, decelerating, or reversing?",
        "- Balance sheet health: How much debt does the company carry? Is cash flow covering interest payments?",
        "- Sector conditions: Is the broader sector in favour or facing headwinds right now?",
    ]
    if unusual_signal:
        checklist.append("- Reason for unusual volume: Look for recent news, analyst upgrades, or insider activity.")
    if alert_category == "DIVIDEND_QUALITY_WATCH":
        checklist.append("- Dividend history: Has the dividend been consistently maintained or grown over the past 5 years?")
    if alert_category in ("BREAKOUT_WATCH", "MOMENTUM_WATCH"):
        checklist.append("- Catalyst: What is driving the current price strength? News-driven moves can reverse quickly.")

    check_text = "\n".join(checklist)

    # ---------------------------------------------------------------
    # beginner_summary (1 sentence + ending tag)
    # ---------------------------------------------------------------
    if alert_category == "VALUE_TRAP_RISK":
        ending = "High risk — be careful."
        summary = f"{ticker} looks cheap, but financial indicators suggest the low price may be deserved. {ending}"
    elif risk_score > 65:
        ending = "High risk — be careful."
        summary = f"{ticker} shows some interesting signals but carries notable risk factors. {ending}"
    elif rating_label == "STRONG_WATCH" and confidence == "HIGH":
        ending = "Worth studying further."
        summary = f"{ticker} scores strongly across quality, trend, and growth with high-confidence data. {ending}"
    elif rating_label in ("STRONG_WATCH", "WATCH") and alert_category == "QUALITY_PULLBACK":
        ending = "Attractive watch — verify the fundamentals."
        summary = f"{ticker} is a quality business in a short-term pullback that may offer a better entry point. {ending}"
    elif rating_label in ("STRONG_WATCH", "WATCH"):
        ending = "Potential opportunity — needs confirmation."
        summary = f"{ticker} ranks well in this scan across multiple dimensions. {ending}"
    elif alert_category == "UNUSUAL_ACTIVITY":
        ending = "Research alert only — not a buy signal."
        summary = f"{ticker} is showing unusual trading activity that warrants checking for recent news. {ending}"
    else:
        ending = "Potential opportunity — needs confirmation."
        summary = f"{ticker} appeared in this scan and may be worth a basic fundamental review. {ending}"

    return {
        "why_it_appears":           why_appears,
        "why_it_may_be_attractive": attractive,
        "what_could_go_wrong":      wrong,
        "what_to_check_before_acting": check_text,
        "beginner_summary":         summary,
    }


def add_messages_to_df(df: pd.DataFrame) -> pd.DataFrame:
    """
    Apply build_beginner_messages to every row in df.
    Adds five message columns to the DataFrame.
    """
    if df.empty:
        for col in [
            "why_it_appears", "why_it_may_be_attractive",
            "what_could_go_wrong", "what_to_check_before_acting", "beginner_summary"
        ]:
            df[col] = None
        return df

    result = df.copy()
    message_cols = {
        "why_it_appears":              [],
        "why_it_may_be_attractive":    [],
        "what_could_go_wrong":         [],
        "what_to_check_before_acting": [],
        "beginner_summary":            [],
    }

    for _, row in result.iterrows():
        try:
            msgs = build_beginner_messages(row.to_dict())
        except Exception:
            msgs = {k: "N/A" for k in message_cols}

        for key in message_cols:
            message_cols[key].append(msgs.get(key, "N/A"))

    for col, values in message_cols.items():
        result[col] = values

    return result
