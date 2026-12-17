"""FinVision UI — options (split from app.py)."""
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
from ui.common import _bucket_color, show_scan_report
from ui.filters import filters_options


def _options_overview_tab(df: pd.DataFrame):
    if df.empty:
        st.info("No results. Run a scan to populate this tab.")
        return

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Contracts Scanned", len(df))
    c2.metric("Avg Score", f"{df['total_score'].mean():.1f}" if "total_score" in df else "—")
    if "signal_quality" in df.columns:
        c3.metric("Signal A Count", len(df[df["signal_quality"] == "A"]))
    if "scanner_bucket" in df.columns:
        sell_count = len(df[df["scanner_bucket"] == "HIGH_IV_SELL"])
        buy_count = len(df[df["scanner_bucket"] == "LOW_IV_BUY"])
        c4.metric("IV Sell Setups", sell_count)
        c5.metric("IV Buy Setups", buy_count)

    col1, col2 = st.columns(2)
    with col1:
        if "scanner_bucket" in df.columns:
            counts = df["scanner_bucket"].value_counts().reset_index()
            counts.columns = ["Bucket", "Count"]
            fig = px.pie(counts, names="Bucket", values="Count", title="Bucket Distribution",
                         color="Bucket",
                         color_discrete_map={"HIGH_IV_SELL": "#ff5252", "LOW_IV_BUY": "#00e676", "NEUTRAL": "#aaaaaa"})
            st.plotly_chart(fig, use_container_width=True, key="opt_overview_pie")

    with col2:
        if "signal_quality" in df.columns:
            q_counts = df["signal_quality"].value_counts().reset_index()
            q_counts.columns = ["Quality", "Count"]
            fig2 = px.bar(q_counts, x="Quality", y="Count", title="Signal Quality Distribution",
                          color="Quality",
                          color_discrete_map={"A": "#00e676", "B": "#40c4ff", "C": "#ffab40", "D": "#ff5252"})
            st.plotly_chart(fig2, use_container_width=True, key="opt_overview_quality_bar")

    col3, col4 = st.columns(2)
    with col3:
        if "total_score" in df.columns:
            fig3 = px.histogram(df, x="total_score", nbins=20, title="Score Distribution",
                                color_discrete_sequence=["#40c4ff"])
            st.plotly_chart(fig3, use_container_width=True, key="opt_overview_hist")

    with col4:
        if "implied_volatility" in df.columns and "total_score" in df.columns:
            fig4 = px.scatter(df, x="implied_volatility", y="total_score",
                              color="scanner_bucket" if "scanner_bucket" in df.columns else None,
                              hover_data=["underlying", "option_type", "strike"] if "underlying" in df.columns else None,
                              title="IV vs Score",
                              color_discrete_map={"HIGH_IV_SELL": "#ff5252", "LOW_IV_BUY": "#00e676", "NEUTRAL": "#aaaaaa"})
            st.plotly_chart(fig4, use_container_width=True, key="opt_overview_scatter")

    st.subheader("Desk View — Top 10 Signals")
    desk_cols = ["underlying", "option_type", "strike", "expiry", "dte",
                 "implied_volatility", "total_score", "signal_quality", "scanner_bucket", "strategy_hint"]
    display = [c for c in desk_cols if c in df.columns]
    st.dataframe(df[display].head(10).reset_index(drop=True), use_container_width=True)


def _options_explorer_tab(df: pd.DataFrame):
    if df.empty:
        st.info("No results yet.")
        return

    sel_ticker = st.session_state.get("opt_ticker", "All")
    sel_bucket = st.session_state.get("opt_bucket", "All")
    sel_type   = st.session_state.get("opt_type",   "All")
    sel_quality= st.session_state.get("opt_quality","All")
    sel_regime = st.session_state.get("opt_regime", "All")
    sel_event  = st.session_state.get("opt_event",  False)
    min_score  = st.session_state.get("opt_minscore", 0)
    min_oi     = st.session_state.get("opt_minoi",    0)
    max_spread = st.session_state.get("opt_spread",   10.0)
    dte_range  = st.session_state.get("opt_dte",      (7, 45))

    fdf = df.copy()
    if sel_ticker != "All":
        fdf = fdf[fdf["underlying"] == sel_ticker]
    if sel_bucket != "All" and "scanner_bucket" in fdf.columns:
        fdf = fdf[fdf["scanner_bucket"] == sel_bucket]
    if sel_type != "All" and "option_type" in fdf.columns:
        fdf = fdf[fdf["option_type"] == sel_type]
    if sel_quality != "All" and "signal_quality" in fdf.columns:
        fdf = fdf[fdf["signal_quality"] == sel_quality]
    if sel_regime != "All" and "signal_regime" in fdf.columns:
        fdf = fdf[fdf["signal_regime"] == sel_regime]
    if sel_event and "has_upcoming_earnings" in fdf.columns:
        fdf = fdf[fdf["has_upcoming_earnings"] == True]
    if "total_score" in fdf.columns:
        fdf = fdf[fdf["total_score"] >= min_score]
    if "open_interest" in fdf.columns:
        fdf = fdf[fdf["open_interest"] >= min_oi]
    if "spread_pct" in fdf.columns:
        fdf = fdf[fdf["spread_pct"] <= max_spread / 100]
    if "dte" in fdf.columns:
        fdf = fdf[(fdf["dte"] >= dte_range[0]) & (fdf["dte"] <= dte_range[1])]

    st.caption(f"{len(fdf)} contracts match filters")

    display_cols = [
        "underlying", "option_type", "strike", "expiry", "dte",
        "bid", "ask", "volume", "open_interest", "implied_volatility",
        "spread_pct", "moneyness_pct", "scanner_bucket",
        "total_score", "signal_quality", "strategy_hint",
    ]
    show_cols = [c for c in display_cols if c in fdf.columns]
    st.dataframe(fdf[show_cols].reset_index(drop=True), use_container_width=True)

    if not fdf.empty:
        csv = fdf.to_csv(index=False).encode("utf-8")
        st.download_button("Download Filtered Results", csv, "options_filtered.csv", "text/csv")

    st.subheader("Contract Detail")
    if not fdf.empty and "underlying" in fdf.columns:
        idx = st.number_input("Row index", min_value=0, max_value=max(0, len(fdf) - 1), value=0, step=1, key="opt_detail_idx")
        row = fdf.iloc[int(idx)]
        detail_cols = st.columns(4)
        detail_cols[0].metric("Ticker", str(row.get("underlying", "—")))
        detail_cols[1].metric("Type", str(row.get("option_type", "—")))
        detail_cols[2].metric("Strike", f"${row.get('strike', 0):.2f}")
        detail_cols[3].metric("Score", str(row.get("total_score", "—")))

        d2 = st.columns(4)
        d2[0].metric("IV", f"{row.get('implied_volatility', 0):.2%}")
        d2[1].metric("DTE", str(row.get("dte", "—")))
        d2[2].metric("OI", f"{int(row.get('open_interest', 0)):,}")
        d2[3].metric("Volume", f"{int(row.get('volume', 0)):,}")

        bucket = str(row.get("scanner_bucket", ""))
        bcolor = _bucket_color(bucket)
        st.markdown(f"**Bucket:** <span style='color:{bcolor};font-weight:bold'>{bucket}</span> | "
                    f"**Regime:** {row.get('signal_regime','—')} | **Quality:** {row.get('signal_quality','—')}",
                    unsafe_allow_html=True)
        st.markdown(f"**Strategy:** {row.get('strategy_hint','—')}")
        st.markdown(f"**Thesis:** {row.get('thesis','—')}")
        st.markdown(f"**Trade Note:** {row.get('trade_note','—')}")
        if row.get("has_upcoming_earnings"):
            st.warning(f"Earnings in {row.get('days_to_earnings','?')} days ({row.get('earnings_date','?')})")
            st.caption(row.get("event_note", ""))


def _options_top_setups_tab(df: pd.DataFrame):
    if df.empty:
        st.info("No results yet.")
        return

    sub = st.tabs(["🔴 Top IV Sell", "🟢 Top IV Buy", "⭐ Top A Signals", "📅 Top Events"])

    with sub[0]:
        sell_df = df[df["scanner_bucket"] == "HIGH_IV_SELL"].head(10) if "scanner_bucket" in df.columns else pd.DataFrame()
        _render_setup_cards(sell_df, "#ff5252")

    with sub[1]:
        buy_df = df[df["scanner_bucket"] == "LOW_IV_BUY"].head(10) if "scanner_bucket" in df.columns else pd.DataFrame()
        _render_setup_cards(buy_df, "#00e676")

    with sub[2]:
        a_df = df[df["signal_quality"] == "A"].head(10) if "signal_quality" in df.columns else pd.DataFrame()
        _render_setup_cards(a_df, "#40c4ff")

    with sub[3]:
        ev_df = df[df["has_upcoming_earnings"] == True].head(10) if "has_upcoming_earnings" in df.columns else pd.DataFrame()
        _render_setup_cards(ev_df, "#ffab40")


def _render_setup_cards(df: pd.DataFrame, accent_color: str):
    if df.empty:
        st.info("No setups in this category.")
        return
    for _, row in df.iterrows():
        sym = row.get("underlying", "?")
        opt_type = row.get("option_type", "?")
        strike = row.get("strike", 0)
        expiry = row.get("expiry", "?")
        score = row.get("total_score", 0)
        quality = row.get("signal_quality", "?")
        iv = row.get("implied_volatility", 0)
        bucket = row.get("scanner_bucket", "?")
        hint = row.get("strategy_hint", "")
        thesis = row.get("thesis", "")
        trade_note = row.get("trade_note", "")
        days_earn = row.get("days_to_earnings")

        title = f"**{sym}** | {opt_type} ${strike:.0f} exp:{expiry} | Score:{score} | {quality} | IV:{iv:.2%}"
        with st.expander(title, expanded=False):
            c = st.columns(4)
            c[0].markdown(f"**Bucket:** <span style='color:{accent_color}'>{bucket}</span>", unsafe_allow_html=True)
            c[1].markdown(f"**Regime:** {row.get('signal_regime','—')}")
            c[2].markdown(f"**OI:** {int(row.get('open_interest', 0)):,}")
            c[3].markdown(f"**Vol:** {int(row.get('volume', 0)):,}")
            if hint:
                st.markdown(f"**Strategy:** {hint}")
            if thesis:
                st.markdown(f"**Thesis:** {thesis}")
            if trade_note:
                st.markdown(f"**Trade Note:** {trade_note}")
            if days_earn is not None:
                st.warning(f"Earnings in {days_earn} days ({row.get('earnings_date','?')})")
                st.caption(row.get("event_note", ""))


def _options_event_tab(df: pd.DataFrame):
    if df.empty:
        st.info("No results yet.")
        return

    if "has_upcoming_earnings" not in df.columns:
        st.info("No event data available.")
        return

    ev_df = df[df["has_upcoming_earnings"] == True].copy()
    if ev_df.empty:
        st.success("No upcoming earnings found in current watchlist options results.")
        return

    st.warning(f"{ev_df['underlying'].nunique() if 'underlying' in ev_df.columns else len(ev_df)} tickers with upcoming earnings.")

    display = ["underlying", "earnings_date", "days_to_earnings", "event_tag",
               "option_type", "strike", "expiry", "dte", "implied_volatility",
               "total_score", "signal_quality", "scanner_bucket", "strategy_hint"]
    show = [c for c in display if c in ev_df.columns]
    st.dataframe(ev_df[show].reset_index(drop=True), use_container_width=True)

    st.subheader("Event Notes")
    for sym in ev_df["underlying"].unique() if "underlying" in ev_df.columns else []:
        sym_rows = ev_df[ev_df["underlying"] == sym]
        note = sym_rows.iloc[0].get("event_note", "") if not sym_rows.empty else ""
        days = sym_rows.iloc[0].get("days_to_earnings", "?") if not sym_rows.empty else "?"
        st.markdown(f"**{sym}** (Earnings in {days}d): {note}")


def _options_workstation_tab():
    """Options Research Workstation — Tool 1: Scanner, Tool 2: Single Stock Analyzer."""
    st.subheader("🎯 Options Research Workstation")
    st.caption(
        "Research tool only. Never a trade signal. "
        "All outputs say: worth studying · potential setup · strategy to study · avoid for now."
    )
    st.warning(
        "⚠️ **Data notice:** Option chains sourced from Yahoo Finance reflect the **previous session's close** — not live. "
        "IV Rank / Greeks unavailable from free data. "
        "Always verify liquidity with your broker. "
        "Malaysia stocks are excluded from options scanner — options liquidity is not available via this data source. "
        "**Nothing here is financial advice. No buy or sell instructions.**"
    )

    view = st.radio(
        "Options tool",
        ["📡 Options Opportunity Scanner", "🔬 Single Stock Analyzer"],
        horizontal=True,
        key="opt_ws_view",
        label_visibility="collapsed",
    )

    if view == "📡 Options Opportunity Scanner":
        _options_scanner_tool()
    else:
        _options_single_stock_tool()


def _open_options_analyzer(ticker: str):
    """Route an options scanner candidate into the analyzer with its ticker filled."""
    ticker = str(ticker or "").strip().upper()
    if not ticker:
        return
    st.session_state["opt_ws_view"] = "🔬 Single Stock Analyzer"
    st.session_state["opt_sa_ticker"] = ticker
    st.session_state["_opt_sa_ticker"] = ticker


def _options_scanner_tool():
    filters_options()
    from app.options_workstation.config import (
        get_options_universe, ALERT_CATEGORIES, RATING_EXCELLENT, RATING_GOOD, RATING_WATCHLIST,
    )
    from app.options_workstation.opportunity_scanner import scan_universe
    from app.options_workstation.outputs import save_scanner_outputs, load_latest_scanner
    from app.options_workstation.explanations import explain_opportunity_category

    st.markdown("### 📡 Options Opportunity Scanner")
    st.caption(
        "Scans US optionable stocks, scores options liquidity, IV environment, and strategy suitability. "
        "Results are research candidates only — not buy or sell signals."
    )

    # Sidebar reads
    sel_cat    = st.session_state.get("opt_ws_cat",       "All")
    min_score  = st.session_state.get("opt_ws_min_score", 50)
    min_vol    = st.session_state.get("opt_ws_min_vol",   0)
    max_spread = st.session_state.get("opt_ws_max_spread",15.0)
    show_avoid = st.session_state.get("opt_ws_show_avoid",False)

    options_universe = get_options_universe()
    col1, col2 = st.columns([3, 1])
    with col2:
        st.metric("Full universe", len(options_universe))
    with col1:
        run = st.button("▶ Scan Options Universe", type="primary", key="opt_ws_run")

    st.caption(
        "Scans every available US-listed symbol, then keeps names with usable options · "
        "DTE 7–45 · Min volume 50 · Min OI 100 · Max spread 15% · "
        "Price ≥$5 · Avg daily volume ≥500K"
    )

    if run:
        st.session_state["_opt_ws_trigger"] = True

    if st.session_state.get("_opt_ws_trigger", False):
        st.session_state["_opt_ws_trigger"] = False
        tickers = options_universe

        pb = st.progress(0, text="Starting options scan...")
        stat = st.empty()

        def _cb(i, total, sym):
            pb.progress(int(i / total * 100), text=f"Scanning {sym} ({i}/{total})")
            stat.text(f"Processing: {sym}")

        try:
            result_df = scan_universe(tickers, progress_cb=_cb)
            show_scan_report(result_df if hasattr(result_df, "attrs") else None, "Options scan")
            pb.progress(100, text="Done.")
            stat.empty()
            if not result_df.empty:
                save_scanner_outputs(result_df)
                st.session_state["_opt_ws_scan"] = result_df
                good = len(result_df[result_df.get("rating", pd.Series()) != "AVOID"]) \
                       if "rating" in result_df.columns else len(result_df)
                st.success(f"Scanned {len(result_df)} stocks — {good} candidates worth studying.")
            else:
                st.warning("No options candidates found in the available US universe.")
        except Exception as e:
            st.error(f"Scan failed: {e}")
            pb.empty(); stat.empty()

    scan_df = st.session_state.get("_opt_ws_scan")
    if scan_df is None:
        try:
            scan_df = load_latest_scanner()
            if scan_df is not None and not scan_df.empty:
                st.caption("Showing last saved options scan results.")
        except Exception:
            pass

    if scan_df is None or scan_df.empty:
        st.info(
            "No scan results yet. Click **Scan Options Universe** to start.\n\n"
            "The scanner will:\n"
            "- Filter for stocks with liquid options (volume, OI, spread)\n"
            "- Score each based on IV environment, trend, and liquidity\n"
            "- Suggest which option strategy families may be worth studying\n"
            "- Flag which to avoid"
        )
        return

    if "scan_date" in scan_df.columns:
        scan_dates = scan_df["scan_date"].dropna().astype(str).unique().tolist()
        if scan_dates:
            st.caption(f"Data freshness: this scan was generated on {scan_dates[0]}. Re-run the scanner before acting on any price range.")

    # Apply filters
    fdf = scan_df.copy()
    score_col = "total_options_score" if "total_options_score" in fdf.columns else "total_score"
    if score_col in fdf.columns:
        fdf = fdf[fdf[score_col] >= min_score]
    cat_col = "category" if "category" in fdf.columns else "alert_category"
    if sel_cat != "All" and cat_col in fdf.columns:
        fdf = fdf[fdf[cat_col] == sel_cat]
    if "avg_volume" in fdf.columns and min_vol > 0:
        fdf = fdf[fdf["avg_volume"] >= min_vol]
    if "avg_spread_pct" in fdf.columns and max_spread < 15:
        fdf = fdf[fdf["avg_spread_pct"] <= max_spread]
    if not show_avoid and cat_col in fdf.columns:
        fdf = fdf[fdf[cat_col] != "AVOID_LOW_LIQUIDITY"]

    # Summary metrics
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Scanned", len(scan_df))
    c2.metric("Candidates", len(fdf))
    if cat_col in scan_df.columns:
        avoid_n = len(scan_df[scan_df[cat_col] == "AVOID_LOW_LIQUIDITY"])
        c3.metric("Avoid (illiquid)", avoid_n)
    if score_col in fdf.columns:
        c4.metric("Avg Score", f"{fdf[score_col].mean():.0f}" if not fdf.empty else "—")

    # Category distribution chart
    if cat_col in fdf.columns and not fdf.empty:
        cat_counts = fdf[cat_col].value_counts().reset_index()
        cat_counts.columns = ["Category", "Count"]
        fig = px.bar(cat_counts, x="Count", y="Category", orientation="h",
                     title="Options Opportunity Categories",
                     color="Count", color_continuous_scale="Teal")
        fig.update_layout(height=300, showlegend=False, coloraxis_showscale=False)
        st.plotly_chart(fig, use_container_width=True, key="opt_ws_cat_bar")

    # Scatter: liquidity vs score
    liq_col = "options_liquidity_score"
    if liq_col in fdf.columns and score_col in fdf.columns and not fdf.empty:
        fig2 = px.scatter(fdf, x=liq_col, y=score_col,
                          hover_data=["ticker"] if "ticker" in fdf.columns else None,
                          color=cat_col if cat_col in fdf.columns else None,
                          title="Options Liquidity vs Total Score",
                          labels={liq_col: "Options Liquidity Score", score_col: "Total Score"})
        st.plotly_chart(fig2, use_container_width=True, key="opt_ws_scatter")

    # Top candidates table
    st.subheader("Top Options Candidates")
    st.caption(
        "Entry score (0–100) combines strategy fit (65%), quoted bid–ask quality (25%), and chain liquidity (10%). "
        "It evaluates the setup and executable quote—not whether the stock will move as expected."
    )
    show_cols = [c for c in [
        "ticker", "company_name", "price", "trend",
        "iv_label", "avg_iv", cat_col, score_col,
        "rating", "top_strategy_1", "top_setup_1_action", "top_setup_1_strike",
        "top_setup_1_entry_start", "top_setup_1_score", "options_liquidity_score",
        "spread_quality_score", "avg_spread_pct",
    ] if c in fdf.columns]
    if not fdf.empty:
        candidate_tickers = fdf.sort_values(score_col, ascending=False)["ticker"].dropna().astype(str).tolist()
        route_col, route_button_col = st.columns([3, 1])
        with route_col:
            selected_candidate = st.selectbox(
                "Open candidate in Single Stock Analyzer",
                candidate_tickers,
                key="opt_ws_selected_candidate",
            )
        with route_button_col:
            st.write("")
            st.write("")
            st.button(
                "🔬 Analyze",
                key="opt_ws_analyze_selected",
                type="primary",
                use_container_width=True,
                on_click=_open_options_analyzer,
                args=(selected_candidate,),
            )
        st.dataframe(
            fdf[show_cols].sort_values(score_col, ascending=False).reset_index(drop=True),
            use_container_width=True,
        )

    # Candidate cards
    st.subheader("Candidate Research Notes")
    for _, row in fdf[fdf[cat_col] != "AVOID_LOW_LIQUIDITY"].head(10).iterrows() if cat_col in fdf.columns else []:
        ticker  = row.get("ticker", "?")
        score   = row.get(score_col, 0)
        rating  = row.get("rating", "—")
        cat     = row.get(cat_col, "—")
        iv_lab  = row.get("iv_label", "—")
        trend   = row.get("trend", "—")
        summary = row.get("beginner_summary", "")
        strat   = row.get("top_strategy_1", "—")
        risks   = row.get("beginner_summary", "")
        spread  = row.get("avg_spread_pct", None)

        with st.expander(
            f"**{ticker}** — Score: {score:.0f} | {rating} | {cat}", expanded=False
        ):
            st.button(
                "🔬 Analyze",
                key=f"opt_ws_open_analyzer_{ticker}",
                on_click=_open_options_analyzer,
                args=(ticker,),
            )
            cc1, cc2, cc3, cc4 = st.columns(4)
            cc1.metric("Trend",    trend)
            cc2.metric("IV Level", iv_lab)
            cc3.metric("Rating",   rating)
            cc4.metric("Spread %", f"{spread:.1f}%" if spread else "N/A")

            st.markdown(f"**Best strategy family to study:** {strat}")
            if summary:
                st.info(f"💡 {summary}")
            if risks:
                st.warning(f"**Main risks:** {risks}")
            why = row.get("category_note", "")
            if why:
                st.markdown(f"**Why suitable for options research:** {why}")
            strats_to_study = [row.get("top_strategy_1",""), row.get("top_strategy_2",""), row.get("top_strategy_3","")]
            strats_to_study = [s for s in strats_to_study if s]
            if strats_to_study:
                st.markdown("**Strategies to study:** " + " · ".join(strats_to_study))
            st.markdown("**Contract direction & limit-price guide:**")
            st.caption("Entry score = strategy fit (65%) + quoted net-price quality (25%) + chain liquidity (10%). A low quote-quality component means the range may be hard to execute.")
            for setup_index in range(1, 4):
                action = row.get(f"top_setup_{setup_index}_action")
                if not action:
                    continue
                strike = row.get(f"top_setup_{setup_index}_strike")
                expiry = row.get(f"top_setup_{setup_index}_expiry")
                entry_start = row.get(f"top_setup_{setup_index}_entry_start")
                entry_limit = row.get(f"top_setup_{setup_index}_entry_limit")
                price_type = row.get(f"top_setup_{setup_index}_price_type")
                entry_score = row.get(f"top_setup_{setup_index}_score")
                message = row.get(f"top_setup_{setup_index}_message", "")
                setup_name = row.get(f"top_strategy_{setup_index}", "Setup")
                strike_text = f"${float(strike):.2f}" if pd.notna(strike) else "N/A"
                score_text = f"{float(entry_score):.0f}/100" if pd.notna(entry_score) else "N/A"
                st.markdown(f"- **{setup_name}: {action} {strike_text}** · expiry: {expiry or 'N/A'} · entry score: **{score_text}**")
                if pd.notna(entry_start) and pd.notna(entry_limit):
                    if price_type == "CREDIT":
                        st.caption(f"  Net-credit range: ${float(entry_limit):.2f}–${float(entry_start):.2f}; start at the higher amount and do not accept less than the lower amount.")
                    else:
                        st.caption(f"  Net-debit range: ${float(entry_start):.2f}–${float(entry_limit):.2f}; start at the lower amount and do not pay above the upper amount.")
                if message:
                    st.caption(f"  {message}")

    # Avoid list
    if show_avoid and cat_col in scan_df.columns:
        avoid_df = scan_df[scan_df[cat_col] == "AVOID_LOW_LIQUIDITY"]
        if not avoid_df.empty:
            st.divider()
            st.subheader("Avoid — Low Liquidity")
            st.caption("These stocks had insufficient option volume, open interest, or excessive spreads.")
            st.dataframe(
                avoid_df[["ticker", "avg_spread_pct", "options_liquidity_score"]
                          if all(c in avoid_df.columns for c in ["ticker","avg_spread_pct","options_liquidity_score"])
                          else ["ticker"]].reset_index(drop=True),
                use_container_width=True,
            )

    # Export
    if not fdf.empty:
        csv = fdf.to_csv(index=False).encode("utf-8")
        st.download_button("⬇️ Download Candidates CSV", csv,
                           "options_candidates.csv", "text/csv", key="opt_ws_dl")


def _options_single_stock_tool():
    from app.options_workstation.single_stock_analyzer import analyze_single_stock
    from app.options_workstation.explanations import explain_strategy
    from app.options_workstation.outputs import save_analyzer_outputs, load_latest_analysis
    from app.options_workstation.report_builder import build_analyzer_report, build_txt_report
    from app.options_workstation.config import TREND_BULLISH, TREND_BEARISH, TREND_NEUTRAL
    from app.options_workstation.payoff import payoff_profile, contracts_for_risk
    from app.options_workstation.probability import strategy_probability

    st.markdown("### 🔬 Single Stock Options Analyzer")
    st.caption(
        "Enter one US stock ticker to get a full options research profile: "
        "trend, volatility, chain liquidity, event risk, and ranked strategies to study."
    )

    col1, col2 = st.columns([3, 1])
    with col1:
        ticker_input = st.text_input(
            "US Stock Ticker", placeholder="e.g. AAPL, NVDA, MSFT",
            key="opt_sa_ticker",
        ).strip().upper()
    with col2:
        st.write("")
        st.write("")
        analyze = st.button("▶ Analyze", type="primary", key="opt_sa_run")

    if analyze and ticker_input:
        st.session_state["_opt_sa_trigger"] = True
        st.session_state["_opt_sa_ticker"]  = ticker_input

    if st.session_state.get("_opt_sa_trigger", False):
        st.session_state["_opt_sa_trigger"] = False
        t = st.session_state.get("_opt_sa_ticker", "")
        if t:
            with st.spinner(f"Analyzing options for **{t}**..."):
                try:
                    analysis = analyze_single_stock(t)
                    # Build and save report
                    report_md  = build_analyzer_report(t, analysis)
                    report_txt = build_txt_report(report_md)
                    ranked = analysis.get("ranked_strategies", [])
                    save_analyzer_outputs(t, analysis, pd.DataFrame(), ranked)
                    analysis["report_md"]  = report_md
                    analysis["report_txt"] = report_txt
                    st.session_state["_opt_sa_result"] = analysis
                    st.success(f"Analysis complete for **{t}** — trend: {analysis.get('trend','?')} | IV: {analysis.get('iv_label','?')}")
                except Exception as e:
                    st.error(f"Analysis failed: {e}")
                    st.session_state["_opt_sa_result"] = None

    result = st.session_state.get("_opt_sa_result")

    if result is None:
        st.info(
            "Enter a US stock ticker and click **Analyze** to get:\n"
            "- Stock trend classification\n"
            "- IV environment assessment\n"
            "- Option chain liquidity score\n"
            "- Event risk (earnings)\n"
            "- Top 3 strategy families to study\n"
            "- Strategies to avoid and why\n\n"
            "> **This tool does not give buy or sell signals.**"
        )
        return

    # Result is a flat dict — all fields at top level
    trend      = result.get("trend",      "NEUTRAL")
    iv_label   = result.get("iv_label",   "UNKNOWN")
    avg_iv     = result.get("avg_iv")
    chain_sum  = result.get("chain_summary", {})
    top3       = result.get("top_strategies", [])
    avoid_list = result.get("avoid_strategies", [])
    narrative  = result.get("narrative", {})
    market_ctx = result.get("market_context", {})
    hist       = result.get("hist", pd.DataFrame())

    event_data = {
        "has_upcoming_earnings": result.get("has_upcoming_earnings", False),
        "days_to_earnings":      result.get("days_to_earnings"),
        "earnings_date":         result.get("earnings_date"),
    }

    ticker_disp = result.get("ticker", ticker_input)
    company     = result.get("company_name", ticker_disp)
    price       = result.get("current_price")

    # Mirror flat fields into a data-like dict for reuse in sub-sections
    data = result

    st.markdown(f"**{company}** ({ticker_disp}) · {data.get('sector','')} · Price: **{'${:.2f}'.format(price) if price else 'N/A'}**")

    sa_tabs = st.tabs([
        "📈 Stock & Trend", "📊 Volatility & Chain", "🗓️ Events",
        "🎯 Strategies to Study", "🚫 Strategies to Avoid", "📥 Export",
    ])

    # ── Tab 0: Stock & Trend ─────────────────────────────────────────────
    with sa_tabs[0]:
        trend_colors = {TREND_BULLISH: "#00e676", TREND_BEARISH: "#ff5252",
                        TREND_NEUTRAL: "#ffab40", "RANGE_BOUND": "#40c4ff", "EXTENDED": "#ff9100"}
        tcolor = trend_colors.get(trend, "#aaaaaa")

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Price", f"${price:.2f}" if price else "N/A")
        c2.markdown(f"**Trend**<br><span style='color:{tcolor};font-weight:bold;font-size:1.1em'>{trend}</span>", unsafe_allow_html=True)
        c3.metric("RSI 14", f"{data.get('rsi_14', 0):.1f}" if data.get('rsi_14') else "N/A")
        c4.metric("ATR %", f"{result.get('atr_pct', 0):.2f}%" if result.get('atr_pct') else "N/A")
        c5.metric("Market Cap", f"${data.get('market_cap', 0)/1e9:.1f}B" if data.get('market_cap') else "N/A")

        # Price chart with MAs
        if not hist.empty and "Close" in hist.columns:
            closes = hist["Close"]; dates = hist.index
            fig = px.line(hist.reset_index(), x="Date", y="Close",
                          title=f"{ticker_disp} — 1Y Price + Moving Averages")
            if len(closes) >= 20:
                fig.add_scatter(x=dates, y=closes.rolling(20).mean(), name="SMA20",
                                line=dict(color="#ffab40", width=1.2))
            if len(closes) >= 50:
                fig.add_scatter(x=dates, y=closes.rolling(50).mean(), name="SMA50",
                                line=dict(color="#40c4ff", width=1.5))
            if len(closes) >= 200:
                fig.add_scatter(x=dates, y=closes.rolling(200).mean(), name="SMA200",
                                line=dict(color="#ff5252", width=1.5))
            st.plotly_chart(fig, use_container_width=True, key="opt_sa_price")

        trend_narr = narrative.get("trend_summary", "")
        if trend_narr:
            st.markdown(f"**Trend analysis:** {trend_narr}")

        trend_rows = [
            ("SMA 20", f"${data.get('sma_20',0):.2f}" if data.get('sma_20') else "N/A"),
            ("SMA 50", f"${data.get('sma_50',0):.2f}" if data.get('sma_50') else "N/A"),
            ("SMA 200", f"${data.get('sma_200',0):.2f}" if data.get('sma_200') else "N/A"),
            ("vs SMA50", f"{data.get('pct_vs_sma50',0):+.1f}%" if data.get('pct_vs_sma50') is not None else "N/A"),
            ("vs SMA200", f"{data.get('pct_vs_sma200',0):+.1f}%" if data.get('pct_vs_sma200') is not None else "N/A"),
            ("5D Return", f"{data.get('return_5d_pct',0):+.1f}%" if data.get('return_5d_pct') is not None else "N/A"),
            ("20D Return", f"{data.get('return_20d_pct',0):+.1f}%" if data.get('return_20d_pct') is not None else "N/A"),
            ("60D Return", f"{data.get('return_60d_pct',0):+.1f}%" if data.get('return_60d_pct') is not None else "N/A"),
        ]
        st.dataframe(pd.DataFrame(trend_rows, columns=["Metric", "Value"]),
                     use_container_width=True, hide_index=True)

    # ── Tab 1: Volatility & Chain ────────────────────────────────────────
    with sa_tabs[1]:
        iv_colors = {"HIGH (>50%)": "#ff5252", "NORMAL (25-50%)": "#ffab40",
                     "LOW (<25%)": "#00e676", "UNKNOWN": "#aaaaaa"}
        iv_col = iv_colors.get(iv_label, "#aaaaaa")

        c1, c2, c3, c4 = st.columns(4)
        c1.markdown(f"**IV Level**<br><span style='color:{iv_col};font-weight:bold'>{iv_label}</span>", unsafe_allow_html=True)
        c2.metric("Avg IV", f"{avg_iv:.1%}" if avg_iv else "N/A")
        c3.metric("Liquidity Score", f"{chain_sum.get('liquidity_score', 0):.0f}/100")
        c4.metric("Avg Spread %", f"{chain_sum.get('avg_spread_pct', 0):.1f}%")

        # Expected move
        exp_move = result.get("expected_move")
        if exp_move:
            st.info(f"📏 **Expected Move (options-implied):** {exp_move}")
        else:
            st.caption("Expected move not available — insufficient IV or DTE data.")

        # IV Rank placeholder
        st.caption(
            "**IV Rank / IV Percentile:** Not available from free data source. "
            "Consider upgrading to Polygon.io or Tradier for historical IV data."
        )
        st.caption(
            "**Greeks (Delta, Theta, Vega, Gamma):** Not reliably available from yfinance. "
            "Upgrade to a paid data source for real-time Greeks."
        )

        iv_env = narrative.get("volatility_summary", "")
        if iv_env:
            st.markdown(f"**IV environment:** {iv_env}")

        term_structure = result.get("iv_term_structure", [])
        if term_structure:
            st.subheader("Volatility by expiry")
            term_df = pd.DataFrame(term_structure)
            term_fig = px.line(term_df, x="dte", y="avg_iv", markers=True, title="Average Implied Volatility by Days to Expiry")
            term_fig.update_yaxes(tickformat=".0%", title="Average implied volatility")
            term_fig.update_xaxes(title="Days to expiry")
            term_fig.update_layout(height=260)
            st.plotly_chart(term_fig, use_container_width=True, key="opt_sa_iv_term")
            first_iv = term_df.iloc[0]["avg_iv"]
            last_iv = term_df.iloc[-1]["avg_iv"]
            if last_iv > first_iv * 1.1:
                st.caption("**Plain English:** longer-dated options have noticeably higher IV. Compare expiries carefully; a calendar spread may be worth studying only after checking the complete net quote.")
            elif first_iv > last_iv * 1.1:
                st.caption("**Plain English:** near-term options are carrying relatively higher IV, often because of a nearby event. Be alert for IV crush after the event.")
            else:
                st.caption("**Plain English:** IV is fairly similar across expiries. There is no large timing difference in option pricing from this simple view.")

        # Market context
        st.divider()
        st.subheader("Market Context")
        vix = market_ctx.get("vix_level")
        regime = market_ctx.get("market_regime", "—")
        regime_colors = {"RISK_ON": "#00e676", "NEUTRAL": "#ffab40",
                         "RISK_OFF": "#ff9100", "STRESSED": "#ff5252"}
        rc = regime_colors.get(regime, "#aaaaaa")
        mc1, mc2, mc3 = st.columns(3)
        mc1.metric("VIX", f"{vix:.1f}" if vix else "N/A")
        mc2.metric("VIX Label", market_ctx.get("vix_label", "—"))
        mc3.markdown(f"**Market Regime**<br><span style='color:{rc};font-weight:bold'>{regime}</span>", unsafe_allow_html=True)
        market_note = market_ctx.get("market_note", "")
        if market_note:
            st.markdown(f"*{market_note}*")
        opt_note = result.get("iv_env_note", "")
        if opt_note:
            st.info(opt_note)

        # Chain summary
        st.divider()
        st.subheader("Option Chain Summary")
        chain_rows = [
            ("Contracts found (filtered)", chain_sum.get("total_contracts", 0)),
            ("Avg option volume",          f"{chain_sum.get('avg_volume', 0):.0f}"),
            ("Avg open interest",          f"{chain_sum.get('avg_oi', 0):.0f}"),
            ("Avg bid-ask spread",         f"{chain_sum.get('avg_spread_pct', 0):.1f}%"),
            ("% contracts liquid (spread ≤5%)", f"{chain_sum.get('pct_liquid', 0):.0f}%"),
            ("Best DTE window",            chain_sum.get("best_dte", "N/A")),
            ("Liquidity score",            f"{chain_sum.get('liquidity_score', 0):.0f}/100"),
        ]
        st.dataframe(pd.DataFrame(chain_rows, columns=["Metric", "Value"]),
                     use_container_width=True, hide_index=True)
        liq_narr = narrative.get("liquidity_summary", "")
        if liq_narr:
            st.markdown(liq_narr)

        st.divider()
        st.subheader("Highest-Scoring Executable Setup")
        executable_setups = [
            setup for setup in result.get("contract_setups", [])
            if setup.get("available") and setup.get("entry_score") is not None
        ]
        if not executable_setups:
            st.warning("No complete setup has a sufficiently tight combined quote right now. Review the strategy tab or wait for fresher quotes.")
        else:
            best_setup = max(executable_setups, key=lambda setup: setup["entry_score"])
            legs_text = " · ".join(
                f"{leg['action']} ${float(leg['strike']):.2f} ({leg.get('expiry', 'N/A')})"
                for leg in best_setup.get("legs", []) if leg and leg.get("strike") is not None
            )
            hs1, hs2, hs3 = st.columns(3)
            hs1.metric("Entry Score", f"{best_setup['entry_score']:.0f}/100")
            hs2.metric("Strategy", best_setup["strategy_name"])
            hs3.metric("Order Type", f"Net {best_setup['price_type'].title()}")
            st.markdown(f"**Direction and legs:** {legs_text}")
            if best_setup["price_type"] == "CREDIT":
                st.success(
                    f"**Suggested net-credit range:** **${best_setup['entry_limit']:.2f}–${best_setup['entry_start']:.2f}**. "
                    "Start at the higher credit and do not accept below the lower credit."
                )
            else:
                st.success(
                    f"**Suggested net-debit range:** **${best_setup['entry_start']:.2f}–${best_setup['entry_limit']:.2f}**. "
                    "Start at the lower debit and do not pay above the upper debit."
                )
            st.caption("Entry score = strategy fit (65%) + quoted net-price quality (25%) + option-chain liquidity (10%). Submit all legs as one order.")

        st.divider()
        st.subheader("ATM Quote Reference")
        st.caption(
            "This is an execution guide from the latest available bid/ask quote, not a price forecast or trade recommendation. "
            "Use limit orders and verify the quote in your broker before placing any order."
        )

        def render_entry_guide(label, contract, guide):
            if not contract:
                st.info(f"{label}: no qualifying near-the-money contract was found.")
                return

            strike = contract.get("strike")
            expiry = contract.get("expiry", "N/A")
            dte = contract.get("dte", "N/A")
            title = f"{label} ${strike:.2f}" if isinstance(strike, (int, float)) else label
            st.markdown(f"**{title}** · expires {expiry} · {dte} DTE")
            if not guide or not guide.get("available"):
                message = guide.get("message", "quote unavailable") if guide else "quote unavailable"
                st.warning(f"No price guide: {message}")
                return

            q1, q2, q3 = st.columns(3)
            q1.metric("Bid", f"${guide['bid']:.2f}")
            q2.metric("Ask", f"${guide['ask']:.2f}")
            q3.metric("Spread", f"{guide['spread_pct']:.1f}%")
            if guide["status"] == "TIGHT":
                st.success(
                    f"**Preferred initial limit:** buy at **${guide['buy_start']:.2f}** (do not pay above **${guide['buy_ceiling']:.2f}**). "
                    f"For a sell-to-open order, start at **${guide['sell_start']:.2f}** credit (do not accept below **${guide['sell_floor']:.2f}**)."
                )
            elif guide["status"] == "WORKABLE_RANGE":
                st.info(
                    f"**Buying range:** **${guide['buy_start']:.2f}–${guide['buy_ceiling']:.2f}**. "
                    f"**Selling-credit range:** **${guide['sell_start']:.2f}–${guide['sell_floor']:.2f}**."
                )
            else:
                st.warning(guide["message"])

        g1, g2 = st.columns(2)
        with g1:
            render_entry_guide("ATM Call", result.get("atm_call"), result.get("atm_call_entry_guide"))
        with g2:
            render_entry_guide("ATM Put", result.get("atm_put"), result.get("atm_put_entry_guide"))

    # ── Tab 2: Events ────────────────────────────────────────────────────
    with sa_tabs[2]:
        st.subheader("Event Risk")
        st.caption("📅 Earnings dates are approximate — always verify with the company's investor relations page.")
        has_earn = event_data.get("has_upcoming_earnings", False)
        days     = event_data.get("days_to_earnings")
        earn_dt  = event_data.get("earnings_date", "Unknown")

        ec1, ec2, ec3 = st.columns(3)
        ec1.metric("Upcoming Earnings", "Yes" if has_earn else "No")
        ec2.metric("Earnings Date", str(earn_dt) if earn_dt else "N/A")
        ec3.metric("Days Away", str(int(days)) if days is not None else "N/A")

        if has_earn and days is not None:
            if days <= 7:
                st.error(
                    f"⚡ **Earnings in {int(days)} day(s).** Option premiums are likely elevated (IV inflation). "
                    "After earnings, IV typically collapses sharply — this is called **IV crush**. "
                    "Buying options before earnings can be expensive. Selling spreads collects the elevated premium, "
                    "but carries gap risk. Beginners should generally **avoid** initiating new positions in the week before earnings."
                )
            elif days <= 21:
                st.warning(
                    f"**Earnings in {int(days)} days.** The market is starting to price in uncertainty. "
                    "This is the event window — strategies should account for potential IV crush after the announcement."
                )
            else:
                st.info(f"Earnings in {int(days)} days — no immediate event pressure.")
        else:
            st.success("No upcoming earnings detected in the near term. Reduced event risk for standard strategies.")

        ev_narr = narrative.get("event_summary", "")
        if ev_narr:
            st.markdown(ev_narr)

    # ── Tab 3: Strategies to Study ───────────────────────────────────────
    with sa_tabs[3]:
        st.subheader("Top Strategies to Study")
        st.caption(
            "These are research suggestions based on the stock's current conditions. "
            "**Not trade signals.** Always paper-trade or simulate before using real capital."
        )

        if not top3:
            st.info("Not enough option liquidity or data to rank strategies. Try a more liquid stock.")
        else:
            # Score bar chart
            all_ranked = result.get("ranked_strategies", [])
            contract_setups = {
                setup.get("strategy_name"): setup
                for setup in result.get("contract_setups", [])
            }
            if all_ranked:
                chart_df = pd.DataFrame([
                    {"Strategy": s["strategy_name"], "Score": s["total_strategy_score"],
                     "Avoid": s.get("should_avoid", False)}
                    for s in all_ranked
                ]).sort_values("Score", ascending=True)
                fig = px.bar(chart_df, x="Score", y="Strategy", orientation="h",
                             title="Strategy Suitability Scores",
                             color="Avoid",
                             color_discrete_map={True: "#ff5252", False: "#00e676"})
                fig.update_layout(height=380, showlegend=True)
                st.plotly_chart(fig, use_container_width=True, key="opt_sa_strat_bar")

            comparison_rows = []
            for setup in contract_setups.values():
                if not setup.get("available"):
                    continue
                probability = strategy_probability(setup.get("legs", []), float(price or 0), avg_iv)
                comparison_rows.append({
                    "Strategy": setup.get("strategy_name"),
                    "Direction": setup.get("action"),
                    "Order": f"Net {setup.get('price_type', 'N/A').title()}",
                    "Entry range": f"${setup.get('entry_start', 0):.2f}–${setup.get('entry_limit', 0):.2f}",
                    "Entry score": setup.get("entry_score"),
                    "Expiry condition probability": f"{probability.get('probability', 0):.0f}%" if probability.get("available") else "N/A",
                })
            if comparison_rows:
                st.subheader("Compare the available strategies")
                st.caption("Compare structure, direction, net entry range, and estimated expiry condition. Open a strategy below for payoff, break-even, and risk details.")
                st.dataframe(pd.DataFrame(comparison_rows), use_container_width=True, hide_index=True)

            for i, strat in enumerate(top3, 1):
                sname   = strat.get("strategy_name", "?")
                score   = strat.get("total_strategy_score", 0)
                dir_fit = strat.get("direction_fit", 0)
                vol_fit = strat.get("volatility_fit", 0)
                beg_fit = strat.get("beginner_suitability_score", 0)
                exp     = explain_strategy(sname)

                with st.expander(f"#{i} — **{sname}** (score: {score:.0f})", expanded=(i == 1)):
                    sc1, sc2, sc3 = st.columns(3)
                    sc1.metric("Direction Fit",  f"{dir_fit:.0f}/100")
                    sc2.metric("Volatility Fit", f"{vol_fit:.0f}/100")
                    sc3.metric("Beginner Score", f"{beg_fit:.0f}/100")
                    st.caption("Entry score combines strategy fit (65%), bid–ask quality (25%), and chain liquidity (10%).")
                    with st.expander("Why this strategy scored this way", expanded=False):
                        score_breakdown = pd.DataFrame([
                            ("Direction fit", strat.get("direction_fit", 0), "Does the strategy match the detected price trend?"),
                            ("Volatility fit", strat.get("volatility_fit", 0), "Is IV favourable for buying or selling premium?"),
                            ("Liquidity fit", strat.get("liquidity_fit", 0), "Can the option chain support entry and exit?"),
                            ("Event fit", strat.get("event_fit", 0), "Does earnings timing suit this strategy?"),
                            ("Time-decay fit", strat.get("theta_fit", 0), "Does theta help or hurt this strategy?"),
                            ("Risk fit", strat.get("risk_fit", 0), "Is the risk structure defined and appropriate?"),
                        ], columns=["Factor", "Score", "Meaning"])
                        st.dataframe(score_breakdown, use_container_width=True, hide_index=True)

                    setup = contract_setups.get(sname)
                    if setup:
                        action = setup.get("action", "MULTI-LEG")
                        entry_score = setup.get("entry_score")
                        if setup.get("available") and entry_score is not None:
                            legs_text = " · ".join(
                                f"{leg['action']} ${float(leg['strike']):.2f} ({leg.get('expiry', 'N/A')})"
                                for leg in setup.get("legs", []) if leg and leg.get("strike") is not None
                            )
                            st.markdown(
                                f"**Contract direction:** `{action}` · {legs_text} · "
                                f"**Entry score: {float(entry_score):.0f}/100**"
                            )
                            st.caption("Contract selection favours liquid contracts near the strategy's target strike and around 30 DTE; it is not automatically ATM.")
                            if setup.get("price_type") == "CREDIT":
                                st.info(
                                    f"**Net-credit range:** ${float(setup['entry_limit']):.2f}–${float(setup['entry_start']):.2f}. "
                                    "Start at the higher credit; do not accept below the lower credit."
                                )
                            else:
                                st.info(
                                    f"**Net-debit range:** ${float(setup['entry_start']):.2f}–${float(setup['entry_limit']):.2f}. "
                                    "Start at the lower debit; do not pay above the upper debit."
                                )

                            profile = payoff_profile(setup.get("legs", []), float(price or 0))
                            if profile.get("available"):
                                p1, p2, p3 = st.columns(3)
                                p1.metric("Max Profit at Expiry", f"${profile['max_profit']:,.0f}" if profile["max_profit"] is not None else "Uncapped")
                                p2.metric("Max Loss at Expiry", f"${profile['max_loss']:,.0f}" if profile["max_loss"] is not None else "Not bounded")
                                be = ", ".join(f"${value:.2f}" for value in profile["break_evens"]) or "None in range"
                                p3.metric("Break-even(s)", be)
                                payoff_fig = go.Figure()
                                payoff_fig.add_scatter(x=profile["stock_prices"], y=profile["pnl"], mode="lines", name="P&L at expiry", line=dict(color="#40c4ff", width=3))
                                payoff_fig.add_hline(y=0, line_color="#888", line_width=1)
                                payoff_fig.add_vline(x=float(price), line_color="#ffab40", line_dash="dash", annotation_text="Current stock price")
                                payoff_fig.update_layout(title="Illustrative P&L at Expiry (1 contract)", xaxis_title="Stock price at expiry", yaxis_title="Profit / loss ($)", height=280, margin=dict(l=10, r=10, t=45, b=10))
                                st.plotly_chart(payoff_fig, use_container_width=True, key=f"opt_payoff_{ticker_disp}_{i}")
                                probability = strategy_probability(setup.get("legs", []), float(price or 0), avg_iv)
                                if probability.get("available"):
                                    st.metric("Approx. probability of expiry condition", f"{probability['probability']:.0f}%", help="A simplified estimate from current implied volatility. It is not probability of profit and cannot predict earnings gaps or future IV changes.")
                                    st.caption(f"This estimates the chance that the **{probability['condition']}** in {probability['dte']} days, based on today’s implied volatility.")
                                risk_budget = st.number_input("Maximum amount you are comfortable losing ($)", min_value=0.0, value=200.0, step=50.0, key=f"opt_risk_{ticker_disp}_{i}")
                                contracts = contracts_for_risk(profile.get("max_loss"), risk_budget)
                                if contracts is not None:
                                    st.caption(f"At this risk budget, the maximum is **{contracts} contract(s)** based on the estimated maximum loss. {profile['message']}")
                                with st.expander("How to monitor this setup after entry", expanded=False):
                                    if setup.get("price_type") == "CREDIT":
                                        st.markdown("- Review the position if the stock moves toward the short strike or an earnings event approaches.\n- Avoid treating collected credit as risk-free: the defined maximum loss is still possible.\n- Compare the remaining credit with the remaining risk before deciding whether to hold, close, or adjust.")
                                    else:
                                        st.markdown("- Review the position if the stock thesis weakens, the price breaks technical support, or time decay becomes material.\n- Long-premium and debit positions need movement; a correct direction but slow move can still lose value.\n- Re-check implied volatility and time to expiry before considering any adjustment.")
                                    st.caption("Educational guidance only. Do not use this as automated trade-management instruction.")
                        else:
                            st.warning(f"**Contract direction:** {action}. {setup.get('message', 'No price guide available.')}")
                        st.caption(setup.get("message", ""))

                    st.markdown(f"**What it is:** {exp.get('what_it_is', '—')}")
                    st.markdown(f"**When to study it:** {exp.get('when_to_study', '—')}")
                    st.markdown(f"**Max risk:** {exp.get('max_risk', '—')}")
                    st.info(f"💡 **Beginner note:** {exp.get('beginner_note', '—')}")

        strat_narr = narrative.get("strategy_recommendation", "")
        if strat_narr:
            st.divider()
            st.markdown(f"**Overall recommendation:** {strat_narr}")

    # ── Tab 4: Strategies to Avoid ───────────────────────────────────────
    with sa_tabs[4]:
        st.subheader("Strategies to Avoid")
        st.caption("Based on current conditions — this may change as the stock, IV, or event timing changes.")

        if not avoid_list:
            st.success("No specific strategies flagged for avoidance given current conditions.")
        else:
            for strat in avoid_list:
                sname  = strat.get("strategy_name", "?")
                reason = strat.get("avoid_reason", "Conditions not suitable.")
                st.warning(f"**{sname}** — {reason}")

        avoid_narr = narrative.get("avoid_summary", "")
        if avoid_narr:
            st.markdown(avoid_narr)

        st.divider()
        st.markdown(
            "**General guidance for beginners:**\n"
            "- Avoid strategies where the max loss is undefined (naked calls/puts)\n"
            "- Avoid long premium (buying calls/puts) when IV is very high — you overpay\n"
            "- Avoid short premium strategies right before earnings if you don't understand gap risk\n"
            "- If the bid-ask spread is more than 5%, the cost of trading is very high\n"
            "- If open interest is below 100, exiting the trade may be very difficult"
        )

    # ── Tab 5: Export ────────────────────────────────────────────────────
    with sa_tabs[5]:
        overall = narrative.get("overall_summary", "")
        if overall:
            st.markdown(f"**Overall research summary:** {overall}")

        report_md  = result.get("report_md",  "")
        report_txt = result.get("report_txt", "")
        # chain_df not stored in result — create a summary CSV from chain_summary instead
        chain_summary_data = result.get("chain_summary", {})
        chain_df = pd.DataFrame([chain_summary_data]) if chain_summary_data else pd.DataFrame()

        c1, c2, c3 = st.columns(3)
        with c1:
            if report_md:
                st.download_button("⬇️ Markdown Report", report_md,
                                   f"{ticker_disp}_options_analysis.md",
                                   "text/markdown", key="opt_sa_dl_md")
        with c2:
            if report_txt:
                st.download_button("⬇️ TXT Report", report_txt,
                                   f"{ticker_disp}_options_analysis.txt",
                                   "text/plain", key="opt_sa_dl_txt")
        with c3:
            if not chain_df.empty:
                csv = chain_df.to_csv(index=False).encode("utf-8")
                st.download_button("⬇️ Option Chain CSV", csv,
                                   f"{ticker_disp}_option_chain.csv",
                                   "text/csv", key="opt_sa_dl_chain")

        if report_md:
            with st.expander("Preview full report", expanded=False):
                st.markdown(report_md)
