from __future__ import annotations

from .utils import safe_float, fmt_pct, fmt_money, fmt_num


def _normalise_pct(val) -> float | None:
    """Convert decimal fractions (e.g. 0.25) to percentage (25.0). Leaves already-pct values alone."""
    f = safe_float(val)
    if f is None:
        return None
    if abs(f) < 5:
        return round(f * 100.0, 4)
    return f


def extract_fundamentals(raw: dict) -> dict:
    data: dict = {}

    # Revenue & growth
    data["revenue"] = safe_float(raw.get("total_revenue"))
    data["revenue_growth"] = _normalise_pct(raw.get("revenue_growth"))
    data["earnings_growth"] = _normalise_pct(raw.get("earnings_growth"))
    data["trailing_eps"] = safe_float(raw.get("trailing_eps"))
    data["forward_eps"] = safe_float(raw.get("forward_eps"))

    # Margins
    data["gross_margin"] = _normalise_pct(raw.get("gross_margins"))
    data["operating_margin"] = _normalise_pct(raw.get("operating_margins"))
    data["profit_margin"] = _normalise_pct(raw.get("profit_margins"))

    # Returns
    data["roe"] = _normalise_pct(raw.get("return_on_equity"))
    data["roa"] = _normalise_pct(raw.get("return_on_assets"))

    # Cash flow
    data["free_cash_flow"] = safe_float(raw.get("free_cashflow"))
    data["operating_cash_flow"] = safe_float(raw.get("operating_cashflow"))

    # Balance sheet
    data["total_cash"] = safe_float(raw.get("total_cash"))
    data["total_debt"] = safe_float(raw.get("total_debt"))
    data["debt_to_equity"] = safe_float(raw.get("debt_to_equity"))
    data["current_ratio"] = safe_float(raw.get("current_ratio"))
    data["quick_ratio"] = safe_float(raw.get("quick_ratio"))

    # Market / other
    data["market_cap"] = safe_float(raw.get("market_cap"))

    # Dividend
    data["dividend_yield"] = _normalise_pct(raw.get("dividend_yield"))
    data["payout_ratio"] = _normalise_pct(raw.get("payout_ratio"))

    # Valuation pass-through
    data["trailing_pe"] = safe_float(raw.get("trailing_pe"))
    data["forward_pe"] = safe_float(raw.get("forward_pe"))
    data["peg_ratio"] = safe_float(raw.get("peg_ratio"))
    data["price_to_book"] = safe_float(raw.get("price_to_book"))
    data["price_to_sales"] = safe_float(raw.get("price_to_sales"))
    data["ev_to_ebitda"] = safe_float(raw.get("ev_to_ebitda"))

    # Identity pass-through
    data["company_name"] = raw.get("long_name", raw.get("ticker", ""))
    data["sector"] = raw.get("sector", "")
    data["industry"] = raw.get("industry", "")

    return data


def fundamentals_summary(data: dict) -> str:
    parts = []

    rev = data.get("revenue")
    rev_g = data.get("revenue_growth")
    earn_g = data.get("earnings_growth")
    gm = data.get("gross_margin")
    om = data.get("operating_margin")
    pm = data.get("profit_margin")
    fcf = data.get("free_cash_flow")
    ocf = data.get("operating_cash_flow")
    name = data.get("company_name", "The company")

    # Revenue and growth
    if rev is not None and rev_g is not None:
        direction = "grew" if rev_g > 0 else "contracted"
        parts.append(
            f"{name} generated {fmt_money(rev)} in trailing revenue, which {direction} at {fmt_pct(rev_g)} year-over-year."
        )
    elif rev is not None:
        parts.append(f"{name} generated {fmt_money(rev)} in trailing revenue.")
    elif rev_g is not None:
        direction = "grew" if rev_g > 0 else "contracted"
        parts.append(f"Revenue {direction} at {fmt_pct(rev_g)} year-over-year.")

    if earn_g is not None:
        e_dir = "grew" if earn_g > 0 else "declined"
        parts.append(f"Earnings {e_dir} at {fmt_pct(earn_g)} over the same period.")

    # Margins
    margin_parts = []
    if gm is not None:
        margin_parts.append(f"gross margin of {fmt_pct(gm)}")
    if om is not None:
        margin_parts.append(f"operating margin of {fmt_pct(om)}")
    if pm is not None:
        margin_parts.append(f"net profit margin of {fmt_pct(pm)}")
    if margin_parts:
        parts.append(f"The business operates with a {', '.join(margin_parts)}.")

    # Cash generation
    if fcf is not None and ocf is not None:
        fcf_note = "positive" if fcf > 0 else "negative"
        parts.append(
            f"Free cash flow stands at {fmt_money(fcf)} ({fcf_note}), with operating cash flow of {fmt_money(ocf)}, "
            f"indicating {'healthy' if fcf > 0 else 'strained'} cash generation."
        )
    elif fcf is not None:
        parts.append(f"Free cash flow is {fmt_money(fcf)} ({'positive' if fcf > 0 else 'negative'}).")

    if not parts:
        return "Fundamental financial data is not available for this security."

    return " ".join(parts)


def balance_sheet_summary(data: dict) -> str:
    parts = []

    de = data.get("debt_to_equity")
    cr = data.get("current_ratio")
    qr = data.get("quick_ratio")
    cash = data.get("total_cash")
    debt = data.get("total_debt")
    name = data.get("company_name", "The company")

    # Leverage
    if de is not None:
        if de < 0.5:
            lev_note = f"carries very low leverage with a debt-to-equity ratio of {fmt_num(de)}"
        elif de < 1.0:
            lev_note = f"maintains moderate leverage at a debt-to-equity ratio of {fmt_num(de)}"
        elif de < 2.0:
            lev_note = f"has elevated leverage with a debt-to-equity ratio of {fmt_num(de)}"
        else:
            lev_note = f"carries high leverage with a debt-to-equity ratio of {fmt_num(de)}, which warrants monitoring"
        parts.append(f"{name} {lev_note}.")
    elif cash is not None and debt is not None:
        net_cash = cash - debt
        if net_cash > 0:
            parts.append(f"{name} holds a net cash position of {fmt_money(net_cash)}, indicating a strong balance sheet.")
        else:
            parts.append(f"{name} carries net debt of {fmt_money(abs(net_cash))}.")

    # Liquidity
    if cr is not None:
        if cr > 2.0:
            liq = f"strong liquidity (current ratio: {fmt_num(cr)})"
        elif cr > 1.0:
            liq = f"adequate liquidity (current ratio: {fmt_num(cr)})"
        else:
            liq = f"tight near-term liquidity (current ratio: {fmt_num(cr)}, below 1.0)"
        qr_note = f", quick ratio: {fmt_num(qr)}" if qr is not None else ""
        parts.append(f"The company shows {liq}{qr_note}.")

    if cash is not None and debt is not None and de is not None:
        if cash > debt:
            parts.append(f"Cash on hand of {fmt_money(cash)} exceeds total debt of {fmt_money(debt)}, providing financial flexibility.")

    if not parts:
        return "Balance sheet data is not available for this security."

    return " ".join(parts)
