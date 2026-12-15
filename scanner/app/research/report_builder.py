from __future__ import annotations

import re
from datetime import date

from .models import ScoreBreakdown, EventInfo, FilingInfo
from .utils import (
    safe_float, safe_str, fmt_pct, fmt_money, fmt_num,
    md_table, md_section, today_str
)


def _header_block(data: dict, scores: ScoreBreakdown, bucket: str, thesis: str, mode: str) -> str:
    ticker = safe_str(data.get("ticker"), "N/A")
    name = safe_str(data.get("long_name") or data.get("company_name"), ticker)
    price = safe_float(data.get("current_price"))
    mkt_cap = safe_float(data.get("market_cap"))
    total = scores.total_score
    grade = safe_str(scores.signal_quality, "N/A")
    daily_ret = safe_float(data.get("daily_return_pct"))

    header = f"# {ticker} — {name}\n"
    header += f"**Equity Research Report** | Generated: {today_str()} | Mode: `{mode}`\n\n"

    rows = [
        ["Ticker", ticker],
        ["Company", name],
        ["Sector", safe_str(data.get("sector"), "N/A")],
        ["Industry", safe_str(data.get("industry"), "N/A")],
        ["Country", safe_str(data.get("country"), "N/A")],
        ["Exchange", safe_str(data.get("exchange"), "N/A")],
        ["Current Price", f"${fmt_num(price)}" if price else "N/A"],
        ["Daily Return", fmt_pct(daily_ret) if daily_ret is not None else "N/A"],
        ["Market Cap", fmt_money(mkt_cap) if mkt_cap else "N/A"],
        ["Research Score", f"{fmt_num(total)}/100" if total is not None else "N/A"],
        ["Signal Quality", grade],
        ["Classification", bucket.replace("_", " ")],
        ["Mode", mode.replace("_", " ")],
    ]
    header += md_table(["Field", "Value"], rows)
    header += f"\n\n> **Thesis**: {thesis}\n"
    return header


def build_markdown_report(
    data: dict,
    scores: ScoreBreakdown,
    analysis: dict,
    peer_narrative: str,
    event: EventInfo,
    filing: FilingInfo,
    mode: str,
) -> str:
    sections = []

    # ── Header ───────────────────────────────────────────────────────────────
    sections.append(_header_block(
        data, scores,
        bucket=analysis.get("investment_bucket", "UNKNOWN"),
        thesis=analysis.get("thesis", ""),
        mode=mode,
    ))
    sections.append("---")

    # ── 1. Executive Summary ─────────────────────────────────────────────────
    sections.append(md_section("Executive Summary", analysis.get("executive_summary", "Data not available.")))
    sections.append("---")

    # ── 2. Company Overview ───────────────────────────────────────────────────
    desc = safe_str(data.get("long_business_summary"), "Business description not available.")
    overview_rows = [
        ["Sector", safe_str(data.get("sector"), "N/A")],
        ["Industry", safe_str(data.get("industry"), "N/A")],
        ["Country", safe_str(data.get("country"), "N/A")],
        ["Exchange", safe_str(data.get("exchange"), "N/A")],
        ["Currency", safe_str(data.get("currency"), "N/A")],
    ]
    overview_body = md_table(["Field", "Value"], overview_rows) + f"\n\n{desc}"
    sections.append(md_section("Company Overview", overview_body))
    sections.append("---")

    # ── 3. Price & Trend Analysis ─────────────────────────────────────────────
    sma20 = safe_float(data.get("sma_20"))
    sma50 = safe_float(data.get("sma_50"))
    sma200 = safe_float(data.get("sma_200"))
    ema21 = safe_float(data.get("ema_21"))
    rsi = safe_float(data.get("rsi_14"))
    atr = safe_float(data.get("atr_14"))
    r20 = safe_float(data.get("return_20d_pct"))
    r60 = safe_float(data.get("return_60d_pct"))
    r1y = safe_float(data.get("return_1y_pct"))
    pct_s50 = safe_float(data.get("pct_vs_sma50"))
    pct_s200 = safe_float(data.get("pct_vs_sma200"))
    p52h = safe_float(data.get("pct_from_52w_high"))
    p52l = safe_float(data.get("pct_from_52w_low"))

    trend_rows = [
        ["SMA 20", fmt_num(sma20) if sma20 else "N/A"],
        ["SMA 50", fmt_num(sma50) if sma50 else "N/A"],
        ["SMA 200", fmt_num(sma200) if sma200 else "N/A"],
        ["EMA 21", fmt_num(ema21) if ema21 else "N/A"],
        ["RSI 14", fmt_num(rsi, 1) if rsi else "N/A"],
        ["ATR 14", fmt_num(atr) if atr else "N/A"],
        ["Return 20d", fmt_pct(r20) if r20 is not None else "N/A"],
        ["Return 60d", fmt_pct(r60) if r60 is not None else "N/A"],
        ["Return 1Y", fmt_pct(r1y) if r1y is not None else "N/A"],
        ["% vs SMA50", fmt_pct(pct_s50) if pct_s50 is not None else "N/A"],
        ["% vs SMA200", fmt_pct(pct_s200) if pct_s200 is not None else "N/A"],
        ["% from 52W High", fmt_pct(p52h) if p52h is not None else "N/A"],
        ["% from 52W Low", fmt_pct(p52l) if p52l is not None else "N/A"],
    ]
    trend_body = md_table(["Metric", "Value"], trend_rows)
    trend_body += f"\n\n{analysis.get('price_narrative', '')}"
    sections.append(md_section("Price & Trend Analysis", trend_body))
    sections.append("---")

    # ── 4. Financial Performance ──────────────────────────────────────────────
    rev = safe_float(data.get("total_revenue") or data.get("revenue"))
    rg = safe_float(data.get("revenue_growth"))
    eg = safe_float(data.get("earnings_growth"))
    gm = safe_float(data.get("gross_margin") or data.get("gross_margins"))
    om = safe_float(data.get("operating_margin") or data.get("operating_margins"))
    pm = safe_float(data.get("profit_margin") or data.get("profit_margins"))
    eps_t = safe_float(data.get("trailing_eps"))
    eps_f = safe_float(data.get("forward_eps"))

    fin_rows = [
        ["Revenue (TTM)", fmt_money(rev) if rev else "N/A"],
        ["Revenue Growth (YoY)", fmt_pct(rg) if rg is not None else "N/A"],
        ["Earnings Growth (YoY)", fmt_pct(eg) if eg is not None else "N/A"],
        ["Gross Margin", fmt_pct(gm) if gm is not None else "N/A"],
        ["Operating Margin", fmt_pct(om) if om is not None else "N/A"],
        ["Net Profit Margin", fmt_pct(pm) if pm is not None else "N/A"],
        ["Trailing EPS", fmt_num(eps_t) if eps_t else "N/A"],
        ["Forward EPS", fmt_num(eps_f) if eps_f else "N/A"],
    ]
    fin_body = md_table(["Metric", "Value"], fin_rows)
    fin_body += f"\n\n{analysis.get('fundamentals_narrative', '')}"
    sections.append(md_section("Financial Performance Review", fin_body))
    sections.append("---")

    # ── 5. Balance Sheet & Financial Strength ─────────────────────────────────
    cash = safe_float(data.get("total_cash"))
    debt = safe_float(data.get("total_debt"))
    de = safe_float(data.get("debt_to_equity"))
    cr = safe_float(data.get("current_ratio"))
    qr = safe_float(data.get("quick_ratio"))
    fcf = safe_float(data.get("free_cash_flow"))
    ocf = safe_float(data.get("operating_cash_flow"))
    roe = safe_float(data.get("roe") or data.get("return_on_equity"))
    roa = safe_float(data.get("roa") or data.get("return_on_assets"))

    bs_rows = [
        ["Total Cash", fmt_money(cash) if cash else "N/A"],
        ["Total Debt", fmt_money(debt) if debt else "N/A"],
        ["Net Cash", fmt_money(cash - debt) if cash and debt else "N/A"],
        ["Debt / Equity", fmt_num(de) if de is not None else "N/A"],
        ["Current Ratio", fmt_num(cr) if cr is not None else "N/A"],
        ["Quick Ratio", fmt_num(qr) if qr is not None else "N/A"],
        ["Free Cash Flow", fmt_money(fcf) if fcf else "N/A"],
        ["Operating Cash Flow", fmt_money(ocf) if ocf else "N/A"],
        ["Return on Equity", fmt_pct(roe) if roe is not None else "N/A"],
        ["Return on Assets", fmt_pct(roa) if roa is not None else "N/A"],
    ]
    bs_body = md_table(["Metric", "Value"], bs_rows)
    bs_body += f"\n\n{analysis.get('balance_sheet_narrative', '')}"
    sections.append(md_section("Balance Sheet & Financial Strength", bs_body))
    sections.append("---")

    # ── 6. Valuation Discussion ────────────────────────────────────────────────
    pe = safe_float(data.get("trailing_pe"))
    fpe = safe_float(data.get("forward_pe"))
    ptb = safe_float(data.get("price_to_book"))
    pts = safe_float(data.get("price_to_sales"))
    peg = safe_float(data.get("peg_ratio"))
    ev_eb = safe_float(data.get("ev_to_ebitda"))
    target = safe_float(data.get("target_mean_price"))
    analyst_count = data.get("analyst_count")
    curr_price = safe_float(data.get("current_price"))

    val_rows = [
        ["Trailing P/E", fmt_num(pe) + "x" if pe else "N/A"],
        ["Forward P/E", fmt_num(fpe) + "x" if fpe else "N/A"],
        ["PEG Ratio", fmt_num(peg) if peg else "N/A"],
        ["Price / Book", fmt_num(ptb) + "x" if ptb else "N/A"],
        ["Price / Sales", fmt_num(pts) + "x" if pts else "N/A"],
        ["EV / EBITDA", fmt_num(ev_eb) + "x" if ev_eb else "N/A"],
        ["Analyst Target", f"${fmt_num(target)}" if target else "N/A"],
        ["Analyst Count", str(analyst_count) if analyst_count else "N/A"],
        ["Implied Upside", fmt_pct((target - curr_price) / curr_price * 100) if target and curr_price else "N/A"],
    ]
    val_body = md_table(["Metric", "Value"], val_rows)
    val_body += f"\n\n{analysis.get('valuation_narrative', '')}"
    sections.append(md_section("Valuation Discussion", val_body))
    sections.append("---")

    # ── 7. Shareholder Return ─────────────────────────────────────────────────
    dy = safe_float(data.get("dividend_yield"))
    pr = safe_float(data.get("payout_ratio"))

    div_rows = [
        ["Dividend Yield", fmt_pct(dy) if dy is not None else "None"],
        ["Payout Ratio", fmt_pct(pr) if pr is not None else "N/A"],
        ["Free Cash Flow", fmt_money(fcf) if fcf else "N/A"],
    ]
    div_body = md_table(["Metric", "Value"], div_rows)
    div_body += f"\n\n{analysis.get('dividend_narrative', '')}"
    sections.append(md_section("Shareholder Return", div_body))
    sections.append("---")

    # ── 8. Earnings / Catalyst Review ────────────────────────────────────────
    event_tag = safe_str(event.event_tag, "N/A") if event else "N/A"
    earnings_date = safe_str(event.earnings_date, "N/A") if event else "N/A"
    days_to = event.days_to_earnings if event else None
    ev_note = safe_str(event.event_note, "") if event else ""

    ev_rows = [
        ["Event Tag", event_tag],
        ["Earnings Date", earnings_date],
        ["Days to Earnings", str(days_to) if days_to is not None else "N/A"],
        ["Has Upcoming Earnings", str(event.has_upcoming_earnings) if event else "N/A"],
    ]
    ev_body = md_table(["Field", "Value"], ev_rows)
    ev_body += f"\n\n{ev_note}"
    sections.append(md_section("Earnings & Catalyst Review", ev_body))
    sections.append("---")

    # ── 9. Competitor / Peer Comparison ──────────────────────────────────────
    peer_body = peer_narrative or "Peer comparison data is not available."
    sections.append(md_section("Competitor & Peer Comparison", peer_body))
    sections.append("---")

    # ── 10. SEC / Filing Overview ─────────────────────────────────────────────
    if filing and filing.cik:
        filing_rows = [
            ["CIK", safe_str(filing.cik, "N/A")],
            ["Latest 10-K", f"[View Filing]({filing.latest_10k_url})" if filing.latest_10k_url else "N/A"],
            ["Latest 10-Q", f"[View Filing]({filing.latest_10q_url})" if filing.latest_10q_url else "N/A"],
            ["Latest 8-K", f"[View Filing]({filing.latest_8k_url})" if filing.latest_8k_url else "N/A"],
            ["Total Filings (Recent)", str(filing.filing_count) if filing.filing_count else "N/A"],
        ]
        filing_body = md_table(["Field", "Value"], filing_rows)
        if filing.recent_filings_summary:
            filing_body += f"\n\n**Recent Filings Summary:**\n\n```\n{filing.recent_filings_summary}\n```"
    else:
        summary = safe_str(filing.recent_filings_summary, "") if filing else ""
        filing_body = summary or "SEC EDGAR filings data is not available. This may apply to non-US listed securities."

    sections.append(md_section("SEC / Filing Overview", filing_body))
    sections.append("---")

    # ── 11. Risk Analysis ─────────────────────────────────────────────────────
    sections.append(md_section("Risk Analysis", analysis.get("risk_section", "Risk data not available.")))
    sections.append("---")

    # ── 12. Opportunity Analysis ───────────────────────────────────────────────
    sections.append(md_section("Opportunity Analysis", analysis.get("opportunity_section", "Opportunity data not available.")))
    sections.append("---")

    # ── 13. SWOT Summary ──────────────────────────────────────────────────────
    swot = analysis.get("swot", {})
    swot_body = ""
    if swot:
        swot_body += "### Strengths\n" + swot.get("strengths", "N/A") + "\n\n"
        swot_body += "### Weaknesses\n" + swot.get("weaknesses", "N/A") + "\n\n"
        swot_body += "### Opportunities\n" + swot.get("opportunities", "N/A") + "\n\n"
        swot_body += "### Threats\n" + swot.get("threats", "N/A")
    else:
        swot_body = "SWOT data not available."
    sections.append(md_section("SWOT Summary", swot_body))
    sections.append("---")

    # ── 14. Scenario Analysis ─────────────────────────────────────────────────
    scenarios = analysis.get("scenarios", {})
    scenario_body = ""
    if scenarios:
        scenario_body += "### Bull Case\n\n" + scenarios.get("bull", "N/A") + "\n\n"
        scenario_body += "### Base Case\n\n" + scenarios.get("base", "N/A") + "\n\n"
        scenario_body += "### Bear Case\n\n" + scenarios.get("bear", "N/A")
    else:
        scenario_body = "Scenario data not available."
    sections.append(md_section("Scenario Analysis", scenario_body))
    sections.append("---")

    # ── 15. Final Research Conclusion ─────────────────────────────────────────
    sections.append(md_section("Final Research Conclusion", analysis.get("conclusion", "Conclusion not available.")))
    sections.append("---")

    # ── 16. Appendix / Data Snapshot ─────────────────────────────────────────
    score_rows = [
        ["Quality Score", fmt_num(scores.quality_score) if scores.quality_score is not None else "N/A"],
        ["Growth Score", fmt_num(scores.growth_score) if scores.growth_score is not None else "N/A"],
        ["Valuation Score", fmt_num(scores.valuation_score) if scores.valuation_score is not None else "N/A"],
        ["Balance Sheet Score", fmt_num(scores.balance_sheet_score) if scores.balance_sheet_score is not None else "N/A"],
        ["Profitability Score", fmt_num(scores.profitability_score) if scores.profitability_score is not None else "N/A"],
        ["Event Score", fmt_num(scores.event_score) if scores.event_score is not None else "N/A"],
        ["Total Score", fmt_num(scores.total_score) if scores.total_score is not None else "N/A"],
        ["Signal Quality", safe_str(scores.signal_quality, "N/A")],
        ["Mode Used", safe_str(scores.mode_used, "N/A")],
        ["Classification", analysis.get("investment_bucket", "N/A")],
        ["Signal Regime", analysis.get("signal_regime", "N/A")],
        ["Caution Flags", ", ".join(analysis.get("caution_flags", [])) or "None"],
    ]
    appendix_body = "### Score Breakdown\n\n" + md_table(["Metric", "Value"], score_rows)
    sections.append(md_section("Appendix / Data Snapshot", appendix_body))

    # ── Footer ────────────────────────────────────────────────────────────────
    sections.append(
        "\n*Report generated by FinVision Research Engine — for research purposes only. "
        "Not financial advice. Data sourced from Yahoo Finance and may be delayed.*"
    )

    return "\n\n".join(sections)


def build_txt_report(markdown: str) -> str:
    """Strip markdown formatting for a plain text version."""
    text = markdown

    # Remove bold/italic
    text = re.sub(r"\*\*\*(.+?)\*\*\*", r"\1", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    text = re.sub(r"_(.+?)_", r"\1", text)

    # Remove headings markers
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)

    # Remove blockquotes
    text = re.sub(r"^>\s+", "", text, flags=re.MULTILINE)

    # Remove inline code
    text = re.sub(r"`{1,3}([^`]+)`{1,3}", r"\1", text)

    # Remove horizontal rules
    text = re.sub(r"^---+$", "-" * 60, text, flags=re.MULTILINE)

    # Clean up markdown links: [text](url) -> text (url)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)

    # Remove remaining bare URLs in angle brackets
    text = re.sub(r"<(https?://[^>]+)>", r"\1", text)

    # Remove table pipe formatting — convert to spaced text
    def clean_table_line(line: str) -> str:
        if "|" in line:
            cells = [c.strip() for c in line.split("|") if c.strip()]
            return "  |  ".join(cells)
        return line

    lines = text.split("\n")
    lines = [clean_table_line(ln) for ln in lines]
    text = "\n".join(lines)

    # Collapse excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()
