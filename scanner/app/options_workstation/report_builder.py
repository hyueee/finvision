"""
report_builder.py — Markdown and plain-text report generation.

Builds human-readable research reports from scanner and analyzer outputs.
No trade signals. All language is research-oriented.
Footer: "Research purposes only. Not financial advice. Not a trade signal."
"""
import re
from .utils import today_str, fmt_pct, fmt_num, fmt_money, safe_float

try:
    import pandas as pd
except ImportError:
    pd = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_FOOTER = (
    "\n\n---\n"
    "*Research purposes only. Not financial advice. Not a trade signal. "
    "All strategies are presented for educational study only. "
    "Options trading involves significant risk and is not suitable for all investors.*"
)

_DISCLAIMER = (
    "> **Disclaimer:** This report is for research and educational purposes only. "
    "It does not constitute financial advice, investment advice, or a trade signal. "
    "Options involve significant risk, including the possible loss of the entire premium paid. "
    "Always consult a licensed financial professional before making investment decisions."
)


def _safe_str(val, default="N/A") -> str:
    if val is None:
        return default
    return str(val)


def _pct_str(val, default="N/A") -> str:
    v = safe_float(val)
    if v is None:
        return default
    return fmt_pct(v)


def _rating_emoji(rating: str) -> str:
    return {
        "EXCELLENT": "★★★★★",
        "GOOD":      "★★★★☆",
        "WATCHLIST": "★★★☆☆",
        "AVOID":     "★☆☆☆☆",
    }.get(rating, "☆☆☆☆☆")


# ---------------------------------------------------------------------------
# Scanner report
# ---------------------------------------------------------------------------

def build_scanner_report(df: "pd.DataFrame") -> str:
    """
    Build a Markdown report summarising scanner results.

    Includes top 20 candidates, category breakdown, and avoid list.
    """
    date_str = today_str()
    lines = [
        f"# Options Research Scanner Report",
        f"**Date:** {date_str}",
        "",
        _DISCLAIMER,
        "",
    ]

    if pd is None or df is None or df.empty:
        lines.append("*No data available. Run the scanner first.*")
        lines.append(_FOOTER)
        return "\n".join(lines)

    total = len(df)
    skipped_count = int(df["skipped"].sum()) if "skipped" in df.columns else 0
    rated_df = df[~df.get("skipped", pd.Series([False] * len(df))).astype(bool)].copy() if "skipped" in df.columns else df.copy()

    # Summary stats
    lines += [
        f"## Summary",
        f"- **Tickers scanned:** {total}",
        f"- **Qualified candidates:** {len(rated_df)}",
        f"- **Skipped / pre-filtered:** {skipped_count}",
        "",
    ]

    # Top 20 candidates
    lines.append("## Top 20 Candidates (Ranked by Score)")
    lines.append("")

    top20 = rated_df.head(20)
    if top20.empty:
        lines.append("*No qualified candidates found.*")
    else:
        # Table header
        lines.append(
            "| # | Ticker | Company | Trend | IV | Score | Rating | Category | Top Strategy |"
        )
        lines.append(
            "|---|--------|---------|-------|----|-------|--------|----------|--------------|"
        )
        for i, row in top20.iterrows():
            idx = list(top20.index).index(i) + 1
            ticker = _safe_str(row.get("ticker"))
            company = _safe_str(row.get("company_name"))[:25]
            trend = _safe_str(row.get("trend"))
            iv = _safe_str(row.get("iv_label"))
            score = f"{safe_float(row.get('total_options_score'), 0):.1f}"
            rating = _safe_str(row.get("rating"))
            cat = _safe_str(row.get("category")).replace("_", " ")
            strat = _safe_str(row.get("top_strategy_1"))
            lines.append(
                f"| {idx} | **{ticker}** | {company} | {trend} | {iv} | {score} | {rating} | {cat} | {strat} |"
            )

    lines.append("")

    # Category breakdown
    lines.append("## Category Breakdown")
    lines.append("")
    if "category" in rated_df.columns:
        cat_counts = rated_df["category"].value_counts()
        for cat, count in cat_counts.items():
            lines.append(f"- **{cat.replace('_', ' ')}:** {count} tickers")
    else:
        lines.append("*Category data unavailable.*")
    lines.append("")

    # Top candidates per category
    categories_of_interest = [
        "HIGH_IV_PREMIUM_SELLING_WATCH",
        "LOW_IV_LONG_PREMIUM_WATCH",
        "TRENDING_DIRECTIONAL_OPTIONS_WATCH",
        "RANGE_BOUND_INCOME_WATCH",
        "EVENT_IV_WATCH",
        "HIGH_LIQUIDITY_OPTIONS_WATCH",
    ]

    for cat in categories_of_interest:
        if "category" not in rated_df.columns:
            break
        cat_df = rated_df[rated_df["category"] == cat].head(5)
        if cat_df.empty:
            continue
        lines.append(f"### {cat.replace('_', ' ').title()}")
        tickers_in_cat = ", ".join(cat_df["ticker"].tolist())
        lines.append(f"Tickers worth studying: **{tickers_in_cat}**")
        lines.append("")

    # Avoid list
    lines.append("## Tickers to Avoid for Now")
    lines.append("")
    if "category" in df.columns:
        avoid_df = df[df["category"] == "AVOID_LOW_LIQUIDITY"]
        if not avoid_df.empty:
            avoid_tickers = ", ".join(avoid_df["ticker"].tolist())
            lines.append(
                f"The following tickers failed liquidity filters and are flagged to **avoid for now**: "
                f"{avoid_tickers}"
            )
        else:
            lines.append("No tickers explicitly flagged as avoid-low-liquidity in this scan.")
    else:
        lines.append("*Avoid list unavailable.*")

    lines.append("")

    # Score dimension averages
    score_cols = [
        "stock_liquidity_score", "options_liquidity_score", "spread_quality_score",
        "iv_score", "trend_score", "event_score", "risk_score",
    ]
    available_cols = [c for c in score_cols if c in rated_df.columns]
    if available_cols:
        lines.append("## Average Score Dimensions (Qualified Candidates)")
        lines.append("")
        lines.append("| Dimension | Average Score |")
        lines.append("|-----------|---------------|")
        for col in available_cols:
            avg = rated_df[col].mean()
            lines.append(f"| {col.replace('_', ' ').title()} | {avg:.1f} |")
        lines.append("")

    lines.append(_FOOTER)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Analyzer report
# ---------------------------------------------------------------------------

def build_analyzer_report(ticker: str, analysis: dict) -> str:
    """
    Build a comprehensive Markdown analysis report for a single stock.

    Sections: Stock Profile, Trend, Volatility, Option Chain Liquidity,
    Event Risk, Top Strategies to Study, Strategies to Avoid,
    Market Context, Overall Summary.
    """
    date_str = today_str()
    company = _safe_str(analysis.get("company_name"), ticker)
    trend = _safe_str(analysis.get("trend"), "N/A")
    iv_label = _safe_str(analysis.get("iv_label"), "UNKNOWN")
    rating = _safe_str(analysis.get("rating"), "N/A")
    rating_stars = _rating_emoji(rating)
    market_context = analysis.get("market_context") or {}
    market_regime = _safe_str(market_context.get("market_regime"), "N/A")
    narrative = analysis.get("narrative") or {}
    chain_summary = analysis.get("chain_summary") or {}
    top_strategies = analysis.get("top_strategies") or []
    avoid_strategies = analysis.get("avoid_strategies") or []
    strat_explanations = analysis.get("strategy_explanations") or {}
    ranked = analysis.get("ranked_strategies") or []

    price = safe_float(analysis.get("current_price"))
    avg_iv = safe_float(analysis.get("avg_iv"))
    iv_pct = f"{avg_iv * 100:.1f}%" if avg_iv is not None else "N/A"

    lines = [
        f"# {ticker} — Options Research Analysis",
        f"**Company:** {company}",
        f"**Date:** {date_str}",
        f"**Trend:** {trend}  |  **IV:** {iv_label} ({iv_pct})  |  **Market Regime:** {market_regime}",
        f"**Overall Rating:** {rating} {rating_stars}  |  **Score:** {analysis.get('total_options_score', 0):.1f}/100",
        "",
        _DISCLAIMER,
        "",
        "---",
        "",
    ]

    # --- Stock Profile ---
    lines += [
        "## Stock Profile",
        "",
        f"| Field | Value |",
        f"|-------|-------|",
        f"| Ticker | {ticker} |",
        f"| Company | {company} |",
        f"| Sector | {_safe_str(analysis.get('sector'))} |",
        f"| Industry | {_safe_str(analysis.get('industry'))} |",
        f"| Exchange | {_safe_str(analysis.get('exchange'))} |",
        f"| Current Price | ${fmt_num(price)} |",
        f"| Market Cap | {fmt_money(analysis.get('market_cap'))} |",
        f"| Beta | {fmt_num(analysis.get('beta'))} |",
        f"| 52-Week High | ${fmt_num(analysis.get('high_52w'))} |",
        f"| 52-Week Low | ${fmt_num(analysis.get('low_52w'))} |",
        f"| Avg Daily Volume | {safe_float(analysis.get('avg_volume'), 0):,.0f} |",
        f"| SMA 20 | ${fmt_num(analysis.get('sma_20'))} |",
        f"| SMA 50 | ${fmt_num(analysis.get('sma_50'))} |",
        f"| SMA 200 | ${fmt_num(analysis.get('sma_200'))} |",
        f"| RSI (14) | {fmt_num(analysis.get('rsi_14'), 1)} |",
        f"| ATR (14) | ${fmt_num(analysis.get('atr_14'))} ({fmt_num(analysis.get('atr_pct'), 1)}%) |",
        f"| 5-Day Return | {_pct_str(analysis.get('return_5d_pct'))} |",
        f"| 20-Day Return | {_pct_str(analysis.get('return_20d_pct'))} |",
        f"| 60-Day Return | {_pct_str(analysis.get('return_60d_pct'))} |",
        f"| % vs SMA50 | {fmt_num(analysis.get('pct_vs_sma50'), 1)}% |",
        f"| % vs SMA200 | {fmt_num(analysis.get('pct_vs_sma200'), 1)}% |",
        "",
    ]

    # --- Trend Analysis ---
    lines += [
        "## Trend Analysis",
        "",
        narrative.get("trend_summary", "_Trend data unavailable._"),
        "",
        f"**Trend Classification:** `{trend}`",
        "",
    ]

    # --- Volatility Summary ---
    lines += [
        "## Volatility Summary",
        "",
        narrative.get("volatility_summary", "_Volatility data unavailable._"),
        "",
        f"**Implied Volatility (ATM avg):** {iv_pct}",
        f"**IV Label:** {iv_label}",
        f"**Expected Move:** {_safe_str(analysis.get('expected_move'), 'N/A')}",
        "",
        f"> {_safe_str(analysis.get('iv_environment_note'))}",
        "",
        f"> *{_safe_str(analysis.get('iv_rank_note'))}*",
        "",
        f"> *{_safe_str(analysis.get('greeks_note'))}*",
        "",
    ]

    # --- Option Chain Liquidity ---
    lines += [
        "## Option Chain Liquidity",
        "",
        narrative.get("liquidity_summary", "_Liquidity data unavailable._"),
        "",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Chain Available | {'Yes' if analysis.get('chain_available') else 'No'} |",
        f"| Total Qualified Contracts | {chain_summary.get('total_contracts', 0)} |",
        f"| Avg Contract Volume | {chain_summary.get('avg_volume', 0):.0f} |",
        f"| Avg Open Interest | {chain_summary.get('avg_oi', 0):.0f} |",
        f"| Avg Bid-Ask Spread | {chain_summary.get('avg_spread_pct', 0):.1f}% |",
        f"| % Contracts with Tight Spread | {chain_summary.get('pct_liquid', 0):.1f}% |",
        f"| Best Expiry (by volume) | {_safe_str(chain_summary.get('best_dte'))} DTE |",
        f"| Liquidity Score | {chain_summary.get('liquidity_score', 0):.0f}/100 |",
        "",
    ]

    # --- Event Risk ---
    lines += [
        "## Event Risk",
        "",
        narrative.get("event_summary", "_Event data unavailable._"),
        "",
        f"**Upcoming Earnings:** {'Yes' if analysis.get('has_upcoming_earnings') else 'No / Not detected'}",
        f"**Earnings Date:** {_safe_str(analysis.get('earnings_date'))}",
        f"**Days to Earnings:** {_safe_str(analysis.get('days_to_earnings'))}",
        "",
    ]

    # --- Top Strategies to Study ---
    lines += [
        "## Top Strategies Worth Studying",
        "",
        narrative.get("strategy_recommendation", "_No strategies met the threshold._"),
        "",
    ]
    if top_strategies:
        for s in top_strategies:
            name = s["strategy_name"]
            score = s["total_strategy_score"]
            exp = strat_explanations.get(name, {})
            lines += [
                f"### {name} — Score: {score:.0f}/100",
                "",
                f"**What it is:** {exp.get('what_it_is', 'N/A')}",
                "",
                f"**When to study:** {exp.get('when_to_study', 'N/A')}",
                "",
                f"**Maximum risk:** {exp.get('max_risk', 'N/A')}",
                "",
                f"**Beginner note:** {exp.get('beginner_note', 'N/A')}",
                "",
                f"| Score Dimension | Score |",
                f"|-----------------|-------|",
                f"| Direction Fit | {s.get('direction_fit', 0)} |",
                f"| Volatility Fit | {s.get('volatility_fit', 0)} |",
                f"| Liquidity Fit | {s.get('liquidity_fit', 0)} |",
                f"| Event Fit | {s.get('event_fit', 0)} |",
                f"| Theta Fit | {s.get('theta_fit', 0)} |",
                f"| Risk Fit | {s.get('risk_fit', 0)} |",
                f"| Beginner Suitability | {s.get('beginner_suitability_score', 0)} |",
                "",
            ]
    else:
        lines.append("*No strategies scored above the minimum threshold at this time.*")
        lines.append("")

    # --- Strategies to Avoid ---
    lines += [
        "## Strategies to Avoid for Now",
        "",
        narrative.get("avoid_summary", "_No strategies flagged._"),
        "",
    ]
    if avoid_strategies:
        for s in avoid_strategies[:5]:  # cap at 5 for brevity
            name = s["strategy_name"]
            reason = s.get("avoid_reason") or f"Score too low ({s.get('total_strategy_score', 0):.0f}/100)"
            lines.append(f"- **{name}:** {reason}")
        lines.append("")
    else:
        lines.append("*No strategies specifically flagged as avoid at this time.*")
        lines.append("")

    # --- Full Strategy Ranking ---
    if ranked:
        lines += [
            "## Full Strategy Ranking",
            "",
            "| Strategy | Total Score | Avoid? | Avoid Reason |",
            "|----------|------------|--------|--------------|",
        ]
        for s in ranked:
            avoid_flag = "Yes" if s.get("should_avoid") else "No"
            avoid_reason = s.get("avoid_reason") or "-"
            lines.append(
                f"| {s['strategy_name']} | {s['total_strategy_score']:.0f} | {avoid_flag} | {avoid_reason} |"
            )
        lines.append("")

    # --- Market Context ---
    lines += [
        "## Market Context",
        "",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| VIX Level | {fmt_num(market_context.get('vix_level'), 1)} |",
        f"| VIX Label | {_safe_str(market_context.get('vix_label'))} |",
        f"| Market Regime | {market_regime} |",
        f"| SPY 20-Day Return | {_pct_str(market_context.get('spy_return_20d'))} |",
        f"| QQQ 20-Day Return | {_pct_str(market_context.get('qqq_return_20d'))} |",
        f"| SPY Above SMA50 | {_safe_str(market_context.get('spy_above_sma50'))} |",
        f"| QQQ Above SMA50 | {_safe_str(market_context.get('qqq_above_sma50'))} |",
        "",
        market_context.get("market_note", ""),
        "",
    ]

    # --- Score Breakdown ---
    lines += [
        "## Score Breakdown",
        "",
        f"| Dimension | Score | Weight |",
        f"|-----------|-------|--------|",
        f"| Stock Liquidity | {analysis.get('stock_liquidity_score', 0):.0f} | 15% |",
        f"| Options Liquidity | {analysis.get('options_liquidity_score', 0):.0f} | 30% |",
        f"| Spread Quality | {analysis.get('spread_quality_score', 0):.0f} | 20% |",
        f"| IV Environment | {analysis.get('iv_score', 0):.0f} | 10% |",
        f"| Trend Score | {analysis.get('trend_score', 0):.0f} | 15% |",
        f"| Event Score | {analysis.get('event_score', 0):.0f} | 5% |",
        f"| Risk Safety | {analysis.get('risk_score', 0):.0f} | 5% |",
        f"| **Total** | **{analysis.get('total_options_score', 0):.1f}** | **100%** |",
        "",
    ]

    # --- Overall Summary ---
    lines += [
        "## Overall Summary",
        "",
        narrative.get("overall_summary", "_Summary unavailable._"),
        "",
    ]

    if analysis.get("error"):
        lines += [
            "## Errors / Warnings",
            "",
            f"An error occurred during analysis: `{analysis['error']}`",
            "",
        ]

    lines.append(_FOOTER)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Plain text report
# ---------------------------------------------------------------------------

def build_txt_report(md: str) -> str:
    """
    Convert a Markdown report to plain text by stripping markdown syntax.

    Removes: bold/italic markers, headers (#), table pipes, blockquotes,
    horizontal rules, and inline code backticks.
    """
    if not md:
        return ""

    txt = md
    # Remove bold/italic
    txt = re.sub(r"\*\*(.+?)\*\*", r"\1", txt)
    txt = re.sub(r"\*(.+?)\*", r"\1", txt)
    # Remove headers
    txt = re.sub(r"^#{1,6}\s+", "", txt, flags=re.MULTILINE)
    # Remove blockquotes
    txt = re.sub(r"^>\s*", "", txt, flags=re.MULTILINE)
    # Remove table separators
    txt = re.sub(r"^\|[-| :]+\|$", "", txt, flags=re.MULTILINE)
    # Clean table pipes — convert | col | col | to: col  col
    txt = re.sub(r"\|", "  ", txt)
    # Remove horizontal rules
    txt = re.sub(r"^---+$", "", txt, flags=re.MULTILINE)
    # Remove inline code
    txt = re.sub(r"`(.+?)`", r"\1", txt)
    # Remove links [text](url) -> text
    txt = re.sub(r"\[(.+?)\]\(.+?\)", r"\1", txt)
    # Collapse multiple blank lines
    txt = re.sub(r"\n{3,}", "\n\n", txt)

    return txt.strip()
