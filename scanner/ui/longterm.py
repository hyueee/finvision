"""FinVision UI — longterm (split from app.py)."""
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
from ui.common import _render_inline_chart, get_scan_list, show_scan_report
from ui.filters import filters_longterm


def _lt_run_section(run_fn, mode: str, scan_list: list, scan_source: str) -> pd.DataFrame | None:
    sess_key = "df_longterm"
    run = st.session_state.get("_lt_run_trigger", False)

    if run:
        st.session_state["_lt_run_trigger"] = False
        progress_bar = st.progress(0, text="Starting long-term scan...")
        status = st.empty()

        def cb(i, total, sym):
            pct = int((i / total) * 100)
            progress_bar.progress(pct, text=f"Fetching fundamentals: {sym} ({i+1}/{total})")
            status.text(f"Processing: {sym}")

        with st.spinner(f"Scanning {len(scan_list)} symbols..."):
            df = run_fn(scan_list, mode, progress_cb=cb)

        progress_bar.progress(100, text="Scan complete.")
        status.empty()
        show_scan_report(df, "Long-term scan")

        if not df.empty:
            save_longterm_outputs(df, mode)
            st.session_state[sess_key] = df
            st.success(f"Scan complete — {len(df)} companies from {scan_source}.")
        else:
            st.warning("No qualifying signals found.")
        return df

    df = st.session_state.get(sess_key)
    if df is None:
        df = load_longterm_latest()
        if df is not None and not df.empty:
            st.session_state[sess_key] = df
    return df if df is not None and not df.empty else pd.DataFrame()


def _lt_overview(df: pd.DataFrame):
    if df.empty:
        st.info("No results. Run a scan to populate this tab.")
        return

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Names", len(df))
    c2.metric("A-Rated", len(df[df["signal_quality"] == "A"]) if "signal_quality" in df.columns else "—")
    c3.metric("Avg Score", f"{df['total_score'].mean():.1f}" if "total_score" in df.columns else "—")
    for bucket, col, label in [
        ("VALUE", c4, "Value"), ("QUALITY", c5, "Quality"), ("DIVIDEND_INCOME", c6, "Dividend")
    ]:
        col.metric(label, len(df[df["investment_bucket"] == bucket]) if "investment_bucket" in df.columns else "—")

    col1, col2 = st.columns(2)
    with col1:
        if "investment_bucket" in df.columns:
            bc = df["investment_bucket"].value_counts().reset_index()
            bc.columns = ["Bucket", "Count"]
            fig = px.bar(bc.sort_values("Count", ascending=True), x="Count", y="Bucket",
                         orientation="h", title="Investment Bucket Distribution",
                         color="Count", color_continuous_scale="Teal")
            st.plotly_chart(fig, use_container_width=True, key="lt_overview_bucket_bar")

    with col2:
        if "signal_quality" in df.columns:
            qc = df["signal_quality"].value_counts().reset_index()
            qc.columns = ["Quality", "Count"]
            fig2 = px.pie(qc, names="Quality", values="Count", title="Signal Quality",
                          color="Quality",
                          color_discrete_map={"A": "#00e676", "B": "#40c4ff", "C": "#ffab40", "D": "#ff5252"})
            st.plotly_chart(fig2, use_container_width=True, key="lt_overview_quality_pie")

    col3, col4 = st.columns(2)
    with col3:
        if "sector" in df.columns:
            sc = df["sector"].value_counts().head(10).reset_index()
            sc.columns = ["Sector", "Count"]
            fig3 = px.bar(sc.sort_values("Count", ascending=True), x="Count", y="Sector",
                          orientation="h", title="Top Sectors", color="Count",
                          color_continuous_scale="Blues")
            st.plotly_chart(fig3, use_container_width=True, key="lt_overview_sector_bar")

    with col4:
        if "total_score" in df.columns:
            fig4 = px.histogram(df, x="total_score", nbins=20, title="Score Distribution",
                                color_discrete_sequence=["#40c4ff"])
            st.plotly_chart(fig4, use_container_width=True, key="lt_overview_hist")

    col5, col6 = st.columns(2)
    with col5:
        if "valuation_score" in df.columns and "quality_score" in df.columns:
            fig5 = px.scatter(df, x="valuation_score", y="quality_score",
                              color="investment_bucket" if "investment_bucket" in df.columns else None,
                              hover_data=["symbol", "company_name", "total_score"] if "symbol" in df.columns else None,
                              title="Valuation Score vs Quality Score")
            st.plotly_chart(fig5, use_container_width=True, key="lt_overview_val_qual")

    with col6:
        if "dividend_yield" in df.columns and "shareholder_return_score" in df.columns:
            fig6 = px.scatter(
                df[df["dividend_yield"] > 0] if "dividend_yield" in df.columns else df,
                x="dividend_yield", y="shareholder_return_score",
                hover_data=["symbol", "total_score"] if "symbol" in df.columns else None,
                title="Dividend Yield vs Shareholder Return Score",
                color_discrete_sequence=["#00e676"],
            )
            st.plotly_chart(fig6, use_container_width=True, key="lt_overview_div_scatter")

    st.subheader("Desk View")
    desk_cols_map = [
        ("Top 10 Focus Names", df.head(10)),
        ("Top 5 Value", df[df["investment_bucket"] == "VALUE"].head(5) if "investment_bucket" in df.columns else pd.DataFrame()),
        ("Top 5 Quality Compounders", df[df["investment_bucket"].isin(["QUALITY", "COMPOUNDER"])].head(5) if "investment_bucket" in df.columns else pd.DataFrame()),
        ("Top 5 Dividend", df[df["investment_bucket"] == "DIVIDEND_INCOME"].head(5) if "investment_bucket" in df.columns else pd.DataFrame()),
        ("Caution Names", df[df["investment_bucket"] == "OVERVALUED_CAUTION"].head(5) if "investment_bucket" in df.columns else pd.DataFrame()),
    ]
    show_cols = ["symbol", "company_name", "sector", "investment_bucket", "total_score",
                 "signal_quality", "trailing_pe", "dividend_yield", "roe", "revenue_growth"]
    for label, sub in desk_cols_map:
        if sub.empty:
            continue
        st.markdown(f"**{label}**")
        cols = [c for c in show_cols if c in sub.columns]
        st.dataframe(sub[cols].reset_index(drop=True), use_container_width=True)


def _lt_explorer(df: pd.DataFrame):
    filters_longterm()
    if df.empty:
        st.info("No results yet.")
        return

    sel_sym       = st.session_state.get("lt_sym",       "All")
    sel_sector    = st.session_state.get("lt_sector",    "All")
    sel_bucket    = st.session_state.get("lt_bucket",    "All")
    sel_quality   = st.session_state.get("lt_quality",   "All")
    sel_event_tag = st.session_state.get("lt_event_tag", "All")
    sel_regime    = st.session_state.get("lt_regime",    "All")
    min_score     = st.session_state.get("lt_min_score", 0)
    min_mcap      = st.session_state.get("lt_min_mcap",  0.0)
    pe_max        = st.session_state.get("lt_pe_max",    200.0)
    min_div       = st.session_state.get("lt_min_div",   0.0)
    min_rev_g     = st.session_state.get("lt_min_rev_g", -50)
    max_de        = st.session_state.get("lt_max_de",    500.0)
    sort_by       = st.session_state.get("lt_sort",      "total_score")

    fdf = df.copy()
    if sel_sym != "All" and "symbol" in fdf.columns:
        fdf = fdf[fdf["symbol"] == sel_sym]
    if sel_sector != "All" and "sector" in fdf.columns:
        fdf = fdf[fdf["sector"] == sel_sector]
    if sel_bucket != "All" and "investment_bucket" in fdf.columns:
        fdf = fdf[fdf["investment_bucket"] == sel_bucket]
    if sel_quality != "All" and "signal_quality" in fdf.columns:
        fdf = fdf[fdf["signal_quality"] == sel_quality]
    if sel_event_tag != "All" and "event_tag" in fdf.columns:
        fdf = fdf[fdf["event_tag"] == sel_event_tag]
    if sel_regime != "All" and "signal_regime" in fdf.columns:
        fdf = fdf[fdf["signal_regime"] == sel_regime]
    if "total_score" in fdf.columns:
        fdf = fdf[fdf["total_score"] >= min_score]
    if "market_cap" in fdf.columns and min_mcap > 0:
        fdf = fdf[fdf["market_cap"] >= min_mcap * 1e9]
    if "trailing_pe" in fdf.columns and pe_max < 200:
        fdf = fdf[(fdf["trailing_pe"] <= pe_max) | (fdf["trailing_pe"] <= 0)]
    if "dividend_yield" in fdf.columns and min_div > 0:
        fdf = fdf[fdf["dividend_yield"] >= min_div]
    if "revenue_growth" in fdf.columns:
        rev_g_col = fdf["revenue_growth"]
        if rev_g_col.max() <= 5:
            fdf = fdf[rev_g_col * 100 >= min_rev_g]
        else:
            fdf = fdf[rev_g_col >= min_rev_g]
    if "debt_to_equity" in fdf.columns and max_de < 500:
        fdf = fdf[(fdf["debt_to_equity"] <= max_de) | (fdf["debt_to_equity"] <= 0)]
    if sort_by in fdf.columns:
        fdf = fdf.sort_values(sort_by, ascending=(sort_by == "debt_to_equity"))

    st.caption(f"{len(fdf)} companies match filters")

    display_cols = [
        "symbol", "company_name", "sector", "investment_bucket", "signal_quality",
        "total_score", "trailing_pe", "forward_pe", "price_to_book", "dividend_yield",
        "roe", "revenue_growth", "profit_margin", "debt_to_equity",
    ]
    show = [c for c in display_cols if c in fdf.columns]
    st.dataframe(fdf[show].reset_index(drop=True), use_container_width=True)

    if not fdf.empty:
        csv = fdf.to_csv(index=False).encode("utf-8")
        st.download_button("Download Filtered Results", csv, "longterm_filtered.csv", "text/csv",
                           key="lt_download")

    st.subheader("Company Detail Card")
    if not fdf.empty and "symbol" in fdf.columns:
        syms = fdf["symbol"].tolist()
        sel = st.selectbox("Select company", syms, key="lt_detail_sym")
        row = fdf[fdf["symbol"] == sel].iloc[0] if sel in syms else None
        if row is not None:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Symbol", str(row.get("symbol", "—")))
            c2.metric("Score", str(row.get("total_score", "—")))
            c3.metric("Quality", str(row.get("signal_quality", "—")))
            c4.metric("Bucket", str(row.get("investment_bucket", "—")))

            c5, c6, c7, c8 = st.columns(4)
            c5.metric("P/E", f"{row.get('trailing_pe', 0):.1f}" if row.get("trailing_pe") else "—")
            c6.metric("P/B", f"{row.get('price_to_book', 0):.2f}" if row.get("price_to_book") else "—")
            c7.metric("ROE %", f"{row.get('roe', 0):.1f}" if row.get("roe") else "—")
            c8.metric("Div Yield", f"{row.get('dividend_yield', 0):.2f}%" if row.get("dividend_yield") else "—")

            c9, c10, c11, c12 = st.columns(4)
            c9.metric("Rev Growth", f"{row.get('revenue_growth', 0):.1f}%" if row.get("revenue_growth") else "—")
            c10.metric("FCF", f"${row.get('free_cash_flow', 0)/1e9:.2f}B" if row.get("free_cash_flow") else "—")
            c11.metric("D/E", f"{row.get('debt_to_equity', 0):.0f}" if row.get("debt_to_equity") else "—")
            c12.metric("Beta", f"{row.get('beta', 1):.2f}" if row.get("beta") else "—")

            st.markdown(f"**{row.get('company_name', '')}** | {row.get('sector', '')} — {row.get('industry', '')}")
            st.markdown(f"**Strategy:** {row.get('strategy_hint', '—')}")
            st.markdown(f"**Thesis:** {row.get('thesis', '—')}")
            st.markdown(f"**Investment Note:** {row.get('investment_note', '—')}")
            if row.get("caution_note"):
                st.warning(f"Caution: {row['caution_note']}")
            if row.get("event_note"):
                st.info(f"Events: {row['event_note']}")
            if row.get("analyst_target_mean") and row.get("current_price"):
                upside = (row["analyst_target_mean"] / row["current_price"] - 1) * 100
                st.metric("Analyst Target", f"${row['analyst_target_mean']:.2f}",
                          delta=f"{upside:+.1f}% upside")


def _lt_top_ideas(df: pd.DataFrame):
    if df.empty:
        st.info("No results yet.")
        return

    sections = [
        ("VALUE", "💰 Best Value Candidates",
         "Low valuation multiples with acceptable quality and cash flow."),
        ("QUALITY", "🏆 Best Quality Businesses",
         "Strong margins, high ROE, consistent profitability — durable moat candidates."),
        ("GROWTH_AT_REASONABLE_PRICE", "📈 Best GARP Ideas",
         "Good growth at a price that hasn't fully priced in the opportunity."),
        ("DIVIDEND_INCOME", "💵 Best Dividend / Income",
         "Meaningful yield with sustainable payout — income-oriented portfolios."),
        ("COMPOUNDER", "♾️ Best Long-Term Compounders",
         "Quality + growth + reasonable valuation — built to compound over a decade."),
        ("OVERVALUED_CAUTION", "⚠️ Caution / Overvalued Names",
         "Rich valuation relative to fundamentals — avoid chasing, monitor for better entry."),
    ]

    for bucket, title, desc in sections:
        sub = df[df["investment_bucket"] == bucket].head(10) if "investment_bucket" in df.columns else pd.DataFrame()
        st.subheader(title)
        st.caption(desc)
        if sub.empty:
            st.info(f"No {bucket} names in current results.")
            continue
        cols = ["symbol", "company_name", "sector", "total_score", "signal_quality",
                "trailing_pe", "dividend_yield", "roe", "revenue_growth", "strategy_hint"]
        show = [c for c in cols if c in sub.columns]
        st.dataframe(sub[show].reset_index(drop=True), use_container_width=True)
        for _, row in sub.head(3).iterrows():
            sym = row.get("symbol", "?")
            with st.expander(f"{sym} — {row.get('company_name','')} | RS {row.get('rs_rank','—')}", expanded=False):
                m1, m2, m3, m4, m5 = st.columns(5)
                m1.metric("Score",    str(row.get("total_score", "—")))
                m2.metric("RS Rank",  str(row.get("rs_rank", "—")))
                m3.metric("ROIC",     f"{row.get('roic', 0):.1f}%" if row.get('roic') else "N/A",
                          help="Return on Invested Capital. >15% = moat. >20% = exceptional.")
                m4.metric("Health",   f"{row.get('health_score',0)}/9",
                          help="Piotroski-inspired 9-point health checklist")
                fcf_yield = row.get("fcf_yield")
                m5.metric("FCF Yield", f"{float(fcf_yield):.1f}%" if pd.notna(fcf_yield) else "N/A",
                          help="Free Cash Flow / Market Cap. >3% = generates real cash.")
                st.markdown(f"**Thesis:** {row.get('thesis', '—')}")
                st.markdown(f"**Note:** {row.get('investment_note', '—')}")
                if row.get("conviction_label"):
                    st.markdown(f"**Conviction:** {row.get('conviction_label','—')}")
                if row.get("caution_note") and "No major" not in str(row.get("caution_note","")):
                    st.warning(row["caution_note"])
                if st.button(f"📈 Chart: {sym}", key=f"lt_chart_{sym}_{bucket}"):
                    _render_inline_chart(sym)
        st.divider()

    st.subheader("⭐ All A-Rated Names")
    a_df = df[df["signal_quality"] == "A"].head(20) if "signal_quality" in df.columns else pd.DataFrame()
    if a_df.empty:
        st.info("No A-rated names in current results.")
    else:
        show = [c for c in ["symbol", "company_name", "investment_bucket", "total_score",
                            "trailing_pe", "roe", "revenue_growth", "strategy_hint"]
                if c in a_df.columns]
        st.dataframe(a_df[show].reset_index(drop=True), use_container_width=True)


def _lt_event_panel(df: pd.DataFrame):
    if df.empty:
        st.info("No results yet.")
        return

    if "has_upcoming_earnings" not in df.columns:
        st.info("No event data available.")
        return

    st.caption("📅 Earnings dates are approximate — sourced from Yahoo Finance. Verify with your broker or the company's IR page.")
    ev_df = df[df["has_upcoming_earnings"] == True].copy()
    if ev_df.empty:
        st.success("No upcoming earnings in current scan results.")
        return

    tickers_with_earn = ev_df["underlying"].nunique() if "underlying" in ev_df.columns else len(ev_df)
    st.warning(f"{len(ev_df)} results ({ev_df['symbol'].nunique() if 'symbol' in ev_df.columns else '?'} companies) have upcoming earnings.")

    show = ["symbol", "company_name", "earnings_date", "days_to_earnings", "event_tag",
            "investment_bucket", "total_score", "signal_quality", "strategy_hint"]
    st.dataframe(ev_df[[c for c in show if c in ev_df.columns]].reset_index(drop=True),
                 use_container_width=True)

    st.subheader("Event Research Notes")
    for sym in (ev_df["symbol"].unique() if "symbol" in ev_df.columns else []):
        row = ev_df[ev_df["symbol"] == sym].iloc[0]
        days = row.get("days_to_earnings", "?")
        note = row.get("event_note", "")
        bucket = row.get("investment_bucket", "")
        st.markdown(f"**{sym}** ({row.get('company_name','')}) | {bucket} | Earnings in **{days}d** — {note}")


def _longterm_scanner_section(run_fn):
    scan_list, scan_source = get_scan_list("longterm")

    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        mode = st.selectbox("Investor style", LONGTERM_MODES, format_func=lambda m: str(m).replace("_mode", "").replace("_", " ").capitalize(),
                            index=LONGTERM_MODES.index(LONGTERM_DEFAULT) if LONGTERM_DEFAULT in LONGTERM_MODES else 0,
                            key="mode_longterm")
    with col2:
        st.metric("Scan Universe", len(scan_list))
    with col3:
        if st.button("▶ Run Long-Term Scan", key="run_longterm", type="primary"):
            st.session_state["_lt_run_trigger"] = True

    st.caption(f"Source: **{scan_source}** | Mode: {LONGTERM_MODE_DESC.get(mode, '')}")

    df = _lt_run_section(run_fn, mode, scan_list, scan_source)
    if df is None:
        df = pd.DataFrame()

    sub_tabs = st.tabs(["📋 Overview", "🔍 Signal Explorer", "🏆 Top Ideas", "📅 Event Panel"])
    with sub_tabs[0]:
        _lt_overview(df)
    with sub_tabs[1]:
        _lt_explorer(df)
    with sub_tabs[2]:
        _lt_top_ideas(df)
    with sub_tabs[3]:
        _lt_event_panel(df)
