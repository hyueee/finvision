"""FinVision UI — research (split from app.py)."""
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import json
import os
import sys
from datetime import datetime
from app.shared.outputs import save_scanner_outputs, load_latest
from app.shared.universe import get_universe, get_universe_breakdown
from app.intraday.config import MODES as INTRADAY_MODES, DEFAULT_MODE as INTRADAY_DEFAULT, MODE_DESCRIPTIONS as INTRADAY_MODE_DESC
from app.intraday.outputs import save_outputs as save_intraday_outputs, load_latest as load_intraday_latest
from app.swing.config import MODES as SWING_MODES, DEFAULT_MODE as SWING_DEFAULT, MODE_DESCRIPTIONS as SWING_MODE_DESC
from app.swing.outputs import save_outputs as save_swing_outputs, load_latest as load_swing_latest
from app.longterm.config import MODES as LONGTERM_MODES, DEFAULT_MODE as LONGTERM_DEFAULT, MODE_DESCRIPTIONS as LONGTERM_MODE_DESC
from app.options.config import MODES as OPTIONS_MODES, DEFAULT_MODE as OPTIONS_DEFAULT
from app.options.outputs import save_outputs as save_options_outputs, load_latest as load_options_latest
from app.longterm.outputs import save_outputs as save_longterm_outputs, load_latest as load_longterm_latest
from ui import charts
from ui.ai_panel import stock_ai_card


def _run_research(ticker: str, mode: str) -> dict:
    """Run full research pipeline. Returns a result dict with all generated data."""
    from app.research.data_sources import fetch_all, YFinanceSource
    from app.research.market import compute_market_metrics, compute_benchmark_context, compute_timeframe_and_patterns, trend_summary
    from app.research.fundamentals import extract_fundamentals, fundamentals_summary, balance_sheet_summary
    from app.research.events import fetch_events, event_note
    from app.research.filings import fetch_sec_filings
    from app.research.peers import get_peers, fetch_peer_data, peer_comparison
    from app.research.scoring import compute_scores
    from app.research.decision_support import data_confidence, detect_idea_conflicts, market_regime
    from app.research.analysis import (
        classify_investment_bucket, detect_caution_flags,
        generate_executive_summary, generate_price_narrative,
        generate_fundamentals_narrative, generate_balance_sheet_narrative,
        generate_valuation_narrative, generate_dividend_narrative,
        generate_risk_section, generate_opportunity_section,
        generate_swot, generate_scenarios, generate_conclusion,
    )
    from app.research.report_builder import build_markdown_report, build_txt_report
    from app.research.outputs import save_outputs

    from concurrent.futures import ThreadPoolExecutor
    from app.shared.data_sources import get_daily_history

    src = YFinanceSource.shared(ticker)
    bench = "^KLSE" if ticker.upper().endswith(".KL") else "SPY"
    # independent network calls run side by side instead of one after another
    with ThreadPoolExecutor(max_workers=6) as pool:
        f_info = pool.submit(src.get_info)
        f_hist = pool.submit(src.get_history, "1y", "1d")
        f_event = pool.submit(fetch_events, ticker)
        f_filing = pool.submit(fetch_sec_filings, ticker)
        pool.submit(get_daily_history, bench, period="3mo")
        f_info.result(); hist = f_hist.result()
        raw = fetch_all(ticker)
        event, filing = f_event.result(), f_filing.result()
        peer_tickers = get_peers(ticker, raw.get("sector", ""))
        f_peers = pool.submit(fetch_peer_data, peer_tickers)

    market_metrics = compute_market_metrics(ticker, raw, hist)
    raw.update(market_metrics)
    raw.update(compute_benchmark_context(ticker, hist))
    raw.update(compute_timeframe_and_patterns(hist))

    fundamentals = extract_fundamentals(raw)
    raw.update(fundamentals)

    raw["has_upcoming_earnings"] = event.has_upcoming_earnings
    raw["earnings_date"] = str(event.earnings_date) if event.earnings_date else None
    raw["days_to_earnings"] = event.days_to_earnings
    raw["event_tag"] = event.event_tag
    raw["event_note"] = event.event_note

    scores = compute_scores(raw, mode)
    bucket, hint, thesis, inv_note, regime = classify_investment_bucket(raw, scores)
    flags, caution_note = detect_caution_flags(raw, scores)

    raw.update({
        "investment_bucket": bucket, "strategy_hint": hint, "thesis": thesis,
        "investment_note": inv_note, "signal_regime": regime,
        "caution_flags": flags, "caution_note": caution_note,
        "total_score": scores.total_score, "signal_quality": scores.signal_quality,
    })

    peers_df = f_peers.result()
    peer_narrative = peer_comparison(ticker, raw, peers_df)

    analysis_dict = {
        "executive_summary":         generate_executive_summary(raw, scores, bucket, thesis),
        "price_narrative":           generate_price_narrative(raw),
        "fundamentals_narrative":    generate_fundamentals_narrative(raw),
        "balance_sheet_narrative":   generate_balance_sheet_narrative(raw),
        "valuation_narrative":       generate_valuation_narrative(raw),
        "dividend_narrative":        generate_dividend_narrative(raw),
        "risk_section":              generate_risk_section(raw, flags, scores),
        "opportunity_section":       generate_opportunity_section(raw, scores),
        "swot":                      generate_swot(raw, scores),
        "scenarios":                 generate_scenarios(raw, scores, bucket),
        "conclusion":                generate_conclusion(raw, scores, bucket),
        "investment_bucket": bucket, "strategy_hint": hint, "thesis": thesis,
        "investment_note": inv_note, "caution_flags": flags, "caution_note": caution_note,
        "data_confidence": data_confidence(raw),
        "conflicts": detect_idea_conflicts(raw, scores),
        "market_regime": market_regime(raw),
    }

    md_report = build_markdown_report(raw, scores, analysis_dict, peer_narrative, event, filing, mode)
    txt_report = build_txt_report(md_report)

    output_dir = save_outputs(ticker, md_report, txt_report, raw, peers_df if not peers_df.empty else None)

    return {
        "raw": raw, "scores": scores, "event": event, "filing": filing,
        "peers_df": peers_df, "peer_narrative": peer_narrative,
        "analysis": analysis_dict, "markdown": md_report, "txt": txt_report,
        "output_dir": output_dir, "hist": hist,
    }


def _research_verdict_tab(r: dict):
    """Plain-language decision summary shared by US and Bursa tickers."""
    raw = r["raw"]
    scores = r["scores"]
    analysis = r["analysis"]
    price = raw.get("current_price") or raw.get("regularMarketPrice")
    atr = raw.get("atr_14") or 0
    sma20 = raw.get("sma_20")
    sma50 = raw.get("sma_50")
    pct_vs_50 = raw.get("pct_vs_sma50")
    currency = raw.get("currency") or ("MYR" if str(raw.get("ticker", "")).endswith(".KL") else "USD")
    symbol = "RM" if currency in ("MYR", "RM") else "$"

    st.subheader("Explainable Stock Verdict")
    st.caption("A research summary for US and Bursa Malaysia tickers. It is an analytical framework, not financial advice or a guarantee of return.")
    confidence = analysis.get("data_confidence", {})
    regime = analysis.get("market_regime", {})
    tkey = raw.get("ticker", "stock")

    # ── Visual snapshot ──────────────────────────────────────────────────
    g1, g2, g3 = st.columns([1, 1, 1.4])
    with g1:
        charts.gauge(scores.total_score, "Research score", key=f"rv_gauge_{tkey}")
    with g2:
        charts.gauge(confidence.get("score"), "Data confidence", key=f"rv_conf_{tkey}", bands=(50, 75))
    with g3:
        st.metric("Current Price", f"{symbol}{price:,.2f}" if price else "N/A",
                  f"{raw.get('daily_return_pct'):+.2f}%" if raw.get("daily_return_pct") is not None else None)
        st.metric("Classification", str(raw.get("investment_bucket", "N/A")).replace("_", " ").title())
        st.metric("Upcoming Earnings", f"{raw.get('days_to_earnings')} days" if raw.get("days_to_earnings") is not None else "Not available")
    stock_ai_card(raw, scores, confidence, key=str(tkey))
    f1, f2 = st.columns([1, 1])
    with f1:
        charts.factor_radar({
            "quality": scores.quality_score, "growth": scores.growth_score,
            "valuation": scores.valuation_score, "balance_sheet": scores.balance_sheet_score,
            "profitability": scores.profitability_score, "event": scores.event_score,
        }, key=f"rv_radar_{tkey}", title="Score breakdown (0-100)")
    with f2:
        charts.range_bar(raw.get("fifty_two_week_low"), raw.get("fifty_two_week_high"), price, key=f"rv_range_{tkey}")
        charts.timeframe_bars(raw.get("timeframes", []), key=f"rv_tf_{tkey}")
    c1, c2 = st.columns(2)
    c1.info(f"**Data confidence: {confidence.get('label', 'Unknown')} ({confidence.get('score', 0)}/100).** This rates input completeness, not investment quality.")
    c2.info(f"**Current regime: {regime.get('label', 'Mixed')}.** {regime.get('guidance', '')}")
    if confidence.get("missing"):
        st.caption("Missing or incomplete inputs: " + ", ".join(confidence["missing"]) + ".")

    st.markdown("### What FinVision sees")
    st.markdown(f"**Thesis:** {analysis.get('thesis', 'Not enough data to form a thesis.')}")
    st.markdown(f"**Suggested approach:** {analysis.get('strategy_hint', 'Continue monitoring.')}")
    relative = raw.get("relative_return_20d")
    benchmark_return = raw.get("benchmark_return_20d")
    if relative is not None and benchmark_return is not None:
        relative_label = "outperformed" if relative >= 0 else "underperformed"
        st.info(f"**Relative strength:** the stock has {relative_label} {raw.get('benchmark_name', 'its benchmark')} by **{abs(relative):.1f}%** over 20 trading days (benchmark return: {benchmark_return:+.1f}%).")
    quarterly_changes = raw.get("quarterly_changes", [])
    if quarterly_changes:
        st.markdown("### Fundamental change monitor")
        st.caption("Latest reported quarter versus the preceding reported quarter. Availability differs by ticker and data source.")
        st.dataframe(pd.DataFrame(quarterly_changes), use_container_width=True, hide_index=True)

    st.markdown("### Multi-timeframe trend check")
    timeframe_rows = raw.get("timeframes", [])
    if timeframe_rows:
        with st.expander("Timeframe table", expanded=False):
            st.dataframe(pd.DataFrame(timeframe_rows), use_container_width=True, hide_index=True)
        reads = [row.get("Read") for row in timeframe_rows]
        if all(read == "Above trend" for read in reads):
            st.success("**Plain English:** short-, medium-, and longer-term price direction are aligned upward. This is supportive, but a strong trend can still be expensive if price is extended.")
        elif all(read == "Below trend" for read in reads):
            st.warning("**Plain English:** price is below its typical level across the available timeframes. This does not mean it must keep falling, but it means the trend has not yet confirmed a recovery.")
        else:
            st.info("**Plain English:** the timeframes disagree. For beginners, this usually means waiting for clearer evidence is safer than trying to predict the next move.")

    patterns = raw.get("patterns", [])
    if patterns:
        st.markdown("### Technical pattern evidence")
        for pattern in patterns:
            st.info(f"**{pattern.get('pattern', 'Pattern').replace('_', ' ').title()}:** {pattern.get('description', 'Pattern detected.')} A pattern is a research clue—not a guaranteed breakout or reversal.")

    if price and atr:
        support_candidates = [value for value in [sma20, sma50, price - atr] if value and value > 0]
        support = min(support_candidates) if support_candidates else price - atr
        resistance_candidates = [value for value in [price + atr * 2, raw.get("fifty_two_week_high")] if value and value > price]
        resistance = min(resistance_candidates) if resistance_candidates else price + atr * 2
        extended = pct_vs_50 is not None and pct_vs_50 > 10
        lower = support if extended else max(0.01, price - atr * .5)
        upper = price if extended else min(resistance, price + atr * .25)
        st.markdown("### Price context")
        charts.price_levels_chart(
            r.get("hist"), key=f"rv_levels_{tkey}", zone=(lower, upper),
            levels={"support": (support, charts.GREEN), "resistance": (resistance, charts.RED)},
        )
        p1, p2, p3 = st.columns(3)
        p1.metric("Research entry zone", f"{symbol}{lower:.2f}–{symbol}{upper:.2f}")
        p2.metric("Technical support", f"{symbol}{support:.2f}")
        p3.metric("First resistance / review level", f"{symbol}{resistance:.2f}")
        if extended:
            st.warning("Price is materially above its 50-day average. The research zone favours waiting for a pullback rather than chasing strength.")
        else:
            st.info("The entry zone is a technical reference based on current price, moving averages, and ATR—not a guaranteed fair value.")
    else:
        st.info("Price levels need more history or volatility data. Review the Price & Trend tab after refreshing the report.")

    st.markdown("### Interactive scenario check")
    if price:
        move = st.slider("Assume the stock moves by", min_value=-30, max_value=30, value=0, step=1, format="%d%%", key=f"verdict_move_{raw.get('ticker', 'stock')}")
        scenario_price = price * (1 + move / 100)
        s1, s2, s3 = st.columns(3)
        s1.metric("Scenario price", f"{symbol}{scenario_price:.2f}")
        s2.metric("Move from today", f"{move:+d}%")
        analyst_target = raw.get("analyst_target_mean") or raw.get("target_mean_price")
        if analyst_target:
            target_gap = (analyst_target / scenario_price - 1) * 100
            s3.metric("Gap to analyst target", f"{target_gap:+.1f}%")
        else:
            s3.metric("Scenario type", "Bull" if move > 0 else "Bear" if move < 0 else "Base")
        st.caption("This is a simple price-move scenario, not a forecast. It does not model changes in earnings, valuation multiples, or market conditions.")

    eps = raw.get("trailing_eps") or raw.get("eps_trailing")
    current_pe = raw.get("trailing_pe")
    if price and eps and eps > 0:
        st.markdown("### Valuation sensitivity")
        default_pe = int(round(current_pe)) if current_pe and current_pe > 0 else 15
        target_pe = st.slider("Assumed P/E multiple", min_value=1, max_value=max(60, default_pe * 2), value=min(max(default_pe, 1), max(60, default_pe * 2)), key=f"verdict_pe_{raw.get('ticker', 'stock')}")
        implied_value = eps * target_pe
        upside = (implied_value / price - 1) * 100
        st.info(f"At **{target_pe}×** trailing EPS of **{symbol}{eps:.2f}**, the implied value is **{symbol}{implied_value:.2f}** ({upside:+.1f}% versus current price). This is a sensitivity check, not a target price.")

    st.markdown("### Earnings decision lab")
    days_to_earnings = raw.get("days_to_earnings")
    if days_to_earnings is None:
        st.info("No confirmed near-term earnings date is available from the data source. Verify the company’s investor-relations calendar before using event-based reasoning.")
    elif 0 <= days_to_earnings <= 7:
        st.warning(f"Earnings are within **{days_to_earnings} days**. Price gaps can ignore support/resistance, and option IV can change sharply after results. Treat standard entry zones as lower-confidence until the event passes.")
    elif 0 <= days_to_earnings <= 30:
        st.info(f"Earnings are in **{days_to_earnings} days**. Review consensus expectations, guidance, and valuation sensitivity before assuming the current thesis will hold through the report.")
    else:
        st.success("No near-term earnings event is detected. Standard technical and valuation analysis has less immediate event risk, though dates should still be verified.")

    st.markdown("### Why it may work / what could break it")
    left, right = st.columns(2)
    with left:
        st.markdown("**Bull case**")
        st.markdown(analysis.get("scenarios", {}).get("bull", "Not available."))
        st.markdown("**Base case**")
        st.markdown(analysis.get("scenarios", {}).get("base", "Not available."))
    with right:
        st.markdown("**Bear case / invalidation**")
        st.markdown(analysis.get("scenarios", {}).get("bear", "Not available."))
        flags = analysis.get("caution_flags", [])
        if flags:
            st.warning("Key risks to verify: " + ", ".join(flag.replace("_", " ").title() for flag in flags))
        else:
            st.success("No major model caution flags were detected; normal market and company risk still apply.")

    conflicts = analysis.get("conflicts", [])
    st.markdown("### Idea conflict detector")
    if not conflicts:
        st.success("No major conflicts were detected between the available fundamental, trend, event, and benchmark inputs.")
    else:
        for conflict in conflicts:
            st.warning(f"**{conflict['title']}:** {conflict['detail']}")

    st.markdown("### Data and market context")
    market_label = "Bursa Malaysia" if str(raw.get("ticker", "")).endswith(".KL") else "US / international listing"
    st.caption(f"Market: {market_label} · Currency: {currency} · Source: Yahoo Finance (may be delayed). SEC filing links are shown only when available for US-listed companies.")
    st.markdown("### Catalyst timeline")
    timeline = []
    if raw.get("earnings_date"):
        timeline.append({"Event": "Earnings", "When": str(raw.get("earnings_date")), "Why it matters": raw.get("event_note") or "Results can change the thesis, price trend, and implied volatility."})
    if price and atr:
        timeline.append({"Event": "Technical review", "When": "When price reaches support or resistance", "Why it matters": "Re-check the thesis if price breaks support; reassess risk/reward near resistance."})
    timeline.append({"Event": "Research refresh", "When": "Before any decision", "Why it matters": "Refresh delayed prices, fundamentals, and corporate-event dates."})
    st.dataframe(pd.DataFrame(timeline), use_container_width=True, hide_index=True)
    with st.expander("Plain-English glossary", expanded=False):
        st.markdown("- **RSI:** a momentum gauge; very high or low readings can signal an extended move, not a guaranteed reversal.\n- **ATR:** the stock's typical daily price range; it helps put support, stops, and entry zones into context.\n- **Relative strength:** how the stock performed versus SPY or the FBM KLCI, not whether it rose or fell in isolation.\n- **Free cash flow:** cash left after operating and investment spending; it supports debt repayment, dividends, and reinvestment.\n- **P/E:** price divided by earnings per share; it is useful only alongside growth, margins, debt, and the company's industry.\n- **IV / IV crush:** option-implied volatility and its frequent drop after an anticipated event such as earnings.")


def _research_overview_tab(r: dict):
    raw = r["raw"]; scores = r["scores"]
    a = r["analysis"]

    sig = raw.get("signal_quality", "—")
    sig_colors = {"A": "#00e676", "B": "#40c4ff", "C": "#ffab40", "D": "#ff5252"}
    sig_color = sig_colors.get(sig, "#aaaaaa")

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total Score", f"{scores.total_score:.0f} / 100")
    c2.markdown(f"**Signal Quality**<br><span style='font-size:2em;color:{sig_color};font-weight:bold'>{sig}</span>", unsafe_allow_html=True)
    price = raw.get("current_price") or raw.get("regularMarketPrice")
    c3.metric("Current Price", f"${price:.2f}" if price else "—")
    mcap = raw.get("market_cap")
    from app.research.utils import fmt_money, fmt_pct
    c4.metric("Market Cap", fmt_money(mcap) if mcap else "—")
    c5.metric("Investment Bucket", raw.get("investment_bucket", "—"))

    col1, col2 = st.columns(2)
    with col1:
        st.markdown(f"**Thesis:** {a.get('thesis', '—')}")
        st.markdown(f"**Strategy:** {a.get('strategy_hint', '—')}")
        caution = a.get("caution_note", "")
        if caution:
            st.warning(f"⚠️ {caution}")
        note = a.get("investment_note", "")
        if note:
            st.info(f"💡 {note}")

    with col2:
        score_fields = ["quality_score", "growth_score", "valuation_score",
                        "balance_sheet_score", "profitability_score", "event_score"]
        score_vals = [getattr(scores, f, 0) for f in score_fields]
        labels = ["Quality", "Growth", "Valuation", "Balance Sheet", "Profitability", "Event"]
        fig = px.bar(x=score_vals, y=labels, orientation="h",
                     title="Score Breakdown", color=score_vals,
                     color_continuous_scale="Teal",
                     range_x=[0, 100])
        fig.update_layout(showlegend=False, coloraxis_showscale=False, height=280)
        st.plotly_chart(fig, use_container_width=True, key="rr_overview_scores")

    st.subheader("Key Metrics Snapshot")
    snap_rows = []
    field_labels = [
        ("current_price", "Price"), ("market_cap", "Market Cap"), ("beta", "Beta"),
        ("trailing_pe", "Trailing P/E"), ("forward_pe", "Forward P/E"),
        ("price_to_book", "P/B"), ("dividend_yield", "Div Yield %"),
        ("roe", "ROE %"), ("profit_margin", "Profit Margin %"),
        ("revenue_growth", "Revenue Growth %"), ("total_score", "Total Score"),
        ("signal_quality", "Signal Quality"), ("investment_bucket", "Bucket"),
    ]
    for key, label in field_labels:
        val = raw.get(key)
        if val is not None:
            snap_rows.append({"Metric": label, "Value": str(val)})
    if snap_rows:
        st.dataframe(pd.DataFrame(snap_rows), use_container_width=True, hide_index=True)


def _research_price_tab(r: dict):
    raw = r["raw"]; hist = r.get("hist", pd.DataFrame())
    a = r["analysis"]

    if not hist.empty and "Close" in hist.columns:
        fig = px.line(hist.reset_index(), x="Date", y="Close",
                      title=f"{raw.get('ticker', '')} — 1Y Price + Moving Averages")
        closes = hist["Close"]
        dates = hist.index
        if len(closes) >= 20:
            fig.add_scatter(x=dates, y=closes.rolling(20).mean(), name="SMA20",
                            line=dict(color="#ffab40", width=1))
        if len(closes) >= 50:
            fig.add_scatter(x=dates, y=closes.rolling(50).mean(), name="SMA50",
                            line=dict(color="#40c4ff", width=1.5))
        if len(closes) >= 200:
            fig.add_scatter(x=dates, y=closes.rolling(200).mean(), name="SMA200",
                            line=dict(color="#ff5252", width=1.5))
        st.plotly_chart(fig, use_container_width=True, key="rr_price_chart")

        if len(closes) >= 14:
            delta = closes.diff()
            gain = delta.clip(lower=0).ewm(span=14, adjust=False).mean()
            loss = (-delta.clip(upper=0)).ewm(span=14, adjust=False).mean()
            rs = gain / loss.replace(0, 1e-9)
            rsi = 100 - 100 / (1 + rs)
            fig_rsi = px.line(x=dates, y=rsi, title="RSI (14)",
                              color_discrete_sequence=["#b388ff"])
            fig_rsi.add_hline(y=70, line_dash="dash", line_color="red", opacity=0.5)
            fig_rsi.add_hline(y=30, line_dash="dash", line_color="green", opacity=0.5)
            fig_rsi.update_layout(height=200)
            st.plotly_chart(fig_rsi, use_container_width=True, key="rr_rsi_chart")

    st.subheader("Trend Metrics")
    trend_fields = [
        ("sma_20", "SMA 20"), ("sma_50", "SMA 50"), ("sma_200", "SMA 200"),
        ("ema_21", "EMA 21"), ("rsi_14", "RSI 14"), ("atr_14", "ATR 14"),
        ("pct_vs_sma50", "% vs SMA50"), ("pct_vs_sma200", "% vs SMA200"),
        ("pct_from_52w_high", "% from 52W High"), ("pct_from_52w_low", "% from 52W Low"),
        ("daily_return_pct", "Daily Return %"), ("return_20d_pct", "20D Return %"),
        ("return_60d_pct", "60D Return %"), ("return_1y_pct", "1Y Return %"),
    ]
    rows = [{"Metric": label, "Value": str(round(raw[k], 3)) if raw.get(k) is not None else "N/A"}
            for k, label in trend_fields]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.subheader("Trend Commentary")
    st.markdown(a.get("price_narrative", "—"))


def _research_fundamentals_tab(r: dict):
    raw = r["raw"]; a = r["analysis"]
    from app.research.utils import fmt_pct, fmt_money

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Income & Growth")
        ig_fields = [
            ("revenue", "Revenue"), ("revenue_growth", "Revenue Growth %"),
            ("earnings_growth", "Earnings Growth %"), ("gross_margin", "Gross Margin %"),
            ("operating_margin", "Operating Margin %"), ("profit_margin", "Profit Margin %"),
            ("eps_trailing", "EPS Trailing"), ("eps_forward", "EPS Forward"),
        ]
        rows = [{"Metric": label, "Value": fmt_money(raw[k]) if k == "revenue" else
                 (f"{raw[k]:.2f}%" if raw.get(k) is not None else "N/A")}
                for k, label in ig_fields]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    with col2:
        st.subheader("Cash Flow & Returns")
        cf_fields = [
            ("free_cash_flow", "Free Cash Flow"), ("operating_cash_flow", "Operating Cash Flow"),
            ("roe", "ROE %"), ("roa", "ROA %"),
        ]
        rows2 = [{"Metric": label, "Value": fmt_money(raw[k]) if k in ("free_cash_flow", "operating_cash_flow")
                  else (f"{raw[k]:.2f}%" if raw.get(k) is not None else "N/A")}
                 for k, label in cf_fields]
        st.dataframe(pd.DataFrame(rows2), use_container_width=True, hide_index=True)

    st.subheader("Balance Sheet")
    bs_fields = [
        ("total_cash", "Total Cash"), ("total_debt", "Total Debt"),
        ("debt_to_equity", "Debt / Equity"), ("current_ratio", "Current Ratio"),
        ("quick_ratio", "Quick Ratio"),
    ]
    bs_rows = [{"Metric": label, "Value": fmt_money(raw[k]) if k in ("total_cash", "total_debt")
                else (f"{raw[k]:.2f}" if raw.get(k) is not None else "N/A")}
               for k, label in bs_fields]
    st.dataframe(pd.DataFrame(bs_rows), use_container_width=True, hide_index=True)

    if raw.get("gross_margin") or raw.get("operating_margin") or raw.get("profit_margin"):
        margins = {k: raw.get(k) for k in ["gross_margin", "operating_margin", "profit_margin"] if raw.get(k)}
        if margins:
            fig = px.bar(x=list(margins.keys()), y=list(margins.values()),
                         title="Margin Profile (%)", color_discrete_sequence=["#00e676"])
            fig.update_layout(height=250)
            st.plotly_chart(fig, use_container_width=True, key="rr_margins_bar")

    st.subheader("Analysis")
    st.markdown(a.get("fundamentals_narrative", "—"))
    st.markdown(a.get("balance_sheet_narrative", "—"))


def _research_valuation_tab(r: dict):
    raw = r["raw"]; a = r["analysis"]

    st.subheader("Valuation Multiples")
    val_fields = [
        ("trailing_pe", "Trailing P/E"), ("forward_pe", "Forward P/E"),
        ("peg_ratio", "PEG Ratio"), ("price_to_book", "Price / Book"),
        ("price_to_sales", "Price / Sales"), ("ev_to_ebitda", "EV / EBITDA"),
        ("analyst_target_mean", "Analyst Target (Mean)"),
        ("analyst_opinion_count", "Analyst Opinions"),
    ]
    rows = [{"Metric": label, "Value": f"{raw[k]:.2f}" if raw.get(k) is not None else "N/A"}
            for k, label in val_fields]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    price = raw.get("current_price") or raw.get("regularMarketPrice")
    target = raw.get("analyst_target_mean")
    if price and target:
        upside = (target / price - 1) * 100
        col1, col2, col3 = st.columns(3)
        col1.metric("Current Price", f"${price:.2f}")
        col2.metric("Analyst Target", f"${target:.2f}")
        col3.metric("Implied Upside", f"{upside:+.1f}%",
                    delta=f"{upside:+.1f}%", delta_color="normal")

    multiples = {k: raw.get(k) for k in ["trailing_pe", "forward_pe", "price_to_book", "peg_ratio"] if raw.get(k)}
    if multiples:
        fig = px.bar(x=list(multiples.keys()), y=list(multiples.values()),
                     title="Key Valuation Multiples", color_discrete_sequence=["#40c4ff"])
        fig.update_layout(height=250)
        st.plotly_chart(fig, use_container_width=True, key="rr_val_bar")

    st.subheader("Valuation Commentary")
    st.markdown(a.get("valuation_narrative", "—"))
    st.markdown(a.get("dividend_narrative", "—"))


def _research_peers_tab(r: dict):
    raw = r["raw"]; peers_df = r.get("peers_df", pd.DataFrame())

    st.subheader("Peer Comparison")
    if peers_df is not None and not peers_df.empty:
        display_cols = [c for c in ["ticker", "marketCap", "trailingPE", "revenueGrowth",
                                     "profitMargins", "returnOnEquity", "dividendYield"]
                        if c in peers_df.columns]
        st.dataframe(peers_df[display_cols].reset_index(drop=True), use_container_width=True)

        num_cols = [c for c in ["trailingPE", "revenueGrowth", "profitMargins", "returnOnEquity"]
                    if c in peers_df.columns and peers_df[c].notna().any()]
        if num_cols:
            col_pick = st.selectbox("Compare metric", num_cols, key="rr_peer_metric")
            fig = px.bar(peers_df.dropna(subset=[col_pick]),
                         x="ticker" if "ticker" in peers_df.columns else peers_df.index,
                         y=col_pick, title=f"Peer Comparison — {col_pick}",
                         color=col_pick, color_continuous_scale="Teal")
            st.plotly_chart(fig, use_container_width=True, key="rr_peer_bar")
    else:
        st.info("No peer data available for this ticker.")

    st.subheader("Peer Analysis")
    st.markdown(r.get("peer_narrative", "—"))


def _research_filings_tab(r: dict):
    raw = r["raw"]; event = r["event"]; filing = r["filing"]

    st.subheader("Earnings & Events")
    c1, c2, c3 = st.columns(3)
    c1.metric("Upcoming Earnings", "Yes" if event.has_upcoming_earnings else "No")
    c2.metric("Earnings Date", str(event.earnings_date) if event.earnings_date else "N/A")
    c3.metric("Days to Earnings", str(event.days_to_earnings) if event.days_to_earnings is not None else "N/A")

    if event.event_note:
        if event.has_upcoming_earnings and event.days_to_earnings and event.days_to_earnings <= 7:
            st.warning(f"⚡ {event.event_note}")
        else:
            st.info(event.event_note)

    st.divider()
    st.subheader("SEC / EDGAR Filing Overview")
    country = raw.get("country", "")
    if country and country.lower() not in ("united states", "us", "usa", ""):
        st.info(f"SEC filings apply to US-listed companies. This company is listed in: **{country}**.")

    if filing and filing.cik:
        st.success(f"CIK found: **{filing.cik}**")
        link_cols = st.columns(3)
        if filing.latest_10k_url:
            link_cols[0].markdown(f"[📋 Latest 10-K]({filing.latest_10k_url})")
        else:
            link_cols[0].markdown("10-K: Not found")
        if filing.latest_10q_url:
            link_cols[1].markdown(f"[📊 Latest 10-Q]({filing.latest_10q_url})")
        else:
            link_cols[1].markdown("10-Q: Not found")
        if filing.latest_8k_url:
            link_cols[2].markdown(f"[⚡ Latest 8-K]({filing.latest_8k_url})")
        else:
            link_cols[2].markdown("8-K: Not found")

        if filing.recent_filings_summary:
            st.subheader("Recent Filing Activity")
            st.text(filing.recent_filings_summary)
        st.caption(f"Total recent filings indexed: {filing.filing_count}")
    else:
        st.info("SEC filing data not available for this ticker. This may be a non-US listing or the EDGAR lookup could not resolve the CIK.")


def _research_swot_tab(r: dict):
    a = r["analysis"]; scores = r["scores"]

    swot = a.get("swot", {})
    scenarios = a.get("scenarios", {})

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("### ✅ Strengths")
        st.markdown(swot.get("strengths", "—"))
        st.markdown("### 🔼 Opportunities")
        st.markdown(swot.get("opportunities", "—"))
    with col2:
        st.markdown("### ⚠️ Weaknesses")
        st.markdown(swot.get("weaknesses", "—"))
        st.markdown("### 🔽 Threats")
        st.markdown(swot.get("threats", "—"))

    st.divider()
    st.subheader("Scenario Analysis")
    st.caption("Note: Scenarios are analytical frameworks, not price predictions. Future outcomes are uncertain.")

    sc1, sc2, sc3 = st.columns(3)
    with sc1:
        st.markdown("### 🟢 Bull Case")
        st.markdown(scenarios.get("bull", "—"))
    with sc2:
        st.markdown("### 🟡 Base Case")
        st.markdown(scenarios.get("base", "—"))
    with sc3:
        st.markdown("### 🔴 Bear Case")
        st.markdown(scenarios.get("bear", "—"))


def _research_export_tab(r: dict):
    raw = r["raw"]; a = r["analysis"]; scores = r["scores"]
    output_dir = r.get("output_dir", "")

    ticker = raw.get("ticker", "TICKER")

    st.subheader("Research Conclusion")
    st.markdown(a.get("conclusion", "—"))

    if a.get("investment_note"):
        st.info(f"💼 {a['investment_note']}")
    if a.get("caution_note"):
        st.warning(f"⚠️ {a['caution_note']}")

    st.divider()
    st.subheader("Export Files")
    if output_dir:
        st.success(f"Reports saved to: `{output_dir}`")

    col1, col2, col3 = st.columns(3)
    md_text = r.get("markdown", "")
    txt_text = r.get("txt", "")
    snap_df = pd.DataFrame([{k: v for k, v in raw.items() if not isinstance(v, (list, dict))}])

    with col1:
        if md_text:
            st.download_button("⬇️ Download Markdown Report", md_text,
                               f"{ticker}_report.md", "text/markdown", key="rr_dl_md")
    with col2:
        if txt_text:
            st.download_button("⬇️ Download TXT Report", txt_text,
                               f"{ticker}_report.txt", "text/plain", key="rr_dl_txt")
    with col3:
        csv_bytes = snap_df.to_csv(index=False).encode("utf-8")
        st.download_button("⬇️ Download CSV Snapshot", csv_bytes,
                           f"{ticker}_snapshot.csv", "text/csv", key="rr_dl_csv")

    st.divider()
    st.subheader("Markdown Report Preview")
    if md_text:
        with st.expander("View full report", expanded=False):
            st.markdown(md_text)
    else:
        st.info("No report generated yet.")


def _coach_run(ticker: str) -> dict:
    from app.coach.analysis import run_analysis
    from app.coach.report_builder import build_markdown_report, build_txt_report
    from app.coach.outputs import save_outputs
    result = run_analysis(ticker)
    raw  = result["raw"]
    scores = result["scores"]
    md = build_markdown_report(
        ticker, raw, scores,
        result["sections"], result["category"],
        result["self_questions"], result["peer_summary"],
    )
    txt = build_txt_report(md)
    output_dir = save_outputs(ticker, md, txt, raw,
                              result["peers_df"] if not result["peers_df"].empty else None)
    result["markdown"] = md
    result["txt"] = txt
    result["output_dir"] = output_dir
    return result


def _render_coaching_section(sec, key_prefix: str):
    if sec.analogy:
        st.info(f"💡 {sec.analogy}")

    if sec.raw_data:
        rows = [{"Metric": k, "Value": str(v)} for k, v in sec.raw_data.items() if v not in (None, "")]
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.markdown(sec.simple_explanation)

    if sec.why_it_matters:
        with st.expander("📌 Why does this matter?", expanded=False):
            st.markdown(sec.why_it_matters)

    if sec.beginner_reflection:
        st.markdown(f"**Reflect on this:** *{sec.beginner_reflection}*")

    if sec.coaching_questions:
        st.markdown("**Coaching questions to think about:**")
        for q in sec.coaching_questions:
            st.markdown(f"- {q}")


def _stock_analysis_tab():
    """Combined Stock Analysis tab — toggle between Learning Coach and Professional Research."""
    col_mode, _ = st.columns([2, 3])
    with col_mode:
        mode = st.radio(
            "Analysis mode",
            ["🎓 Learning Coach", "📑 Professional Research"],
            horizontal=True,
            key="sa_mode",
            help=(
                "**Learning Coach** — explains every metric in plain English, step by step, with coaching questions. "
                "Great for beginners and for building intuition.\n\n"
                "**Professional Research** — structured sell-side style note with SWOT, scenarios, peer comp, and SEC filings. "
                "Better for experienced investors who want a full write-up."
            ),
        )
    st.divider()
    if mode == "🎓 Learning Coach":
        _coach_tab()
    else:
        _research_report_tab()


def _coach_tab():
    st.subheader("🎓 AI Stock Learning Coach")
    st.caption("Enter any ticker. The coach will explain it step by step — like a patient teacher, not a financial terminal.")

    col1, col2 = st.columns([3, 1])
    with col1:
        ticker_input = st.text_input(
            "Stock Ticker", placeholder="e.g. AAPL, NVDA, 1155.KL",
            key="coach_ticker",
        ).strip().upper()
    with col2:
        st.write("")
        st.write("")
        go = st.button("▶ Analyse & Teach", type="primary", key="coach_go")

    if go and ticker_input:
        st.session_state["_coach_trigger"] = True
        st.session_state["_coach_ticker"] = ticker_input

    if st.session_state.get("_coach_trigger", False):
        st.session_state["_coach_trigger"] = False
        t = st.session_state.get("_coach_ticker", "")
        if t:
            with st.spinner(f"Fetching data and preparing your lesson for **{t}**..."):
                try:
                    res = _coach_run(t)
                    st.session_state["_coach_result"] = res
                    from ui.game_ui import track
                    track("research")
                    s = res["scores"]
                    st.success(
                        f"Ready! **{res['raw'].get('company_name', t)}** — "
                        f"Score: {s.total_score:.0f}/100 | Grade: **{s.signal_quality}** | "
                        f"Category: {res['category']}"
                    )
                except Exception as e:
                    st.error(f"Could not complete analysis: {e}")
                    st.session_state["_coach_result"] = None

    result = st.session_state.get("_coach_result")

    if result is None:
        st.info("Enter a ticker above and click **Analyse & Teach** to begin your lesson.")
        st.markdown("""
**This tool teaches you how to think about a stock — step by step.**

Each section gives you:
- 📊 The raw data
- 💬 A plain-English explanation
- 📌 Why it matters
- ❓ Questions to reflect on

**No jargon without explanation. No predictions. No buy/sell calls.**
        """)
        return

    raw     = result["raw"]
    scores  = result["scores"]
    sections = result["sections"]
    sig_colors = {"A": "#00e676", "B": "#40c4ff", "C": "#ffab40", "D": "#ff5252"}
    sig = scores.signal_quality
    sig_color = sig_colors.get(sig, "#aaaaaa")
    name = raw.get("company_name") or ticker_input

    # Quick header strip
    price = raw.get("current_price")
    from app.coach.utils import fmt_money
    st.markdown(
        f"**{name}** · {raw.get('sector','')} · {raw.get('exchange','')} · "
        f"Price: **{'${:.2f}'.format(price) if price else 'N/A'}** · "
        f"Score: **{scores.total_score:.0f}/100** · "
        f"Grade: <span style='color:{sig_color};font-weight:bold'>{sig}</span>",
        unsafe_allow_html=True,
    )

    ctabs = st.tabs([
        "📋 Overview", "📈 Price Trend", "💼 Business Health",
        "⚖️ Valuation", "🔀 Competitors", "⚠️ Risks",
        "🔮 Future Thinking", "📥 Report",
    ])

    # ── Tab 0: Overview ─────────────────────────────────────────────────────
    with ctabs[0]:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Total Score", f"{scores.total_score:.0f} / 100")
        c2.markdown(f"**Grade**<br><span style='font-size:2em;color:{sig_color};font-weight:bold'>{sig}</span>", unsafe_allow_html=True)
        c3.metric("Category", result["category"])
        c4.metric("Market Cap", fmt_money(raw.get("market_cap")))

        st.markdown(f"**{scores.rating_label}**")
        st.divider()

        score_labels = ["Business Quality", "Growth", "Valuation", "Financial Strength", "Profitability", "Event Risk"]
        score_vals = [
            scores.business_quality_score, scores.growth_score, scores.valuation_score,
            scores.financial_strength_score, scores.profitability_score, scores.event_risk_score,
        ]
        fig = px.bar(x=score_vals, y=score_labels, orientation="h",
                     title="Score Breakdown (0–100 per dimension)",
                     color=score_vals, color_continuous_scale="Teal", range_x=[0, 100])
        fig.update_layout(showlegend=False, coloraxis_showscale=False, height=300)
        st.plotly_chart(fig, use_container_width=True, key="coach_overview_bar")

        st.divider()
        sec = sections.get("business")
        if sec:
            st.markdown(f"### {sec.title}")
            _render_coaching_section(sec, "overview_bus")

    # ── Tab 1: Price Trend ───────────────────────────────────────────────────
    with ctabs[1]:
        hist = result.get("hist", pd.DataFrame())
        if not hist.empty and "Close" in hist.columns:
            closes = hist["Close"]
            dates  = hist.index
            fig = px.line(hist.reset_index(), x="Date", y="Close",
                          title=f"{name} — 1Y Price Chart")
            if len(closes) >= 20:
                fig.add_scatter(x=dates, y=closes.rolling(20).mean(),  name="SMA20",  line=dict(color="#ffab40", width=1))
            if len(closes) >= 50:
                fig.add_scatter(x=dates, y=closes.rolling(50).mean(),  name="SMA50",  line=dict(color="#40c4ff", width=1.5))
            if len(closes) >= 200:
                fig.add_scatter(x=dates, y=closes.rolling(200).mean(), name="SMA200", line=dict(color="#ff5252", width=1.5))
            st.plotly_chart(fig, use_container_width=True, key="coach_price_chart")

            if len(closes) >= 14:
                delta = closes.diff()
                gain  = delta.clip(lower=0).ewm(span=14, adjust=False).mean()
                loss  = (-delta.clip(upper=0)).ewm(span=14, adjust=False).mean()
                rsi   = 100 - 100 / (1 + gain / loss.replace(0, 1e-9))
                fig_r = px.line(x=dates, y=rsi, title="RSI (14) — momentum gauge",
                                color_discrete_sequence=["#b388ff"])
                fig_r.add_hline(y=70, line_dash="dash", line_color="red",   opacity=0.5, annotation_text="Overbought (70)")
                fig_r.add_hline(y=30, line_dash="dash", line_color="green", opacity=0.5, annotation_text="Oversold (30)")
                fig_r.update_layout(height=200)
                st.plotly_chart(fig_r, use_container_width=True, key="coach_rsi_chart")

        sec = sections.get("price_trend")
        if sec:
            st.markdown(f"### {sec.title}")
            _render_coaching_section(sec, "price")

    # ── Tab 2: Business Health ───────────────────────────────────────────────
    with ctabs[2]:
        sec = sections.get("business_health")
        if sec:
            st.markdown(f"### {sec.title}")
            _render_coaching_section(sec, "biz")

        margins = {k: raw.get(k) for k in ["gross_margin", "operating_margin", "profit_margin"] if raw.get(k)}
        if margins:
            fig = px.bar(x=list(margins.keys()), y=list(margins.values()),
                         title="Margin Profile (%)", color_discrete_sequence=["#00e676"])
            fig.update_layout(height=250)
            st.plotly_chart(fig, use_container_width=True, key="coach_margins")

    # ── Tab 3: Valuation ─────────────────────────────────────────────────────
    with ctabs[3]:
        sec = sections.get("valuation")
        if sec:
            st.markdown(f"### {sec.title}")
            _render_coaching_section(sec, "val")

        multiples = {k: raw.get(k) for k in ["trailing_pe","forward_pe","price_to_book","peg_ratio"] if raw.get(k)}
        if multiples:
            fig = px.bar(x=list(multiples.keys()), y=list(multiples.values()),
                         title="Valuation Multiples", color_discrete_sequence=["#40c4ff"])
            fig.update_layout(height=250)
            st.plotly_chart(fig, use_container_width=True, key="coach_val_bar")

    # ── Tab 4: Competitors ───────────────────────────────────────────────────
    with ctabs[4]:
        st.subheader("How Does It Compare to Similar Companies?")
        peers_df = result.get("peers_df", pd.DataFrame())
        if peers_df is not None and not peers_df.empty:
            display_cols = [c for c in ["ticker","marketCap","trailingPE","revenueGrowth","profitMargins","returnOnEquity","dividendYield"] if c in peers_df.columns]
            st.dataframe(peers_df[display_cols].reset_index(drop=True), use_container_width=True)
            num_cols = [c for c in ["trailingPE","revenueGrowth","profitMargins"] if c in peers_df.columns and peers_df[c].notna().any()]
            if num_cols:
                col_pick = st.selectbox("Chart metric", num_cols, key="coach_peer_metric")
                fig = px.bar(peers_df.dropna(subset=[col_pick]),
                             x="ticker" if "ticker" in peers_df.columns else peers_df.index,
                             y=col_pick, title=f"Peer Comparison — {col_pick}",
                             color=col_pick, color_continuous_scale="Teal")
                st.plotly_chart(fig, use_container_width=True, key="coach_peer_bar")
        else:
            st.info("No peer data available for this ticker.")

        st.markdown("**What the comparison shows:**")
        st.markdown(result.get("peer_summary", "—"))
        st.caption("Peer data from Yahoo Finance — may be partial.")

    # ── Tab 5: Risks ─────────────────────────────────────────────────────────
    with ctabs[5]:
        sec = sections.get("risks")
        if sec:
            st.markdown(f"### {sec.title}")
            st.warning("Risk awareness is one of the most important investing skills. Read every point below carefully.")
            _render_coaching_section(sec, "risk")

        sec2 = sections.get("strengths_weaknesses")
        if sec2:
            st.divider()
            st.markdown(f"### {sec2.title}")
            _render_coaching_section(sec2, "sw")

    # ── Tab 6: Future Thinking ───────────────────────────────────────────────
    with ctabs[6]:
        sec = sections.get("scenarios")
        if sec:
            st.markdown(f"### {sec.title}")
            st.caption("⚠️ These are analytical scenarios, not predictions. The future is genuinely uncertain.")
            _render_coaching_section(sec, "scen")

        st.divider()
        sec2 = sections.get("what_to_watch")
        if sec2:
            st.markdown(f"### {sec2.title}")
            _render_coaching_section(sec2, "watch")

        event = result.get("event", {})
        if event.get("has_upcoming_earnings"):
            st.warning(f"⚡ Earnings event: {event.get('event_note','')}")
        elif event.get("event_note"):
            st.info(f"📅 {event.get('event_note','')}")

    # ── Tab 7: Report ────────────────────────────────────────────────────────
    with ctabs[7]:
        sec = sections.get("final_verdict")
        if sec:
            st.markdown(f"### {sec.title}")
            _render_coaching_section(sec, "verdict")

        st.divider()
        st.subheader("Questions to Ask Yourself")
        for q in result.get("self_questions", []):
            st.markdown(f"- {q}")

        st.divider()
        st.subheader("Export")
        output_dir = result.get("output_dir", "")
        if output_dir:
            st.success(f"Saved to: `{output_dir}`")

        md_text  = result.get("markdown", "")
        txt_text = result.get("txt", "")
        flat = {k: v for k, v in raw.items() if not isinstance(v, (list, dict))}
        snap_bytes = pd.DataFrame([flat]).to_csv(index=False).encode("utf-8")
        t_sym = (raw.get("ticker") or ticker_input or "ticker").upper()

        c1, c2, c3 = st.columns(3)
        with c1:
            if md_text:
                st.download_button("⬇️ Markdown Report", md_text, f"{t_sym}_coach_report.md", "text/markdown", key="coach_dl_md")
        with c2:
            if txt_text:
                st.download_button("⬇️ TXT Report", txt_text, f"{t_sym}_coach_report.txt", "text/plain", key="coach_dl_txt")
        with c3:
            st.download_button("⬇️ CSV Snapshot", snap_bytes, f"{t_sym}_coach_snapshot.csv", "text/csv", key="coach_dl_csv")

        if md_text:
            with st.expander("Preview full report", expanded=False):
                st.markdown(md_text)


def _research_report_tab():
    from app.research.config import MODES, DEFAULT_MODE, MODE_DESCRIPTIONS
    from app.research.outputs import load_latest_report

    st.subheader("📑 Professional Equity Research Report Generator")
    st.caption("Enter a ticker to generate a structured sell-side style research note.")

    col1, col2, col3 = st.columns([2, 2, 1])
    with col1:
        ticker_input = st.text_input("Ticker Symbol", placeholder="e.g. AAPL, MSFT, 1155.KL",
                                     key="rr_ticker").strip().upper()
    with col2:
        mode = st.selectbox("Research Mode", MODES,
                            index=MODES.index(DEFAULT_MODE),
                            help="\n".join(f"{k}: {v}" for k, v in MODE_DESCRIPTIONS.items()),
                            key="rr_mode")
    with col3:
        st.write("")
        st.write("")
        generate = st.button("▶ Generate Report", type="primary", key="rr_generate")

    if generate and ticker_input:
        st.session_state["_rr_run_trigger"] = True
        st.session_state["_rr_ticker"] = ticker_input
        st.session_state["_rr_mode"] = mode

    if st.session_state.get("_rr_run_trigger", False):
        st.session_state["_rr_run_trigger"] = False
        t = st.session_state.get("_rr_ticker", "")
        m = st.session_state.get("_rr_mode", DEFAULT_MODE)
        if t:
            with st.spinner(f"Generating research report for **{t}**... (fetching data, scoring, writing report)"):
                try:
                    result = _run_research(t, m)
                    st.session_state["_rr_result"] = result
                    from ui.game_ui import track
                    track("research")
                    raw = result["raw"]
                    co_name = raw.get("company_name", t)
                    scores = result["scores"]
                    st.success(
                        f"✅ Report generated for **{co_name}** ({t}) — "
                        f"Score: {scores.total_score:.0f} | Grade: {scores.signal_quality} | "
                        f"Bucket: {raw.get('investment_bucket', '—')}"
                    )
                except Exception as e:
                    st.error(f"Report generation failed: {e}")
                    st.session_state["_rr_result"] = None

    result = st.session_state.get("_rr_result")
    if result is None and ticker_input:
        cached = load_latest_report(ticker_input)
        if cached.get("snapshot"):
            st.caption(f"Showing last saved report for {ticker_input}. Click Generate to refresh.")

    if result is None:
        st.info("Enter a ticker symbol above and click **Generate Report** to begin.")
        st.markdown("""
**What this tool does:**
- Fetches market data, financials, and filing metadata from Yahoo Finance and SEC EDGAR
- Scores the company across 6 dimensions (quality, growth, valuation, balance sheet, profitability, events)
- Classifies it into an investment bucket (Value, Quality, GARP, Dividend, Compounder, etc.)
- Writes a structured Markdown research note with SWOT, scenarios, and conclusion
- Exports Markdown, TXT, and CSV files locally

**Data sources:** Yahoo Finance (free, may be delayed) · SEC EDGAR (US listings only)

**Disclaimer:** This is a research tool for personal use. Not financial advice. Always verify data and consult a qualified advisor before acting.
        """)
        return

    raw = result["raw"]
    ticker_display = raw.get("ticker", ticker_input)
    co_name = raw.get("company_name", ticker_display)
    st.markdown(f"**{co_name}** ({ticker_display}) · {raw.get('sector', '')} · {raw.get('exchange', '')}")

    rtabs = st.tabs([
        "🧭 Verdict", "📊 Overview", "📈 Price & Trend", "💰 Fundamentals",
        "⚖️ Valuation", "🔀 Peers", "📋 Filings & Events",
        "🧠 SWOT / Scenarios", "📥 Export & Notes",
    ])
    with rtabs[0]: _research_verdict_tab(result)
    with rtabs[1]: _research_overview_tab(result)
    with rtabs[2]: _research_price_tab(result)
    with rtabs[3]: _research_fundamentals_tab(result)
    with rtabs[4]: _research_valuation_tab(result)
    with rtabs[5]: _research_peers_tab(result)
    with rtabs[6]: _research_filings_tab(result)
    with rtabs[7]: _research_swot_tab(result)
    with rtabs[8]: _research_export_tab(result)
