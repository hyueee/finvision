"""
Piotroski F-Score inspired 9-point financial health checklist + derived metrics.
Provides a pre-filter and conviction score on top of the main scoring system.
"""
from app.shared.utils import safe_float

MIN_PRICE      = 2.0        # skip near-zero stocks
MIN_MARKET_CAP = 500_000_000  # skip micro-caps (unreliable data)


def passes_prefilter(data: dict) -> tuple[bool, str]:
    price = safe_float(data.get("current_price"))
    mcap  = safe_float(data.get("market_cap"))
    if price < MIN_PRICE:
        return False, f"Price ${price:.2f} below ${MIN_PRICE} minimum"
    if mcap > 0 and mcap < MIN_MARKET_CAP:
        return False, f"Market cap ${mcap/1e6:.0f}M below $500M minimum"
    return True, ""


def compute_financial_health_score(data: dict) -> dict:
    """
    9-point Piotroski-inspired checklist:
      Profitability (P1-P3): ROA positive, OCF positive, FCF positive
      Leverage/Liquidity (L1-L3): D/E manageable, current ratio >= 1, OCF covers earnings
      Efficiency (E1-E3): Gross margin >= threshold, operating margin positive, revenue growing

    Returns health_score (0-9), fcf_yield, magic_formula_score, analyst_upside_pct,
    net_cash_per_share, conviction_count, conviction_label.
    """
    optional = lambda key: safe_float(data.get(key), None)
    roa, roe = optional("roa"), optional("roe")
    ocf, fcf = optional("operating_cash_flow"), optional("free_cash_flow")
    pm, om, gm = optional("profit_margin"), optional("operating_margin"), optional("gross_margin")
    de, cr, ni = optional("debt_to_equity"), optional("current_ratio"), optional("net_income")
    rev_g = optional("revenue_growth")
    if rev_g is not None and abs(rev_g) <= 5: rev_g *= 100  # Yahoo may return decimals

    sector  = (data.get("sector") or "").lower()
    is_bank = any(x in sector for x in ["financial", "bank", "insurance"])
    is_reit = "reit" in sector

    # ── Profitability ────────────────────────────────────────────────────────
    p1 = roa > 0 if roa is not None else None
    p2 = ocf > 0 if ocf is not None else None
    p3 = fcf > 0 if fcf is not None else None

    # ── Leverage / Liquidity ─────────────────────────────────────────────────
    if is_bank or is_reit:
        l1 = None                       # structurally incomparable; mark N/A
    else:
        de_limit = 300 if "utilit" in sector else 150
        l1 = 0 <= de < de_limit if de is not None else None

    l2 = cr >= 1.0 if cr is not None else None
    l3 = (ocf >= ni * 0.5) if (ni is not None and ocf is not None and ni > 0) else None

    # ── Efficiency ───────────────────────────────────────────────────────────
    if any(x in sector for x in ["tech", "software", "healthcare", "biotech"]):
        gm_bar = 40.0
    elif any(x in sector for x in ["energy", "material"]):
        gm_bar = 15.0
    else:
        gm_bar = 25.0

    e1 = gm >= gm_bar if gm is not None else None
    e2 = om > 0 if om is not None else None
    e3 = rev_g > 0 if rev_g is not None else None

    raw_checks = [p1, p2, p3, l1, l2, l3, e1, e2, e3]
    available_checks = [check for check in raw_checks if check is not None]
    passed_checks = sum(bool(check) for check in available_checks)
    health_score = round(passed_checks / len(available_checks) * 9, 1) if available_checks else 0.0
    health_completeness = round(len(available_checks) / 9 * 100, 1)

    checks = {
        "P1 ROA positive": p1, "P2 OCF positive": p2, "P3 FCF positive": p3,
        "L1 D/E manageable": l1, "L2 Current ratio >= 1": l2, "L3 OCF covers earnings": l3,
        "E1 Gross margin adequate": e1, "E2 Operating margin positive": e2, "E3 Revenue growing": e3,
    }

    # ── Derived Metrics ──────────────────────────────────────────────────────
    mcap = optional("market_cap")
    fcf_yield = round(fcf / mcap * 100, 2) if mcap and mcap > 0 and fcf is not None else None

    # Magic Formula proxy: earnings yield + ROA as capital efficiency
    ebit, ev = optional("ebit"), optional("enterprise_value")
    earnings_yield = round(ebit / ev * 100, 1) if ev and ev > 0 and ebit is not None else None
    magic_formula = round(earnings_yield + max(roa, 0), 1) if earnings_yield is not None and roa is not None else None

    # Analyst upside
    target, price = optional("target_mean_price"), optional("current_price")
    n_analysts = optional("number_of_analyst_opinions")
    analyst_upside = round((target / price - 1) * 100, 1) if price and price > 0 and target and target > 0 else None

    # Net cash per share
    cash, debt, shares = optional("total_cash"), optional("total_debt"), optional("shares_outstanding")
    net_cash_per_share = round((cash - debt) / shares, 2) if shares and shares > 0 and cash is not None and debt is not None else None

    # Conviction count (independent quality confirmations)
    conviction = 0
    if health_score >= 7 and len(available_checks) >= 6: conviction += 1
    if fcf_yield is not None and fcf_yield >= 3.0: conviction += 1
    if analyst_upside is not None and analyst_upside >= 10 and (n_analysts or 0) >= 3: conviction += 1
    if rev_g is not None and rev_g > 5: conviction += 1

    conviction_label = "VERY HIGH" if conviction == 4 else "HIGH" if conviction == 3 \
        else "MEDIUM" if conviction == 2 else "LOW" if conviction == 1 else "NONE"

    # ── ROIC (Return on Invested Capital) ───────────────────────────────────
    # ROIC = NOPAT / Invested Capital
    # NOPAT proxy = operating_income × (1 - 0.21 effective tax)
    # Invested Capital = total_assets - current_liabilities - cash
    total_assets, curr_liab = optional("total_assets"), optional("current_liabilities")
    oper_income = safe_float(data.get("ebit") or data.get("operating_income"), None)
    roic = None
    invested_cap = (total_assets - curr_liab - cash) if (total_assets is not None and total_assets > 0 and curr_liab is not None and curr_liab >= 0 and cash is not None) else 0
    if oper_income is not None and invested_cap > 0:
        nopat = oper_income * (1 - 0.21)
        roic  = round(nopat / invested_cap * 100, 1)

    # ROIC interpretation
    roic_label = ("Unavailable" if roic is None else "Excellent" if roic >= 20 else
                  "Good" if roic >= 12 else "Adequate" if roic >= 8 else
                  "Poor" if roic > 0 else "Negative")

    # Update conviction: ROIC > 15% counts
    if roic is not None and roic >= 15: conviction += 1
    if conviction == 5: conviction_label = "EXCEPTIONAL"
    else:
        conviction_label = ("VERY HIGH" if conviction == 4 else "HIGH" if conviction == 3
                            else "MEDIUM" if conviction == 2 else "LOW" if conviction == 1 else "NONE")

    return {
        "health_score":        health_score,
        "health_checks_available": len(available_checks),
        "health_data_completeness_pct": health_completeness,
        "health_checks":       checks,
        "fcf_yield":           fcf_yield,
        "magic_formula_score": magic_formula,
        "analyst_upside_pct":  analyst_upside,
        "net_cash_per_share":  net_cash_per_share,
        "roic":                roic,
        "roic_label":          roic_label,
        "conviction_count":    conviction,
        "conviction_label":    conviction_label,
    }
