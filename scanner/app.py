import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))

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

st.set_page_config(page_title="FinVision Scanner", page_icon="📊", layout="wide")

st.markdown("""
<style>
.metric-card { background: #1e1e2e; border-radius: 8px; padding: 12px 16px; margin-bottom: 8px; }
.signal-A { color: #00e676; font-weight: bold; }
.signal-B { color: #40c4ff; font-weight: bold; }
.signal-C { color: #ffab40; font-weight: bold; }
.signal-D { color: #ff5252; font-weight: bold; }
</style>
""", unsafe_allow_html=True)


def load_watchlist() -> list:
    """Return user watchlist symbols, or empty list if file is missing/empty."""
    wl_path = os.path.join(os.path.dirname(__file__), "watchlist.txt")
    if not os.path.exists(wl_path):
        return []
    symbols = [line.strip().upper() for line in open(wl_path) if line.strip() and not line.startswith("#")]
    return symbols


def get_scan_list(scanner_type: str) -> tuple:
    """
    Returns (symbols, source_label).
    Uses watchlist.txt if it has content, otherwise falls back to market universe.
    """
    wl = load_watchlist()
    if wl:
        return wl, f"watchlist ({len(wl)} symbols)"
    universe = get_universe(scanner_type)
    return universe, f"market universe ({len(universe)} symbols)"


def save_watchlist(symbols: list):
    wl_path = os.path.join(os.path.dirname(__file__), "watchlist.txt")
    with open(wl_path, "w") as f:
        for s in symbols:
            f.write(s.strip().upper() + "\n")


def _signal_color(sig):
    colors = {"A": "#00e676", "B": "#40c4ff", "C": "#ffab40", "D": "#ff5252"}
    return colors.get(str(sig).strip(), "#aaaaaa")


def _run_scan_with_progress(scanner_fn, watchlist, mode, label):
    progress_bar = st.progress(0, text=f"Starting {label} scan...")
    status_text = st.empty()

    def cb(i, total, sym):
        pct = int((i / total) * 100)
        progress_bar.progress(pct, text=f"Scanning {sym} ({i+1}/{total})")
        status_text.text(f"Processing: {sym}")

    with st.spinner(f"Running {label} scan on {len(watchlist)} symbols..."):
        df = scanner_fn(watchlist, mode, progress_cb=cb)

    progress_bar.progress(100, text="Scan complete.")
    status_text.empty()
    return df


def _overview_tab(df: pd.DataFrame, score_col: str = "total_score", bucket_col: str = "setup_bucket", tab_key: str = "default"):
    if df.empty:
        st.info("No results. Run a scan to populate this tab.")
        return

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Symbols Scanned", len(df))
    c2.metric("Avg Score", f"{df[score_col].mean():.1f}" if score_col in df else "—")
    if "signal_quality" in df.columns:
        top = df[df["signal_quality"] == "A"]
        c3.metric("Signal A Count", len(top))
    if bucket_col in df.columns:
        c4.metric("Unique Buckets", df[bucket_col].nunique())

    col_left, col_right = st.columns(2)
    with col_left:
        if "signal_quality" in df.columns:
            counts = df["signal_quality"].value_counts().reset_index()
            counts.columns = ["Signal", "Count"]
            fig = px.pie(counts, names="Signal", values="Count", title="Signal Quality Distribution",
                         color="Signal", color_discrete_map={"A": "#00e676", "B": "#40c4ff", "C": "#ffab40", "D": "#ff5252"})
            st.plotly_chart(fig, use_container_width=True, key=f"overview_pie_{tab_key}")

    with col_right:
        if bucket_col in df.columns and score_col in df.columns:
            bucket_avg = df.groupby(bucket_col)[score_col].mean().reset_index()
            bucket_avg.columns = ["Bucket", "Avg Score"]
            fig2 = px.bar(bucket_avg.sort_values("Avg Score", ascending=False),
                          x="Bucket", y="Avg Score", title="Avg Score by Bucket",
                          color="Avg Score", color_continuous_scale="Teal")
            fig2.update_xaxes(tickangle=30)
            st.plotly_chart(fig2, use_container_width=True, key=f"overview_bar_{tab_key}")


def _signal_explorer_tab(df: pd.DataFrame, score_col: str = "total_score", bucket_col: str = "setup_bucket", tab_key: str = "default"):
    if df.empty:
        st.info("No results yet.")
        return

    filters = st.columns(3)
    with filters[0]:
        if "signal_quality" in df.columns:
            sigs = ["All"] + sorted(df["signal_quality"].dropna().unique().tolist())
            sel_sig = st.selectbox("Signal Quality", sigs, key=f"sig_{tab_key}")
        else:
            sel_sig = "All"
    with filters[1]:
        if bucket_col in df.columns:
            buckets = ["All"] + sorted(df[bucket_col].dropna().unique().tolist())
            sel_bucket = st.selectbox("Bucket", buckets, key=f"bkt_{tab_key}")
        else:
            sel_bucket = "All"
    with filters[2]:
        min_score = st.slider("Min Score", 0, 100, 0, key=f"minscore_{tab_key}")

    fdf = df.copy()
    if sel_sig != "All" and "signal_quality" in fdf.columns:
        fdf = fdf[fdf["signal_quality"] == sel_sig]
    if sel_bucket != "All" and bucket_col in fdf.columns:
        fdf = fdf[fdf[bucket_col] == sel_bucket]
    if score_col in fdf.columns:
        fdf = fdf[fdf[score_col] >= min_score]

    st.caption(f"{len(fdf)} symbols match filters")

    display_cols = ["symbol", score_col]
    for c in ["signal_quality", bucket_col, "current_price", "daily_return_pct"]:
        if c in fdf.columns:
            display_cols.append(c)

    st.dataframe(fdf[display_cols].reset_index(drop=True), use_container_width=True)

    if score_col in fdf.columns and len(fdf) > 1:
        fig = px.histogram(fdf, x=score_col, nbins=20, title="Score Distribution",
                           color_discrete_sequence=["#40c4ff"])
        st.plotly_chart(fig, use_container_width=True, key=f"explorer_hist_{tab_key}")


def _top_setups_tab(df: pd.DataFrame, score_col: str = "total_score", bucket_col: str = "setup_bucket",
                    hint_col: str = "strategy_hint", thesis_col: str = "thesis", tab_key: str = "default"):
    if df.empty:
        st.info("No results yet.")
        return

    top_n = st.slider("Show top N", 5, min(50, len(df)), min(10, len(df)), key=f"topn_{tab_key}")
    top = df.head(top_n)

    for _, row in top.iterrows():
        score = row.get(score_col, 0)
        sig = row.get("signal_quality", "—")
        bucket = row.get(bucket_col, "—")
        hint = row.get(hint_col, "")
        thesis = row.get(thesis_col, "")
        price = row.get("current_price", 0)
        sig_color = _signal_color(sig)

        with st.expander(f"**{row['symbol']}** — Score: {score} | Signal: {sig} | {bucket}", expanded=False):
            cols = st.columns(3)
            cols[0].markdown(f"**Price:** ${price:.2f}" if price else "**Price:** —")
            cols[1].markdown(f"**Signal:** <span style='color:{sig_color}'>{sig}</span>", unsafe_allow_html=True)
            cols[2].markdown(f"**Score:** {score}")
            if hint:
                st.markdown(f"**Strategy:** {hint}")
            if thesis:
                st.markdown(f"**Thesis:** {thesis}")

            detail_cols = []
            for c in ["investment_note", "trade_note", "caution_note", "investment_bucket"]:
                if c in row and row[c]:
                    detail_cols.append((c.replace("_", " ").title(), row[c]))
            for label, val in detail_cols:
                st.markdown(f"**{label}:** {val}")


def _events_tab(df: pd.DataFrame):
    if df.empty:
        st.info("No results yet.")
        return

    if "has_upcoming_earnings" not in df.columns:
        st.info("No event data available.")
        return

    ev_df = df[df["has_upcoming_earnings"] == True].copy()
    if ev_df.empty:
        st.success("No upcoming earnings in current watchlist results.")
        return

    st.warning(f"{len(ev_df)} symbols have upcoming earnings.")
    display = ["symbol", "current_price", "days_to_earnings", "earnings_date_str", "total_score", "signal_quality"]
    display = [c for c in display if c in ev_df.columns]
    st.dataframe(ev_df[display].reset_index(drop=True), use_container_width=True)


def _bucket_color(bucket: str) -> str:
    return {"HIGH_IV_SELL": "#ff5252", "LOW_IV_BUY": "#00e676", "NEUTRAL": "#aaaaaa"}.get(bucket, "#aaaaaa")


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


_SWING_BUCKET_COLOR = {
    "BREAKOUT": "#00e676", "PULLBACK": "#40c4ff",
    "TREND_CONTINUATION": "#b388ff", "MOMENTUM": "#ffab40",
    "REVERSAL_WATCH": "#ff5252", "EVENT_DRIVEN": "#fff176",
}


def _sw_overview(df: pd.DataFrame):
    if df.empty:
        st.info("No results. Run a scan to populate this tab.")
        return

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Total Signals", len(df))
    c2.metric("A-Rated", len(df[df["signal_quality"] == "A"]) if "signal_quality" in df.columns else "—")
    c3.metric("Avg Score", f"{df['total_score'].mean():.1f}" if "total_score" in df.columns else "—")
    for bucket, col, label in [
        ("BREAKOUT", c4, "Breakout"),
        ("MOMENTUM", c5, "Momentum"),
        ("PULLBACK", c6, "Pullback"),
    ]:
        col.metric(label, len(df[df["setup_bucket"] == bucket]) if "setup_bucket" in df.columns else "—")

    col1, col2 = st.columns(2)
    with col1:
        if "setup_bucket" in df.columns:
            bc = df["setup_bucket"].value_counts().reset_index()
            bc.columns = ["Bucket", "Count"]
            fig = px.bar(bc.sort_values("Count", ascending=True), x="Count", y="Bucket",
                         orientation="h", title="Setup Bucket Distribution",
                         color="Bucket", color_discrete_map=_SWING_BUCKET_COLOR)
            st.plotly_chart(fig, use_container_width=True, key="sw_overview_bucket")

    with col2:
        if "signal_quality" in df.columns:
            qc = df["signal_quality"].value_counts().reset_index()
            qc.columns = ["Quality", "Count"]
            fig2 = px.pie(qc, names="Quality", values="Count", title="Signal Quality",
                          color="Quality",
                          color_discrete_map={"A": "#00e676", "B": "#40c4ff", "C": "#ffab40", "D": "#ff5252"})
            st.plotly_chart(fig2, use_container_width=True, key="sw_overview_quality")

    col3, col4 = st.columns(2)
    with col3:
        if "rsi_14" in df.columns and "total_score" in df.columns:
            fig3 = px.scatter(df, x="rsi_14", y="total_score",
                              color="setup_bucket" if "setup_bucket" in df.columns else None,
                              hover_data=["symbol"] if "symbol" in df.columns else None,
                              title="RSI vs Total Score",
                              color_discrete_map=_SWING_BUCKET_COLOR)
            fig3.add_vline(x=70, line_dash="dash", line_color="red", opacity=0.4)
            fig3.add_vline(x=30, line_dash="dash", line_color="green", opacity=0.4)
            st.plotly_chart(fig3, use_container_width=True, key="sw_overview_rsi_score")

    with col4:
        if "volume_ratio" in df.columns and "return_20d_pct" in df.columns:
            fig4 = px.scatter(df, x="volume_ratio", y="return_20d_pct",
                              color="setup_bucket" if "setup_bucket" in df.columns else None,
                              hover_data=["symbol"] if "symbol" in df.columns else None,
                              title="Volume Ratio vs 20D Return %",
                              color_discrete_map=_SWING_BUCKET_COLOR)
            fig4.add_vline(x=1.5, line_dash="dash", line_color="yellow", opacity=0.4)
            st.plotly_chart(fig4, use_container_width=True, key="sw_overview_vol_ret")

    if "total_score" in df.columns:
        fig5 = px.histogram(df, x="total_score", nbins=20, title="Score Distribution",
                            color_discrete_sequence=["#40c4ff"])
        st.plotly_chart(fig5, use_container_width=True, key="sw_overview_hist")

    st.subheader("Top Focus Names")
    focus_cols = ["symbol", "setup_bucket", "signal_quality", "total_score",
                  "latest_close", "daily_return_pct", "return_20d_pct",
                  "volume_ratio", "rsi_14", "strategy_hint"]
    show = [c for c in focus_cols if c in df.columns]
    st.dataframe(df[show].head(15).reset_index(drop=True), use_container_width=True)


def _sw_explorer(df: pd.DataFrame):
    if df.empty:
        st.info("No results yet.")
        return

    sel_sym     = st.session_state.get("sw_sym",       "All")
    sel_bucket  = st.session_state.get("sw_bucket",    "All")
    sel_quality = st.session_state.get("sw_quality",   "All")
    sel_event   = st.session_state.get("sw_event_tag", "All")
    sel_regime  = st.session_state.get("sw_regime",    "All")
    min_score   = st.session_state.get("sw_min_score", 0)
    min_vr      = st.session_state.get("sw_min_vr",    0.0)
    rsi_range   = st.session_state.get("sw_rsi",       (0, 100))
    sma50_range = st.session_state.get("sw_sma50",     (-50, 100))
    sma200_range= st.session_state.get("sw_sma200",    (-50, 150))
    sort_by     = st.session_state.get("sw_sort",      "total_score")

    fdf = df.copy()
    if sel_sym != "All" and "symbol" in fdf.columns:
        fdf = fdf[fdf["symbol"] == sel_sym]
    if sel_bucket != "All" and "setup_bucket" in fdf.columns:
        fdf = fdf[fdf["setup_bucket"] == sel_bucket]
    if sel_quality != "All" and "signal_quality" in fdf.columns:
        fdf = fdf[fdf["signal_quality"] == sel_quality]
    if sel_event != "All" and "event_tag" in fdf.columns:
        fdf = fdf[fdf["event_tag"] == sel_event]
    if sel_regime != "All" and "signal_regime" in fdf.columns:
        fdf = fdf[fdf["signal_regime"] == sel_regime]
    if "total_score" in fdf.columns:
        fdf = fdf[fdf["total_score"] >= min_score]
    if "volume_ratio" in fdf.columns:
        fdf = fdf[fdf["volume_ratio"] >= min_vr]
    if "rsi_14" in fdf.columns:
        fdf = fdf[(fdf["rsi_14"] >= rsi_range[0]) & (fdf["rsi_14"] <= rsi_range[1])]
    if "pct_vs_sma50" in fdf.columns:
        fdf = fdf[(fdf["pct_vs_sma50"] >= sma50_range[0]) & (fdf["pct_vs_sma50"] <= sma50_range[1])]
    if "pct_vs_sma200" in fdf.columns:
        fdf = fdf[(fdf["pct_vs_sma200"] >= sma200_range[0]) & (fdf["pct_vs_sma200"] <= sma200_range[1])]
    if sort_by in fdf.columns:
        fdf = fdf.sort_values(sort_by, ascending=False)

    st.caption(f"{len(fdf)} signals match filters")

    display_cols = [
        "symbol", "setup_bucket", "signal_quality", "total_score",
        "latest_close", "daily_return_pct", "return_20d_pct", "return_60d_pct",
        "volume_ratio", "rsi_14", "pct_vs_sma50", "pct_vs_sma200",
        "pct_from_20d_high", "strategy_hint",
    ]
    show = [c for c in display_cols if c in fdf.columns]
    st.dataframe(fdf[show].reset_index(drop=True), use_container_width=True)

    if not fdf.empty:
        csv = fdf.to_csv(index=False).encode("utf-8")
        st.download_button("Download Results", csv, "swing_filtered.csv", "text/csv", key="sw_dl")

    st.subheader("Signal Detail Card")
    if not fdf.empty and "symbol" in fdf.columns:
        sel = st.selectbox("Select signal", fdf["symbol"].tolist(), key="sw_detail_sym")
        matches = fdf[fdf["symbol"] == sel]
        if not matches.empty:
            row = matches.iloc[0]
            bucket = str(row.get("setup_bucket", ""))
            bcolor = _SWING_BUCKET_COLOR.get(bucket, "#aaaaaa")

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Symbol", str(row.get("symbol", "—")))
            c2.metric("Score", str(row.get("total_score", "—")))
            c3.metric("Quality", str(row.get("signal_quality", "—")))
            c4.markdown(f"**Bucket:**<br><span style='color:{bcolor};font-weight:bold'>{bucket}</span>",
                        unsafe_allow_html=True)

            c5, c6, c7, c8 = st.columns(4)
            c5.metric("Close", f"${row.get('latest_close', 0):.2f}")
            c6.metric("RSI", f"{row.get('rsi_14', 0):.1f}")
            c7.metric("Vol Ratio", f"{row.get('volume_ratio', 0):.2f}x")
            c8.metric("20D Return", f"{row.get('return_20d_pct', 0):+.1f}%")

            c9, c10, c11, c12 = st.columns(4)
            c9.metric("vs SMA50", f"{row.get('pct_vs_sma50', 0):+.1f}%")
            c10.metric("vs SMA200", f"{row.get('pct_vs_sma200', 0):+.1f}%")
            c11.metric("From 20D High", f"{row.get('pct_from_20d_high', 0):+.1f}%")
            c12.metric("From 52W High", f"{row.get('pct_from_52w_high', 0):+.1f}%")

            sc1, sc2, sc3 = st.columns(3)
            sc1.metric("Trend Score", str(row.get("trend_score", "—")))
            sc2.metric("Momentum Score", str(row.get("momentum_score", "—")))
            sc3.metric("Volume Score", str(row.get("volume_score", "—")))
            sc4, sc5, sc6 = st.columns(3)
            sc4.metric("Structure Score", str(row.get("structure_score", "—")))
            sc5.metric("R/R Score", str(row.get("risk_reward_score", "—")))
            sc6.metric("Event Score", str(row.get("event_score", "—")))

            st.markdown(f"**Regime:** {row.get('signal_regime', '—')}")
            st.markdown(f"**Strategy:** {row.get('strategy_hint', '—')}")
            st.markdown(f"**Thesis:** {row.get('thesis', '—')}")
            st.markdown(f"**Trade Note:** {row.get('trade_note', '—')}")
            if row.get("has_upcoming_earnings"):
                st.warning(
                    f"Earnings in **{row.get('days_to_earnings', '?')}** days "
                    f"({row.get('earnings_date', '?')}) — {row.get('event_note', '')}"
                )


def _sw_top_setups(df: pd.DataFrame):
    if df.empty:
        st.info("No results yet.")
        return

    sections = [
        ("BREAKOUT",           "Breakout Swing Entries",       "Near/above 20D high with volume confirmation."),
        ("PULLBACK",           "Trend Pullback Buys",          "Pulling back to EMA21/SMA20 in an intact uptrend."),
        ("TREND_CONTINUATION", "Trend Continuation Setups",    "Price > SMA50 > SMA200, trend clean and intact."),
        ("MOMENTUM",           "Momentum Leaders",             "Strongest 20D/60D performers with elevated volume."),
        ("REVERSAL_WATCH",     "Early Reversal Watchlist",     "Stabilizing after weakness — needs base confirmation."),
        ("EVENT_DRIVEN",       "Event-Driven Swing Watches",   "Earnings within 14 days — volatility expansion window."),
    ]

    for bucket, title, desc in sections:
        sub = df[df["setup_bucket"] == bucket].head(10) if "setup_bucket" in df.columns else pd.DataFrame()
        bcolor = _SWING_BUCKET_COLOR.get(bucket, "#aaaaaa")
        st.markdown(f"<span style='color:{bcolor};font-size:1.1em;font-weight:bold'>■ {title}</span>",
                    unsafe_allow_html=True)
        st.caption(desc)
        if sub.empty:
            st.info(f"No {bucket} setups in current results.")
            st.divider()
            continue
        cols = ["symbol", "signal_quality", "total_score", "latest_close",
                "return_20d_pct", "volume_ratio", "rsi_14",
                "pct_from_20d_high", "pct_vs_sma50", "strategy_hint"]
        show = [c for c in cols if c in sub.columns]
        st.dataframe(sub[show].reset_index(drop=True), use_container_width=True)
        for _, row in sub.head(5).iterrows():
            sym = row.get("symbol", "?")
            rs  = row.get("rs_rank", "—")
            stage = row.get("stage_label", "")
            candles_bull = row.get("candle_patterns_bullish", [])
            candles_bear = row.get("candle_patterns_bearish", [])
            chart_pats   = row.get("chart_patterns", [])

            header = f"{sym} — Score {row.get('total_score',0):.0f}"
            if rs != "—": header += f" | RS {rs}"
            if stage: header += f" | {stage.split('—')[0].strip()}"

            with st.expander(header, expanded=False):
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("Score",     str(row.get("total_score", "—")))
                c2.metric("RSI",       f"{row.get('rsi_14', 0):.1f}")
                sector_rs = row.get("sector_rs_rank", "—")
                sector_lbl = row.get("sector_label", "")
                c3.metric("RS Rank",
                          f"{rs} (mkt) / {sector_rs} (sector)",
                          help=f"Market RS: 1-99 vs full universe. Sector RS: rank within {sector_lbl} peers. 80+ = top 20%.")
                c4.metric("Vol Ratio", f"{row.get('volume_ratio', 0):.2f}×")

                # Stage info
                if stage:
                    from app.shared.stage_analysis import STAGE_COLORS
                    stage_key = row.get("stage", "UNKNOWN")
                    sc = STAGE_COLORS.get(stage_key, "#888")
                    st.markdown(f"<span style='color:{sc};font-weight:bold'>{stage}</span><br>"
                                f"<small style='color:#888'>{row.get('stage_description','')}</small>",
                                unsafe_allow_html=True)

                # Chart patterns
                if chart_pats:
                    st.markdown("**📊 Chart Patterns:** " + " · ".join(
                        f"<span style='color:#40c4ff'>{p.replace('_',' ')}</span>" for p in chart_pats
                    ), unsafe_allow_html=True)
                    for desc in row.get("chart_pattern_desc", []):
                        st.caption(f"↳ {desc}")

                # Candlestick patterns
                if candles_bull:
                    st.markdown("**🕯️ Candlestick (Bullish):** " + " · ".join(
                        f"<span style='color:#22c55e'>{c}</span>" for c in candles_bull
                    ), unsafe_allow_html=True)
                if candles_bear:
                    st.markdown("**🕯️ Candlestick (Bearish):** " + " · ".join(
                        f"<span style='color:#ef4444'>{c}</span>" for c in candles_bear
                    ), unsafe_allow_html=True)

                st.markdown(f"**Thesis:** {row.get('thesis', '—')}")
                st.markdown(f"**Trade Note:** {row.get('trade_note', '—')}")

                if row.get("stop_loss"):
                    t1, t2, t3 = st.columns(3)
                    t1.metric("Stop Loss",  f"${row.get('stop_loss',0):.2f}")
                    t2.metric("Target 1R",  f"${row.get('target_1r',0):.2f}")
                    t3.metric("Target 2R",  f"${row.get('target_2r',0):.2f}")

                if row.get("has_upcoming_earnings"):
                    st.warning(f"⚠️ Earnings in {row.get('days_to_earnings','?')} days")

                if row.get("squeeze_candidate"):
                    st.info(f"🔥 Short squeeze candidate — {row.get('short_pct_float',0):.1f}% short float, {row.get('short_days_cover',0):.1f} days to cover")

                # Inline chart
                chart_key = f"chart_{sym}_{row.get('setup_bucket','')}"
                if st.button(f"📈 Show Chart for {sym}", key=chart_key):
                    _render_inline_chart(sym)
        st.divider()

    st.subheader("⭐ All A-Rated Signals")
    a_df = df[df["signal_quality"] == "A"].head(20) if "signal_quality" in df.columns else pd.DataFrame()
    if a_df.empty:
        st.info("No A-rated signals in current results.")
    else:
        show = [c for c in ["symbol", "setup_bucket", "total_score", "return_20d_pct",
                            "volume_ratio", "rsi_14", "strategy_hint"] if c in a_df.columns]
        st.dataframe(a_df[show].reset_index(drop=True), use_container_width=True)


def _sw_event_panel(df: pd.DataFrame):
    if df.empty:
        st.info("No results yet.")
        return

    if "has_upcoming_earnings" not in df.columns:
        st.info("No event data available.")
        return

    st.caption("📅 Earnings dates are approximate — sourced from Yahoo Finance. Verify with your broker or the company's IR page.")
    ev_df = df[df["has_upcoming_earnings"] == True].copy()
    if ev_df.empty:
        st.success("No upcoming earnings in current swing scan results.")
        return

    n_syms = ev_df["symbol"].nunique() if "symbol" in ev_df.columns else len(ev_df)
    st.warning(f"{n_syms} symbols have upcoming earnings.")

    show = ["symbol", "earnings_date", "days_to_earnings", "event_tag",
            "setup_bucket", "total_score", "signal_quality",
            "latest_close", "volume_ratio", "rsi_14", "strategy_hint"]
    st.dataframe(ev_df[[c for c in show if c in ev_df.columns]].reset_index(drop=True),
                 use_container_width=True)

    if "event_tag" in ev_df.columns:
        et_counts = ev_df["event_tag"].value_counts().reset_index()
        et_counts.columns = ["Event Tag", "Count"]
        fig = px.pie(et_counts, names="Event Tag", values="Count",
                     title="Event Tag Distribution", color_discrete_sequence=["#fff176", "#40c4ff"])
        st.plotly_chart(fig, use_container_width=True, key="sw_event_pie")

    st.subheader("Event Notes")
    for _, row in ev_df.iterrows():
        sym = row.get("symbol", "?")
        days = row.get("days_to_earnings", "?")
        note = row.get("event_note", "")
        bucket = row.get("setup_bucket", "")
        bcolor = _SWING_BUCKET_COLOR.get(bucket, "#aaaaaa")
        st.markdown(
            f"**{sym}** (<span style='color:{bcolor}'>{bucket}</span>) | "
            f"Earnings in **{days}d** — {note}",
            unsafe_allow_html=True,
        )


def _sw_run_section(run_fn, mode: str, scan_list: list, scan_source: str) -> pd.DataFrame:
    sess_key = "df_swing"
    if st.session_state.get("_sw_run_trigger", False):
        st.session_state["_sw_run_trigger"] = False
        progress_bar = st.progress(0, text="Starting swing scan...")
        status = st.empty()

        def cb(i, total, sym):
            pct = int((i / total) * 100)
            progress_bar.progress(pct, text=f"Scanning {sym} ({i+1}/{total})")
            status.text(f"Processing: {sym}")

        with st.spinner(f"Scanning {len(scan_list)} symbols..."):
            df = run_fn(scan_list, mode, progress_cb=cb)

        progress_bar.progress(100, text="Done.")
        status.empty()

        if not df.empty:
            save_swing_outputs(df, mode)
            st.session_state[sess_key] = df
            st.success(f"{len(df)} signals from {scan_source}.")
        else:
            st.warning("No qualifying swing signals found.")
        return df if not df.empty else pd.DataFrame()

    df = st.session_state.get(sess_key)
    if df is None:
        df = load_swing_latest()
        if df is not None and not df.empty:
            st.session_state[sess_key] = df
            st.caption(f"Showing last saved swing scan results" + (f" — scanned {df.iloc[0]["scanned_at"]}" if "scanned_at" in df.columns and not df.empty else "") + ".")
    return df if df is not None and not df.empty else pd.DataFrame()


def _swing_scanner_section(run_fn):
    scan_list, scan_source = get_scan_list("swing")

    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        mode = st.selectbox(
            "Scan Mode", SWING_MODES,
            index=SWING_MODES.index(SWING_DEFAULT) if SWING_DEFAULT in SWING_MODES else 0,
            key="mode_swing_main",
        )
    with col2:
        st.metric("Scan Universe", len(scan_list))
    with col3:
        if st.button("▶ Run Swing Scan", key="run_swing_main", type="primary"):
            st.session_state["_sw_run_trigger"] = True

    st.caption(f"Source: **{scan_source}** | Mode: {SWING_MODE_DESC.get(mode, '')}")

    df = _sw_run_section(run_fn, mode, scan_list, scan_source)

    sub_tabs = st.tabs(["📋 Overview", "🔍 Signal Explorer", "🏆 Top Setups", "📅 Event Panel"])
    with sub_tabs[0]:
        _sw_overview(df)
    with sub_tabs[1]:
        _sw_explorer(df)
    with sub_tabs[2]:
        _sw_top_setups(df)
    with sub_tabs[3]:
        _sw_event_panel(df)


def _longterm_scanner_section(run_fn):
    scan_list, scan_source = get_scan_list("longterm")

    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        mode = st.selectbox("Investor Mode", LONGTERM_MODES,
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

    src = YFinanceSource(ticker)
    raw = fetch_all(ticker)
    hist = src.get_history(period="1y", interval="1d")

    market_metrics = compute_market_metrics(ticker, raw, hist)
    raw.update(market_metrics)
    raw.update(compute_benchmark_context(ticker, hist))
    raw.update(compute_timeframe_and_patterns(hist))

    fundamentals = extract_fundamentals(raw)
    raw.update(fundamentals)

    event = fetch_events(ticker)
    raw["has_upcoming_earnings"] = event.has_upcoming_earnings
    raw["earnings_date"] = str(event.earnings_date) if event.earnings_date else None
    raw["days_to_earnings"] = event.days_to_earnings
    raw["event_tag"] = event.event_tag
    raw["event_note"] = event.event_note

    filing = fetch_sec_filings(ticker)

    scores = compute_scores(raw, mode)
    bucket, hint, thesis, inv_note, regime = classify_investment_bucket(raw, scores)
    flags, caution_note = detect_caution_flags(raw, scores)

    raw.update({
        "investment_bucket": bucket, "strategy_hint": hint, "thesis": thesis,
        "investment_note": inv_note, "signal_regime": regime,
        "caution_flags": flags, "caution_note": caution_note,
        "total_score": scores.total_score, "signal_quality": scores.signal_quality,
    })

    sector = raw.get("sector", "")
    peer_tickers = get_peers(ticker, sector)
    peers_df = fetch_peer_data(peer_tickers)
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
    v1, v2, v3, v4 = st.columns(4)
    v1.metric("Research Score", f"{scores.total_score:.0f}/100")
    v2.metric("Classification", raw.get("investment_bucket", "N/A"))
    v3.metric("Current Price", f"{symbol}{price:.2f}" if price else "N/A")
    v4.metric("Upcoming Earnings", f"{raw.get('days_to_earnings')} days" if raw.get("days_to_earnings") is not None else "Not available")

    confidence = analysis.get("data_confidence", {})
    regime = analysis.get("market_regime", {})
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


def _market_scanner_tab(market: str = "US"):
    """
    market: "US" or "MY"
    Each market gets its own session-state namespace (ms_us_* / ms_my_*)
    so scans are independent and don't overwrite each other.
    """
    from app.market_scanner.config import RATING_LABELS, ALERT_CATEGORIES
    from app.market_scanner.universes import get_universe
    from app.market_scanner.data_sources import batch_fetch
    from app.market_scanner.scoring import compute_all_scores
    from app.market_scanner.detectors import (
        classify_alert_category, is_quality_pullback, is_breakout,
        is_value_trap, is_dividend_quality, is_momentum,
    )
    from app.market_scanner.unusual_activity import detect_unusual_activity
    from app.market_scanner.sector_rotation import compute_sector_rotation
    from app.market_scanner.alert_rules import generate_alerts, split_alert_tables
    from app.market_scanner.message_builder import add_messages_to_df
    from app.market_scanner.outputs import save_all_outputs, build_report_md, load_latest_scan

    mk = market.lower()          # "us" or "my"
    flag = "🇺🇸" if market == "US" else "🇲🇾"
    label = "US Market" if market == "US" else "Bursa Malaysia"

    st.subheader(f"{flag} {label} — Hedge Fund Style Scanner")
    st.caption(f"Scans {label} stocks, ranks opportunities, detects sector rotation and unusual activity.")
    st.warning("⚠️ All alerts are research references only — not buy/sell signals. Always do your own research.")

    sel_sector   = st.session_state.get(f"ms_{mk}_sector",      "")
    sel_alert    = st.session_state.get(f"ms_{mk}_alert_cat",   "All")
    sel_rating   = st.session_state.get(f"ms_{mk}_rating",      "All")
    sel_risk     = st.session_state.get(f"ms_{mk}_risk",        "All")
    min_score    = st.session_state.get(f"ms_{mk}_min_score",   40)
    min_vr       = st.session_state.get(f"ms_{mk}_min_vr",      0.0)
    max_pe       = st.session_state.get(f"ms_{mk}_max_pe",      0.0)
    min_div      = st.session_state.get(f"ms_{mk}_min_div",     0.0)
    show_all     = st.session_state.get(f"ms_{mk}_show_all",    False)
    max_tickers  = st.session_state.get(f"ms_{mk}_max_t",       0)
    refresh_univ = st.session_state.get(f"ms_{mk}_refresh_univ",False)

    col1, col2 = st.columns([3, 1])
    with col2:
        run_scan = st.button(f"▶ Run {label} Scan", type="primary", key=f"ms_{mk}_run")
    with col1:
        scope_text = "the full available universe" if max_tickers == 0 else f"the first {max_tickers} tickers"
        st.info(
            f"Click **Run {label} Scan** to start. "
            f"The scan will cover {scope_text}; a full-universe run can take considerably longer."
        )

    if run_scan:
        st.session_state[f"_ms_{mk}_trigger"] = True
        st.session_state[f"_ms_{mk}_max"]     = int(max_tickers) if max_tickers > 0 else None
        st.session_state[f"_ms_{mk}_refresh"] = refresh_univ

    if st.session_state.get(f"_ms_{mk}_trigger", False):
        st.session_state[f"_ms_{mk}_trigger"] = False
        max_t      = st.session_state.get(f"_ms_{mk}_max")
        do_refresh = st.session_state.get(f"_ms_{mk}_refresh", False)

        progress_bar = st.progress(0, text=f"Loading {label} ticker universe...")
        status = st.empty()

        try:
            univ_df = get_universe(market_mode=market, refresh=do_refresh)
            tickers = univ_df["ticker"].tolist()
            if max_t:
                tickers = tickers[:max_t]

            progress_bar.progress(5, text=f"Universe: {len(tickers)} {label} tickers. Starting data fetch...")

            def _cb(i, total, sym):
                pct = 5 + int((i / total) * 80)
                progress_bar.progress(pct, text=f"Fetching {sym} ({i+1}/{total})")
                status.text(f"Processing: {sym}")

            raw_df = batch_fetch(tickers, market=market, progress_cb=_cb, use_cache=True)

            if raw_df.empty:
                st.error("No data returned. Check your internet connection or ticker universe.")
                progress_bar.empty(); status.empty()
            else:
                progress_bar.progress(85, text="Scoring and detecting alerts...")

                # Score each row
                score_rows = []
                for _, row in raw_df.iterrows():
                    d = row.to_dict()
                    scores = compute_all_scores(d)
                    d.update(scores)
                    d["alert_category"] = classify_alert_category(d, scores)
                    # detector flags
                    d["is_quality_pullback_flag"] = is_quality_pullback(d)
                    d["is_breakout_flag"]         = is_breakout(d)
                    d["is_value_trap_flag"]       = is_value_trap(d)
                    d["is_dividend_flag"]         = is_dividend_quality(d)
                    d["is_momentum_flag"]         = is_momentum(d)
                    score_rows.append(d)

                full_df = pd.DataFrame(score_rows)

                # Unusual activity
                try:
                    full_df = detect_unusual_activity(full_df)
                except Exception:
                    pass

                # Sector rotation
                try:
                    sector_df = compute_sector_rotation(full_df)
                    # Merge sector scores back
                    if not sector_df.empty and "sector" in sector_df.columns:
                        merge_cols = ["sector", "sector_strength_score", "sector_rank", "sector_status"]
                        avail = [c for c in merge_cols if c in sector_df.columns]
                        full_df = full_df.merge(sector_df[avail], on="sector", how="left", suffixes=("", "_sec"))

                        # The first pass is required to build sector rotation. Once
                        # peer strength exists, replace the neutral placeholder and
                        # recompute every dependent score/rating/alert.
                        if "sector_strength_score_sec" in full_df.columns:
                            full_df["sector_strength_score"] = full_df["sector_strength_score_sec"].fillna(
                                full_df["sector_strength_score"]
                            )
                            full_df = full_df.drop(columns=["sector_strength_score_sec"])

                        rescored = []
                        for _, scored_row in full_df.iterrows():
                            d = scored_row.to_dict()
                            scores = compute_all_scores(d)
                            d.update(scores)
                            d["alert_category"] = classify_alert_category(d, scores)
                            d["is_quality_pullback_flag"] = is_quality_pullback(d)
                            d["is_breakout_flag"] = is_breakout(d)
                            d["is_value_trap_flag"] = is_value_trap(d)
                            d["is_dividend_flag"] = is_dividend_quality(d)
                            d["is_momentum_flag"] = is_momentum(d)
                            rescored.append(d)
                        full_df = pd.DataFrame(rescored)
                except Exception:
                    sector_df = pd.DataFrame()

                # Messages
                try:
                    full_df = add_messages_to_df(full_df)
                except Exception:
                    pass

                alerts_df = generate_alerts(full_df)
                alert_tables = split_alert_tables(alerts_df)

                # Save
                try:
                    report_md = build_report_md(full_df, alerts_df, sector_df if 'sector_df' in dir() else pd.DataFrame(), alert_tables)
                    save_all_outputs(full_df, alerts_df, alert_tables, sector_df if 'sector_df' in dir() else pd.DataFrame(), report_md)
                except Exception:
                    pass

                st.session_state[f"_ms_{mk}_result"] = {
                    "full_df": full_df, "alerts_df": alerts_df,
                    "alert_tables": alert_tables,
                    "sector_df": sector_df if 'sector_df' in dir() else pd.DataFrame(),
                }
                progress_bar.progress(100, text="Scan complete!")
                status.empty()
                st.success(
                    f"✅ {label}: **{len(full_df)}** tickers scanned | "
                    f"**{len(alerts_df)}** alerts | "
                    f"**{len(alert_tables.get('strong_watch', pd.DataFrame()))}** Strong Watch"
                )
        except Exception as e:
            st.error(f"Scan failed: {e}")
            progress_bar.empty(); status.empty()

    # ── Load result (from session or latest save) ──────────────────────────
    ms_result = st.session_state.get(f"_ms_{mk}_result")
    if ms_result is None:
        try:
            latest = load_latest_scan()
            if latest:
                ms_result = latest
                st.caption(f"Showing last saved {label} scan results.")
        except Exception:
            pass

    if ms_result is None:
        st.info(f"No {label} scan results yet. Set filters in the sidebar and click **Run {label} Scan**.")
        return

    full_df    = ms_result.get("full_df", pd.DataFrame())
    alerts_df  = ms_result.get("alerts_df", pd.DataFrame())
    alert_tables = ms_result.get("alert_tables", {})
    sector_df  = ms_result.get("sector_df", pd.DataFrame())

    # ── Apply sidebar filters to display ──────────────────────────────────
    def _apply_filters(df: pd.DataFrame) -> pd.DataFrame:
        if df.empty: return df
        fdf = df.copy()
        if sel_sector and "sector" in fdf.columns:
            fdf = fdf[fdf["sector"].str.contains(sel_sector, case=False, na=False)]
        if sel_alert != "All" and "alert_category" in fdf.columns:
            fdf = fdf[fdf["alert_category"] == sel_alert]
        if sel_rating != "All" and "rating_label" in fdf.columns:
            fdf = fdf[fdf["rating_label"] == sel_rating]
        if sel_risk != "All" and "risk_level" in fdf.columns:
            fdf = fdf[fdf["risk_level"] == sel_risk]
        if "total_score" in fdf.columns:
            fdf = fdf[fdf["total_score"] >= min_score]
        if min_vr > 0 and "volume_ratio" in fdf.columns:
            fdf = fdf[fdf["volume_ratio"] >= min_vr]
        if max_pe > 0 and "trailing_pe" in fdf.columns:
            fdf = fdf[(fdf["trailing_pe"] <= max_pe) | fdf["trailing_pe"].isna()]
        if min_div > 0 and "dividend_yield" in fdf.columns:
            fdf = fdf[fdf["dividend_yield"] >= min_div]
        if not show_all and "rating_label" in fdf.columns:
            fdf = fdf[fdf["rating_label"].isin(["STRONG_WATCH", "WATCH", "LIGHT_WATCH"])]
        return fdf.sort_values("total_score", ascending=False) if "total_score" in fdf.columns else fdf

    ms_tabs = st.tabs([
        "🎯 Opportunity Alerts", "🌀 Sector Rotation", "⚡ Unusual Activity",
        "📉 Quality Pullbacks", "🚀 Breakouts", "⚠️ Value Trap Risk",
        "💰 Dividend Quality", "📊 Full Market", "ℹ️ About",
    ])

    def _signal_card(row: dict, key_suffix: str):
        ticker  = row.get("ticker", "?")
        name    = row.get("company_name", ticker)
        score   = row.get("total_score", 0)
        rating  = row.get("rating_label", "—")
        cat     = row.get("alert_category", "—")
        sector  = row.get("sector", "—")
        price   = row.get("current_price")
        why     = row.get("why_it_appears", "")
        attract = row.get("why_it_may_be_attractive", "")
        wrong   = row.get("what_could_go_wrong", "")
        check   = row.get("what_to_check_before_acting", "")
        summary = row.get("beginner_summary", "")
        title = f"**{ticker}** — {name[:40]} | Score: {score:.0f} | {rating} | {cat}"
        with st.expander(title, expanded=False):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Price", f"${price:.2f}" if price else "N/A")
            c2.metric("Score", f"{score:.0f}/100")
            c3.metric("Rating", rating)
            c4.metric("Sector", sector[:20] if sector else "—")
            if why:      st.markdown(f"**Why it appears:** {why}")
            if attract:  st.markdown(f"**Why it may be attractive:** {attract}")
            if wrong:    st.warning(f"**What could go wrong:** {wrong}")
            if check:
                st.markdown("**What to check before acting:**")
                for line in check.split("\n"):
                    if line.strip():
                        st.markdown(f"- {line.strip().lstrip('-•')}")
            if summary:  st.info(f"💡 {summary}")

    # ── Tab 0: Opportunity Alerts ─────────────────────────────────────────
    with ms_tabs[0]:
        filtered = _apply_filters(alerts_df)
        strong  = filtered[filtered["rating_label"] == "STRONG_WATCH"] if "rating_label" in filtered.columns else pd.DataFrame()
        watch   = filtered[filtered["rating_label"] == "WATCH"] if "rating_label" in filtered.columns else pd.DataFrame()

        c1, c2, c3 = st.columns(3)
        c1.metric("Total Alerts", len(filtered))
        c2.metric("Strong Watch", len(strong))
        c3.metric("Watch", len(watch))

        if not filtered.empty and "rating_label" in filtered.columns:
            fig = px.bar(
                filtered["rating_label"].value_counts().reset_index(),
                x="rating_label", y="count", title="Alert Breakdown",
                color="rating_label",
                color_discrete_map={"STRONG_WATCH": "#00e676", "WATCH": "#40c4ff",
                                    "LIGHT_WATCH": "#ffab40", "IGNORE": "#ff5252"},
            )
            st.plotly_chart(fig, use_container_width=True, key=f"ms_{mk}_alert_bar")

        st.subheader("🟢 Strong Watch")
        for _, row in strong.head(10).iterrows():
            _signal_card(row.to_dict(), f"{mk}_sw_{row.get('ticker','')}")

        st.subheader("🔵 Watch")
        for _, row in watch.head(10).iterrows():
            _signal_card(row.to_dict(), f"{mk}_w_{row.get('ticker','')}")

    # ── Tab 1: Sector Rotation ────────────────────────────────────────────
    with ms_tabs[1]:
        if sector_df is not None and not sector_df.empty:
            disp_cols = [c for c in ["sector", "sector_status", "sector_strength_score", "sector_rank",
                                      "avg_return_5d", "avg_return_20d", "avg_return_60d",
                                      "pct_above_sma50", "avg_volume_ratio", "strong_watch_count", "stock_count"]
                         if c in sector_df.columns]
            st.dataframe(sector_df[disp_cols].reset_index(drop=True), use_container_width=True)

            if "sector_strength_score" in sector_df.columns and "sector" in sector_df.columns:
                fig = px.bar(
                    sector_df.sort_values("sector_strength_score", ascending=True).head(15),
                    x="sector_strength_score", y="sector", orientation="h",
                    title="Sector Strength Ranking",
                    color="sector_strength_score", color_continuous_scale="RdYlGn",
                )
                st.plotly_chart(fig, use_container_width=True, key=f"ms_{mk}_sector_bar")

            for status in ["LEADING", "IMPROVING"]:
                sub = sector_df[sector_df.get("sector_status", pd.Series()) == status] if "sector_status" in sector_df.columns else pd.DataFrame()
                if not sub.empty:
                    st.markdown(f"**{status} sectors:** {', '.join(sub['sector'].tolist())}")
        else:
            st.info("Sector rotation data not yet available. Run a scan first.")

    # ── Tab 2: Unusual Activity ───────────────────────────────────────────
    with ms_tabs[2]:
        ua_df = _apply_filters(alert_tables.get("unusual_activity", pd.DataFrame()))
        if not ua_df.empty:
            disp = [c for c in ["ticker", "company_name", "sector", "unusual_signal",
                                  "daily_return_pct", "volume_ratio", "total_score",
                                  "rating_label", "unusual_explanation"] if c in ua_df.columns]
            st.dataframe(ua_df[disp].reset_index(drop=True), use_container_width=True)
            for _, row in ua_df.head(8).iterrows():
                _signal_card(row.to_dict(), f"{mk}_ua_{row.get('ticker','')}")
        else:
            st.info("No unusual activity detected in the current scan.")

    # ── Tab 3: Quality Pullbacks ──────────────────────────────────────────
    with ms_tabs[3]:
        qp_df = _apply_filters(alert_tables.get("quality_pullback", pd.DataFrame()))
        if not qp_df.empty:
            disp = [c for c in ["ticker", "company_name", "sector", "total_score",
                                  "pct_from_20d_high", "rsi_14", "pct_vs_sma200",
                                  "rating_label", "beginner_summary"] if c in qp_df.columns]
            st.dataframe(qp_df[disp].reset_index(drop=True), use_container_width=True)
            for _, row in qp_df.head(8).iterrows():
                _signal_card(row.to_dict(), f"{mk}_qp_{row.get('ticker','')}")
        else:
            st.info("No quality pullbacks detected.")
        st.caption("Quality pullbacks: stocks in an uptrend that have pulled back to a potentially better entry area.")

    # ── Tab 4: Breakouts ──────────────────────────────────────────────────
    with ms_tabs[4]:
        bo_df = _apply_filters(alert_tables.get("breakout", pd.DataFrame()))
        if not bo_df.empty:
            disp = [c for c in ["ticker", "company_name", "sector", "total_score",
                                  "pct_from_20d_high", "volume_ratio", "daily_return_pct",
                                  "rating_label", "beginner_summary"] if c in bo_df.columns]
            st.dataframe(bo_df[disp].reset_index(drop=True), use_container_width=True)
            for _, row in bo_df.head(8).iterrows():
                _signal_card(row.to_dict(), f"{mk}_bo_{row.get('ticker','')}")
        else:
            st.info("No breakout setups detected.")
        st.caption("⚠️ Breakouts can fail. Always check volume follow-through and business fundamentals.")

    # ── Tab 5: Value Trap Risk ────────────────────────────────────────────
    with ms_tabs[5]:
        vt_df = _apply_filters(alert_tables.get("value_trap", pd.DataFrame()))
        if not vt_df.empty:
            st.warning("These stocks look cheap by P/E, but may have fundamental problems. Study carefully before acting.")
            disp = [c for c in ["ticker", "company_name", "sector", "trailing_pe",
                                  "revenue_growth", "profit_margin", "debt_to_equity",
                                  "total_score", "what_could_go_wrong"] if c in vt_df.columns]
            st.dataframe(vt_df[disp].reset_index(drop=True), use_container_width=True)
        else:
            st.success("No clear value trap signals detected in the current scan.")

    # ── Tab 6: Dividend Quality ───────────────────────────────────────────
    with ms_tabs[6]:
        dv_df = _apply_filters(alert_tables.get("dividend_quality", pd.DataFrame()))
        if not dv_df.empty:
            disp = [c for c in ["ticker", "company_name", "sector", "dividend_yield",
                                  "payout_ratio", "profit_margin", "debt_to_equity",
                                  "total_score", "rating_label", "beginner_summary"] if c in dv_df.columns]
            st.dataframe(dv_df[disp].reset_index(drop=True), use_container_width=True)
            if "dividend_yield" in dv_df.columns:
                fig = px.bar(dv_df.head(15), x="ticker" if "ticker" in dv_df else dv_df.index,
                             y="dividend_yield", title="Dividend Yield Comparison",
                             color="dividend_yield", color_continuous_scale="Greens")
                st.plotly_chart(fig, use_container_width=True, key=f"ms_{mk}_div_bar")
        else:
            st.info("No dividend quality candidates found in current scan.")

    # ── Tab 7: Full Market ────────────────────────────────────────────────
    with ms_tabs[7]:
        fdf = _apply_filters(full_df)
        st.caption(f"{len(fdf)} stocks match current filters")

        search = st.text_input("Search ticker or company name", key=f"ms_{mk}_search", placeholder="AAPL or Apple")
        if search:
            mask = pd.Series([False] * len(fdf))
            if "ticker" in fdf.columns:
                mask |= fdf["ticker"].str.contains(search.upper(), na=False)
            if "company_name" in fdf.columns:
                mask |= fdf["company_name"].str.contains(search, case=False, na=False)
            fdf = fdf[mask]

        show_cols = [c for c in [
            "ticker", "market", "company_name", "sector", "current_price",
            "daily_return_pct", "return_20d_pct", "volume_ratio",
            "rsi_14", "trailing_pe", "dividend_yield",
            "total_score", "rating_label", "alert_category",
        ] if c in fdf.columns]
        st.dataframe(fdf[show_cols].reset_index(drop=True), use_container_width=True)

        if not fdf.empty:
            csv = fdf.to_csv(index=False).encode("utf-8")
            st.download_button("⬇️ Download Full Scan CSV", csv, "full_market_scan.csv", "text/csv", key=f"ms_{mk}_dl_csv")

    # ── Tab 8: About ──────────────────────────────────────────────────────
    with ms_tabs[8]:
        st.markdown("""
### How This Scanner Works

This scanner automatically discovers and analyses US and Bursa Malaysia stocks.

**Scoring dimensions (each 0–100):**
| Dimension | What it measures |
|---|---|
| Quality | Profitability, ROE, free cash flow |
| Valuation | P/E, PEG, P/B multiples |
| Growth | Revenue + earnings growth, 1Y return |
| Trend | Price vs SMA50/200, RSI position |
| Momentum | Short-term return, volume ratio |
| Dividend | Yield, payout sustainability |
| Sector Strength | How strong the sector is right now |
| Unusual Activity | Volume spikes, gap moves |
| Risk (penalty) | High debt, overvaluation, overbought RSI |

**Alert categories explained:**
- 🟢 **STRONG_WATCH / WATCH** — high scoring, worth researching further
- 📉 **QUALITY_PULLBACK** — quality business pulling back to a potentially better level
- 🚀 **BREAKOUT_WATCH** — moving above a recent range with volume
- ⚡ **UNUSUAL_ACTIVITY** — volume spike or large gap move detected
- ⚠️ **VALUE_TRAP_RISK** — looks cheap, but may have fundamental problems
- 💰 **DIVIDEND_QUALITY_WATCH** — meaningful yield with reasonable payout health

**Important:** All alerts are research starting points. Not buy/sell signals.

**Data source:** Yahoo Finance (free, may be delayed). For live/professional use, consider Polygon.io or Alpaca.
        """)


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


_INTRADAY_BUCKET_COLOR = {
    "OPENING_MOMENTUM": "#00e676",
    "INTRADAY_BREAKOUT": "#40c4ff",
    "VWAP_RECLAIM": "#b388ff",
    "PULLBACK_BUY": "#64b5f6",
    "UNUSUAL_VOLUME": "#ffab40",
    "GAP_AND_GO": "#00e676",
    "GAP_FADE_WATCH": "#ff5252",
    "EVENT_DRIVEN": "#fff176",
}


def _id_overview(df: pd.DataFrame):
    if df.empty:
        st.info("No results. Run a scan to populate this tab.")
        return

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Total Signals", len(df))
    c2.metric("A-Rated", len(df[df["signal_quality"] == "A"]) if "signal_quality" in df.columns else "—")
    c3.metric("Avg Score", f"{df['total_score'].mean():.1f}" if "total_score" in df.columns else "—")
    for bucket, col, label in [
        ("OPENING_MOMENTUM", c4, "Opening Mom"),
        ("GAP_AND_GO", c5, "Gap & Go"),
        ("INTRADAY_BREAKOUT", c6, "Breakout"),
    ]:
        col.metric(label, len(df[df["setup_bucket"] == bucket]) if "setup_bucket" in df.columns else "—")

    col1, col2 = st.columns(2)
    with col1:
        if "setup_bucket" in df.columns:
            bc = df["setup_bucket"].value_counts().reset_index()
            bc.columns = ["Bucket", "Count"]
            fig = px.bar(bc.sort_values("Count", ascending=True), x="Count", y="Bucket",
                         orientation="h", title="Setup Bucket Distribution",
                         color="Bucket", color_discrete_map=_INTRADAY_BUCKET_COLOR)
            st.plotly_chart(fig, use_container_width=True, key="id_overview_bucket")

    with col2:
        if "signal_quality" in df.columns:
            qc = df["signal_quality"].value_counts().reset_index()
            qc.columns = ["Quality", "Count"]
            fig2 = px.pie(qc, names="Quality", values="Count", title="Signal Quality",
                          color="Quality",
                          color_discrete_map={"A": "#00e676", "B": "#40c4ff", "C": "#ffab40", "D": "#ff5252"})
            st.plotly_chart(fig2, use_container_width=True, key="id_overview_quality")

    col3, col4 = st.columns(2)
    with col3:
        if "rsi_14" in df.columns and "total_score" in df.columns:
            fig3 = px.scatter(df, x="rsi_14", y="total_score",
                              color="setup_bucket" if "setup_bucket" in df.columns else None,
                              hover_data=["symbol"] if "symbol" in df.columns else None,
                              title="RSI vs Total Score",
                              color_discrete_map=_INTRADAY_BUCKET_COLOR)
            fig3.add_vline(x=70, line_dash="dash", line_color="red", opacity=0.4)
            fig3.add_vline(x=30, line_dash="dash", line_color="green", opacity=0.4)
            st.plotly_chart(fig3, use_container_width=True, key="id_overview_rsi_score")

    with col4:
        if "relative_volume" in df.columns and "gap_pct" in df.columns:
            fig4 = px.scatter(df, x="relative_volume", y="gap_pct",
                              color="setup_bucket" if "setup_bucket" in df.columns else None,
                              hover_data=["symbol"] if "symbol" in df.columns else None,
                              title="Relative Volume vs Gap %",
                              color_discrete_map=_INTRADAY_BUCKET_COLOR)
            fig4.add_hline(y=0, line_dash="dash", line_color="white", opacity=0.3)
            st.plotly_chart(fig4, use_container_width=True, key="id_overview_rv_gap")

    if "total_score" in df.columns:
        fig5 = px.histogram(df, x="total_score", nbins=20, title="Score Distribution",
                            color_discrete_sequence=["#40c4ff"])
        st.plotly_chart(fig5, use_container_width=True, key="id_overview_hist")

    st.subheader("Top Focus Names")
    focus_cols = ["symbol", "setup_bucket", "signal_quality", "total_score",
                  "last_price", "gap_pct", "daily_return_pct",
                  "relative_volume", "rsi_14", "strategy_hint"]
    show = [c for c in focus_cols if c in df.columns]
    st.dataframe(df[show].head(15).reset_index(drop=True), use_container_width=True)


def _id_explorer(df: pd.DataFrame):
    if df.empty:
        st.info("No results yet.")
        return

    sel_sym     = st.session_state.get("id_sym",       "All")
    sel_bucket  = st.session_state.get("id_bucket",    "All")
    sel_quality = st.session_state.get("id_quality",   "All")
    sel_event   = st.session_state.get("id_event_tag", "All")
    sel_regime  = st.session_state.get("id_regime",    "All")
    min_score   = st.session_state.get("id_min_score", 0)
    min_rv      = st.session_state.get("id_min_rv",    0.0)
    rsi_range   = st.session_state.get("id_rsi",       (0, 100))
    gap_range   = st.session_state.get("id_gap",       (-20, 20))
    sort_by     = st.session_state.get("id_sort",      "total_score")

    fdf = df.copy()
    if sel_sym != "All" and "symbol" in fdf.columns:
        fdf = fdf[fdf["symbol"] == sel_sym]
    if sel_bucket != "All" and "setup_bucket" in fdf.columns:
        fdf = fdf[fdf["setup_bucket"] == sel_bucket]
    if sel_quality != "All" and "signal_quality" in fdf.columns:
        fdf = fdf[fdf["signal_quality"] == sel_quality]
    if sel_event != "All" and "event_tag" in fdf.columns:
        fdf = fdf[fdf["event_tag"] == sel_event]
    if sel_regime != "All" and "signal_regime" in fdf.columns:
        fdf = fdf[fdf["signal_regime"] == sel_regime]
    if "total_score" in fdf.columns:
        fdf = fdf[fdf["total_score"] >= min_score]
    if "relative_volume" in fdf.columns:
        fdf = fdf[fdf["relative_volume"] >= min_rv]
    if "rsi_14" in fdf.columns:
        fdf = fdf[(fdf["rsi_14"] >= rsi_range[0]) & (fdf["rsi_14"] <= rsi_range[1])]
    if "gap_pct" in fdf.columns:
        fdf = fdf[(fdf["gap_pct"] >= gap_range[0]) & (fdf["gap_pct"] <= gap_range[1])]
    if sort_by in fdf.columns:
        fdf = fdf.sort_values(sort_by, ascending=False)

    st.caption(f"{len(fdf)} signals match filters")

    display_cols = [
        "symbol", "setup_bucket", "signal_quality", "total_score",
        "last_price", "gap_pct", "daily_return_pct",
        "relative_volume", "rsi_14",
        "above_vwap", "pct_from_open", "atr_pct",
        "strategy_hint",
    ]
    show = [c for c in display_cols if c in fdf.columns]
    st.dataframe(fdf[show].reset_index(drop=True), use_container_width=True)

    if not fdf.empty:
        csv = fdf.to_csv(index=False).encode("utf-8")
        st.download_button("Download Results", csv, "intraday_filtered.csv", "text/csv", key="id_dl")

    st.subheader("Signal Detail Card")
    if not fdf.empty and "symbol" in fdf.columns:
        sel = st.selectbox("Select signal", fdf["symbol"].tolist(), key="id_detail_sym")
        matches = fdf[fdf["symbol"] == sel]
        if not matches.empty:
            row = matches.iloc[0]
            bucket = str(row.get("setup_bucket", ""))
            bcolor = _INTRADAY_BUCKET_COLOR.get(bucket, "#aaaaaa")

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Symbol", str(row.get("symbol", "—")))
            c2.metric("Score", str(row.get("total_score", "—")))
            c3.metric("Quality", str(row.get("signal_quality", "—")))
            c4.markdown(f"**Bucket:**<br><span style='color:{bcolor};font-weight:bold'>{bucket}</span>",
                        unsafe_allow_html=True)

            c5, c6, c7, c8 = st.columns(4)
            c5.metric("Last Price", f"${row.get('last_price', 0):.2f}" if row.get("last_price") else "—")
            c6.metric("Gap %", f"{row.get('gap_pct', 0):+.2f}%")
            c7.metric("Rel Volume", f"{row.get('relative_volume', 0):.2f}x")
            c8.metric("RSI", f"{row.get('rsi_14', 0):.1f}")

            c9, c10, c11, c12 = st.columns(4)
            c9.metric("vs VWAP", "Above" if row.get("above_vwap") else "Below")
            c10.metric("vs Open %", f"{row.get('pct_from_open', 0):+.2f}%")
            c11.metric("ATR %", f"{row.get('atr_pct', 0):.2f}%")
            c12.metric("Daily Return", f"{row.get('daily_return_pct', 0):+.2f}%")

            sc1, sc2, sc3 = st.columns(3)
            sc1.metric("Momentum Score", str(row.get("momentum_score", "—")))
            sc2.metric("Volume Score", str(row.get("volume_score", "—")))
            sc3.metric("Structure Score", str(row.get("intraday_structure_score", "—")))
            sc4, sc5, sc6 = st.columns(3)
            sc4.metric("Trend Score", str(row.get("trend_score", "—")))
            sc5.metric("Execution Score", str(row.get("execution_score", "—")))
            sc6.metric("Event Score", str(row.get("event_score", "—")))

            st.markdown(f"**Regime:** {row.get('signal_regime', '—')}")
            st.markdown(f"**Strategy:** {row.get('strategy_hint', '—')}")
            st.markdown(f"**Thesis:** {row.get('thesis', '—')}")
            st.markdown(f"**Trade Note:** {row.get('trade_note', '—')}")
            if row.get("has_upcoming_earnings"):
                st.warning(
                    f"Earnings in **{row.get('days_to_earnings', '?')}** days "
                    f"({row.get('earnings_date', '?')}) — {row.get('event_note', '')}"
                )


def _id_top_setups(df: pd.DataFrame):
    if df.empty:
        st.info("No results yet.")
        return

    sections = [
        ("OPENING_MOMENTUM",  "Opening Momentum",     "Strong gap + early volume surge — momentum from the open."),
        ("GAP_AND_GO",        "Gap and Go",            "Gapping up with catalyst + volume continuation expected."),
        ("INTRADAY_BREAKOUT", "Intraday Breakout",     "Breaking above intraday high / pre-market range with volume."),
        ("VWAP_RECLAIM",      "VWAP Reclaim",          "Dipped below VWAP, now reclaiming it — long entry area."),
        ("PULLBACK_BUY",      "Pullback Buy",          "Healthy pullback to EMA9/EMA20 within intraday uptrend."),
        ("UNUSUAL_VOLUME",    "Unusual Volume",        "Relative volume spike without clear catalyst — monitor for direction."),
        ("GAP_FADE_WATCH",    "Gap Fade Watch",        "Gapping into resistance or overbought — fade candidate."),
        ("EVENT_DRIVEN",      "Event-Driven Movers",   "Earnings, news, or catalyst today — elevated volatility expected."),
    ]

    for bucket, title, desc in sections:
        sub = df[df["setup_bucket"] == bucket].head(10) if "setup_bucket" in df.columns else pd.DataFrame()
        bcolor = _INTRADAY_BUCKET_COLOR.get(bucket, "#aaaaaa")
        st.markdown(f"<span style='color:{bcolor};font-size:1.1em;font-weight:bold'>■ {title}</span>",
                    unsafe_allow_html=True)
        st.caption(desc)
        if sub.empty:
            st.info(f"No {bucket} setups in current results.")
            st.divider()
            continue
        cols = ["symbol", "signal_quality", "total_score", "last_price",
                "gap_pct", "relative_volume", "rsi_14",
                "above_vwap", "pct_from_open", "strategy_hint"]
        show = [c for c in cols if c in sub.columns]
        st.dataframe(sub[show].reset_index(drop=True), use_container_width=True)
        for _, row in sub.head(3).iterrows():
            with st.expander(f"{row.get('symbol','?')} — {row.get('strategy_hint','')}", expanded=False):
                c1, c2, c3 = st.columns(3)
                c1.metric("Score", str(row.get("total_score", "—")))
                c2.metric("RSI", f"{row.get('rsi_14', 0):.1f}")
                c3.metric("Rel Vol", f"{row.get('relative_volume', 0):.2f}x")
                st.markdown(f"**Thesis:** {row.get('thesis', '—')}")
                st.markdown(f"**Trade Note:** {row.get('trade_note', '—')}")
                if row.get("has_upcoming_earnings"):
                    st.warning(f"Earnings in {row.get('days_to_earnings','?')} days")
        st.divider()

    st.subheader("⭐ All A-Rated Signals")
    a_df = df[df["signal_quality"] == "A"].head(20) if "signal_quality" in df.columns else pd.DataFrame()
    if a_df.empty:
        st.info("No A-rated signals in current results.")
    else:
        show = [c for c in ["symbol", "setup_bucket", "total_score", "gap_pct",
                            "relative_volume", "rsi_14", "strategy_hint"] if c in a_df.columns]
        st.dataframe(a_df[show].reset_index(drop=True), use_container_width=True)


def _id_event_panel(df: pd.DataFrame):
    if df.empty:
        st.info("No results yet.")
        return

    if "has_upcoming_earnings" not in df.columns:
        st.info("No event data available.")
        return

    st.caption("📅 Earnings dates are approximate — sourced from Yahoo Finance. Verify with your broker or the company's IR page.")
    ev_df = df[df["has_upcoming_earnings"] == True].copy()
    if ev_df.empty:
        st.success("No upcoming earnings in current intraday scan results.")
        return

    n_syms = ev_df["symbol"].nunique() if "symbol" in ev_df.columns else len(ev_df)
    st.warning(f"{n_syms} symbols have upcoming earnings — elevated volatility expected.")

    show = ["symbol", "earnings_date", "days_to_earnings", "event_tag",
            "setup_bucket", "total_score", "signal_quality",
            "last_price", "gap_pct", "relative_volume", "rsi_14", "strategy_hint"]
    st.dataframe(ev_df[[c for c in show if c in ev_df.columns]].reset_index(drop=True),
                 use_container_width=True)

    if "event_tag" in ev_df.columns:
        et_counts = ev_df["event_tag"].value_counts().reset_index()
        et_counts.columns = ["Event Tag", "Count"]
        fig = px.pie(et_counts, names="Event Tag", values="Count",
                     title="Event Tag Distribution",
                     color_discrete_sequence=["#fff176", "#40c4ff", "#ff5252"])
        st.plotly_chart(fig, use_container_width=True, key="id_event_pie")

    st.subheader("Event Notes")
    for _, row in ev_df.iterrows():
        sym = row.get("symbol", "?")
        days = row.get("days_to_earnings", "?")
        note = row.get("event_note", "")
        bucket = row.get("setup_bucket", "")
        bcolor = _INTRADAY_BUCKET_COLOR.get(bucket, "#aaaaaa")
        st.markdown(
            f"**{sym}** (<span style='color:{bcolor}'>{bucket}</span>) | "
            f"Earnings in **{days}d** — {note}",
            unsafe_allow_html=True,
        )


def _id_run_section(run_fn, mode: str, scan_list: list, scan_source: str) -> pd.DataFrame:
    sess_key = "df_intraday"
    if st.session_state.get("_id_run_trigger", False):
        st.session_state["_id_run_trigger"] = False
        progress_bar = st.progress(0, text="Starting intraday scan...")
        status = st.empty()

        def cb(i, total, sym):
            pct = int((i / total) * 100)
            progress_bar.progress(pct, text=f"Scanning {sym} ({i+1}/{total})")
            status.text(f"Processing: {sym}")

        with st.spinner(f"Scanning {len(scan_list)} symbols..."):
            df = run_fn(scan_list, mode, progress_cb=cb)

        progress_bar.progress(100, text="Done.")
        status.empty()

        if not df.empty:
            save_intraday_outputs(df, mode)
            st.session_state[sess_key] = df
            st.success(f"{len(df)} signals from {scan_source}.")
        else:
            st.warning("No qualifying intraday signals found.")
        return df if not df.empty else pd.DataFrame()

    df = st.session_state.get(sess_key)
    if df is None:
        df = load_intraday_latest()
        if df is not None and not df.empty:
            st.session_state[sess_key] = df
            st.caption(f"Showing last saved intraday scan results" + (f" — scanned {df.iloc[0]["scanned_at"]}" if "scanned_at" in df.columns and not df.empty else "") + ".")
    return df if df is not None and not df.empty else pd.DataFrame()


def _intraday_scanner_section(run_fn):
    st.warning(
        "⚠️ **Intraday data limitation:** Yahoo Finance provides 5-minute data with a **15–20 minute delay** "
        "and inconsistent volume accuracy. Signals here are directional and educational — "
        "**not suitable for live trading execution**. Always use a real-time data feed from your broker."
    )
    scan_list, scan_source = get_scan_list("intraday")
    breakdown = get_universe_breakdown("intraday")

    col1, col2, col3, col4 = st.columns([2, 1, 1, 1])
    with col1:
        mode = st.selectbox(
            "Scan Mode", INTRADAY_MODES,
            index=INTRADAY_MODES.index(INTRADAY_DEFAULT) if INTRADAY_DEFAULT in INTRADAY_MODES else 0,
            key="mode_intraday_main",
        )
    with col2:
        st.metric("Total Universe", breakdown["Total"])
    with col3:
        st.metric("US Stocks", breakdown["US"])
    with col4:
        st.metric("MY Stocks", breakdown["MY (Bursa)"])

    if st.button("▶ Run Intraday Scan", key="run_intraday_main", type="primary"):
        st.session_state["_id_run_trigger"] = True

    st.caption(
        f"Source: **{scan_source}** | Mode: {INTRADAY_MODE_DESC.get(mode, '')} | "
        f"US + Bursa Malaysia included"
    )

    df = _id_run_section(run_fn, mode, scan_list, scan_source)

    sub_tabs = st.tabs(["📋 Overview", "🔍 Signal Explorer", "🏆 Top Setups", "📅 Event Panel"])
    with sub_tabs[0]:
        _id_overview(df)
    with sub_tabs[1]:
        _id_explorer(df)
    with sub_tabs[2]:
        _id_top_setups(df)
    with sub_tabs[3]:
        _id_event_panel(df)


def _watchlist_settings_tab():
    st.header("⚙️ Settings & Complete Guide")
    st.caption("Configure your watchlist · understand every signal · learn how to use each scanner")

    # ── Watchlist Management ──────────────────────────────────────────────────
    st.subheader("📋 Your Watchlist")
    wl = load_watchlist()
    if wl:
        st.success(f"✅ Custom watchlist active — **{len(wl)} symbols**. All scanners will use this list instead of the default universe.")
    else:
        st.info("📡 No custom watchlist set. All scanners are automatically scanning their **built-in market universe** (hundreds of stocks). Add your own tickers below to focus only on stocks you care about.")

    from app.shared.universe import get_universe_breakdown
    id_bd = get_universe_breakdown("intraday")
    sw_bd = get_universe_breakdown("swing")
    lt_bd = get_universe_breakdown("longterm")
    from app.options_workstation.config import get_options_universe
    options_universe_count = len(get_options_universe())

    st.markdown("**Default universe size per scanner (when no custom watchlist is set):**")
    st.markdown(f"""
| Scanner | What it scans by default | US Stocks | MY (Bursa) | Total |
|---|---|---|---|---|
| ⚡ Intraday | Liquid large-caps + KLCI blue chips (active movers) | {id_bd['US']} | {id_bd['MY (Bursa)']} | **{id_bd['Total']}** |
| 📈 Swing | US growth + value names + liquid Malaysian stocks | {sw_bd['US']} | {sw_bd['MY (Bursa)']} | **{sw_bd['Total']}** |
| 💼 Long-Term | Full S&P 500 sectors + quality MY blue chips | {lt_bd['US']} | {lt_bd['MY (Bursa)']} | **{lt_bd['Total']}** |
| 🎯 Options | Full available US-listed universe; non-optionable/illiquid names are filtered out | {options_universe_count} | 0 | **{options_universe_count}** |
| 🔮 Predictive | Full built-in US universe by default; sector, curated, and custom scopes remain available | — | — | — |
    """)

    st.markdown("**Custom Watchlist** — override the defaults with your own list:")
    raw = st.text_area(
        "One ticker per line (US: AAPL, MY: 1155.KL). Leave empty to use market universe.",
        value="\n".join(wl),
        height=160,
        placeholder="AAPL\nMSFT\nNVDA\n1155.KL\n1023.KL",
    )
    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button("💾 Save Watchlist", type="primary"):
            new_wl = [s.strip().upper() for s in raw.splitlines() if s.strip()]
            save_watchlist(new_wl)
            st.success(f"Saved {len(new_wl)} symbols." if new_wl else "Watchlist cleared — scanners will use market universe.")
    with c2:
        if st.button("🔄 Reload from File"):
            st.rerun()
    with c3:
        if st.button("🗑️ Clear Watchlist"):
            save_watchlist([])
            st.success("Cleared. Scanners will use market universe.")

    # ── Price Alerts ──────────────────────────────────────────────────────────
    st.divider()
    st.subheader("🔔 Price Alerts")
    st.caption("Set price levels to watch — flagged automatically on next scan run")

    alerts_file = os.path.join(os.path.dirname(__file__), "alerts.json")
    def _load_alerts():
        try:
            with open(alerts_file) as f: return json.load(f)
        except Exception: return {}
    def _save_alerts(a):
        with open(alerts_file, "w") as f: json.dump(a, f, indent=2)

    alerts = _load_alerts()

    al1, al2, al3, al4 = st.columns([2, 1, 1, 1])
    with al1: alert_sym   = st.text_input("Ticker", placeholder="AAPL", key="alert_sym")
    with al2: alert_price = st.number_input("Price ($)", min_value=0.0, step=0.5, key="alert_price")
    with al3: alert_cond  = st.selectbox("Condition", ["above", "below"], key="alert_cond")
    with al4:
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("➕ Add Alert", key="add_alert"):
            if alert_sym.strip():
                alerts[alert_sym.strip().upper()] = {"price": alert_price, "condition": alert_cond}
                _save_alerts(alerts)
                st.success(f"Alert set: {alert_sym.upper()} {alert_cond} ${alert_price:.2f}")

    if alerts:
        st.markdown("**Active Alerts:**")
        to_remove = []
        for sym, cfg in alerts.items():
            col_s, col_c, col_r = st.columns([3, 4, 1])
            col_s.markdown(f"**{sym}**")
            col_c.markdown(f"Notify when price goes **{cfg['condition']}** ${cfg['price']:.2f}")
            if col_r.button("🗑️", key=f"del_alert_{sym}"):
                to_remove.append(sym)
        for sym in to_remove:
            del alerts[sym]
            _save_alerts(alerts)
            st.rerun()
    else:
        st.caption("No alerts set yet.")

    # ── Watchlist Groups ──────────────────────────────────────────────────────
    st.divider()
    st.subheader("📂 Watchlist Groups")
    st.caption("Organize your watchlist into named groups using `# [Group Name]` headers")

    group_example = """# [Tech Longs]
AAPL
MSFT
NVDA

# [Earnings Watch]
META
GOOGL

# [MY Positions]
1155.KL
5347.KL"""

    st.markdown("**Group format example:**")
    st.code(group_example, language="text")
    st.caption("All scanners will use all groups combined. Group names are for your reference only.")

    st.divider()
    st.subheader("💾 Last Saved Scan Results")
    for scanner_type, load_fn in [
        ("⚡ Intraday", load_intraday_latest),
        ("📈 Swing", load_swing_latest),
        ("💼 Long-Term", load_longterm_latest),
        ("🎯 Options", load_options_latest),
    ]:
        try:
            df = load_fn()
            if df is not None and not df.empty:
                st.markdown(f"**{scanner_type}**: {len(df)} results from last scan")
            else:
                st.markdown(f"**{scanner_type}**: no saved results yet — run a scan first")
        except Exception:
            st.markdown(f"**{scanner_type}**: no saved results yet")

    st.divider()

    # ── COMPLETE GUIDE ────────────────────────────────────────────────────────
    st.header("📖 Complete Guide — FinVision in Plain English")
    st.caption("No finance background required. Read what interests you.")

    # ── WHAT IS THIS ───────────────────────────────────────────────────────
    with st.expander("🔍 What is FinVision and what does it do?", expanded=True):
        st.markdown("""
FinVision is a **personal stock and options research platform**. It automatically scans
the full universe available to each scanner, runs stocks through scoring models, and surfaces
the most interesting ones — so you spend your time studying the best candidates instead
of scrolling through hundreds of tickers manually.

**It does NOT buy or sell anything for you.** Everything here is read-only research.
**It does NOT predict the future.** All outputs are starting points for your own analysis.

---

### The tabs — what each one does

| Tab | What it's for | Best for | Time horizon |
|---|---|---|---|
| ⚡ **Intraday** | Today's price movers — 5-minute charts | Active day traders | Minutes to hours |
| 📈 **Swing** | Multi-day setups with RS rank, stage, chart patterns | Short-term traders | 2 days – 3 weeks |
| 💼 **Long-Term** | Business quality, ROIC, Piotroski health score | Value/growth investors | 6 months – 3 years |
| 🎯 **Options** | Options contract screening — IV, liquidity | Options traders | Depends on DTE |
| 🇺🇸 **US Scanner** | Full US market scan (568+ stocks) | All users | Any timeframe |
| 🇲🇾 **MY Scanner** | Full Bursa Malaysia scan | Malaysian investors | Any timeframe |
| 📊 **Market Pulse** | Breadth %, sector rotation, macro ETFs | All users | Daily context |
| 📅 **Earnings** | Upcoming earnings calendar + beat/miss history | All traders | Next 30 days |
| 📰 **Latest News** | Current US/Malaysia business and ticker headlines with original sources | All users | Intraday to weekly |
| 💼 **Portfolio** | Holdings analysis — sector exposure, correlation, beta | Investors | Current |
| 🔬 **Stock Analysis** | Deep-dive on one stock with AI coach | Learning & research | Any timeframe |
| 🔮 **Predictive** | 11 forward-looking signals, CAN SLIM / SEPA presets | All traders | 2-5 trading days |
| 🧮 **Quant Lab** | Factor ranking, rolling signal validation, pairs trading, ML classifier, Kelly, regime, PEAD, squeeze | Advanced traders | All timeframes |
| ⚙️ **Settings** | Watchlist, alerts, groups, complete guide | Everyone | — |

> **Data comes from Yahoo Finance (free, may be delayed up to 15 minutes).
> Always verify with your broker before acting on any result.**
        """)

    with st.expander("🛡️ Risk Radar — Avoid for Now, alerts, history, and safer peers"):
        st.markdown("""
### What it does
Risk Radar appears in the **Today** tab and combines caution evidence from the latest
Intraday, Swing, Long-Term, Options Workstation, and US/MY Market Scanner results.
It is designed to answer: **“Which stocks need extra caution before I spend more time on them?”**

**Avoid for Now is not a sell signal or permanent blacklist.** A warning can disappear
when a later scan shows that liquidity, fundamentals, trend, event risk, or the overall
score has improved.

### Evidence that can trigger a warning

| Evidence | Why it matters |
|---|---|
| Explicit `AVOID`, `VALUE_TRAP_RISK`, or high-risk classification | A scanner has already identified a defined failure condition |
| Very low total score or D/IGNORE grade | Too few positive factors currently align |
| Poor option-chain liquidity or wide bid-ask spreads | Entry and exit prices may be unreliable or expensive |
| Negative profit margin or free cash flow | The business is currently consuming value or cash |
| Excessive debt outside financial companies | Balance-sheet stress can amplify downside |
| Earnings within seven days | A near event can invalidate normal price and volatility assumptions |
| Bearish trend | Adds supporting risk evidence, but never triggers Avoid for Now by itself |

Multiple scanners flagging the same ticker slightly increases its Risk Radar score.
This rewards corroboration without treating repeated data as separate proof.

### Severity
- **High** — strong or explicit avoid evidence; investigate before any new position.
- **Elevated** — multiple meaningful cautions are present.
- **Watch** — early caution evidence; monitor rather than treat as a hard exclusion.

### Risk alerts and history
FinVision saves one Risk Radar snapshot per day under `data/outputs/risk_radar/history.csv`.
The Today tab highlights newly warned stocks and names whose heuristic Caution Index worsened materially
versus the most recent earlier snapshot. After at least two daily snapshots, a history chart
shows how the number of High, Elevated, and Watch warnings changes over time.

### Safer same-sector comparison
Select any flagged ticker to see higher-scoring, currently unflagged companies from the
same sector and saved scan data. These are **research alternatives**, not automatic buys;
            compare valuation, business quality, liquidity, and upcoming events before deciding.
        """)

    with st.expander("🧪 Point-in-time and cost-aware validation — what is now recorded?"):
        st.markdown("""
### The purpose
A historical result is useful only if FinVision can show **what data was known, which code ran,
what assumptions were used, and whether the apparent profit survives realistic trading costs**.

### What FinVision now stores

| Record | Why it matters |
|---|---|
| Immutable scanner and option-chain snapshots | Preserves exactly what the app saw at capture time |
| `as_of_utc` and `available_at_utc` | Prevents a test from loading information before it was available |
| Content SHA-256 | Detects any changed snapshot contents |
| Validation universe and exact Close/Volume inputs | Makes a rolling validation run reproducible |
| Code fingerprint and full configuration | Identifies the implementation and assumptions behind a result |
| Trade and rejected-fill logs | Makes each simulated decision auditable |
| Experiment ID | Links all of the above into one registered run |

The local registry is stored under `data/validation/`. Quant Lab shows its latest experiments
and snapshots beneath Rolling Signal Validation.

### Cost and fill model
The result shown as **Avg Return** is net of configurable commission, half-spread, slippage,
and market impact on both entry and exit. Impact increases with the square root of the order's
share of average daily dollar volume (ADV). An order above the selected ADV participation limit
is rejected and logged instead of receiving an unrealistic fill. Annual borrow cost is supported
for short-side simulations.

### Honest limitation
`CAPTURED_AS_OF` means FinVision preserves the dataset **from the moment this version captures it**.
Yahoo does not provide certified reconstructed historical fundamentals, past index constituents,
delisted-stock universes, or historical option chains here. Therefore this foundation improves
reproducibility and prevents future leakage, but it does not by itself make the research
institutionally validated. That later step requires licensed point-in-time data, independent
model validation, broker/exchange execution calibration, and monitored paper/live trading.
        """)

    # ── SIGNAL QUALITY ─────────────────────────────────────────────────────
    with st.expander("📰 Latest News — sources, filters, and safe use"):
        st.markdown("""
### What it does
The Latest News tab combines current **US and Malaysia business headlines** with optional
news for your watchlist or up to 40 custom tickers. You can search by topic, select a
freshness window, and filter the loaded results by publisher or ticker.

### Sources and storage

| Feature | Behaviour |
|---|---|
| Broad market coverage | Google News Business RSS for the selected region |
| Ticker coverage | Yahoo ticker news plus a Google News ticker RSS search |
| Deduplication | Repeated article IDs and normalized duplicate headlines are removed |
| Failure isolation | One unavailable source is reported without discarding other feeds |
| Local output | Latest result is saved to `data/outputs/news/latest_news.csv` |
| Audit history | Every non-empty refresh is stored as a `CAPTURED_AS_OF` immutable snapshot |

FinVision retains only feed-provided headline metadata and short summaries. Use **Open original
article** to read the publisher's version. It does not copy full articles.

### How to use it professionally
Do not treat a headline as a trading signal. Verify the original publication time, identify
whether the information came from the company, a regulator, or commentary, and check whether
price already reacted. Rumours, syndicated duplicates, sponsored content, and old stories
republished with a new headline all require extra caution. The tab deliberately avoids automatic
bullish/bearish scoring because headline-only sentiment is too context-sensitive.
        """)

    with st.expander("⭐ What do Signal Quality A / B / C / D mean?"):
        st.markdown("""
Every stock gets a **score from 0 to 100**. The letter is a shortcut for that score.

| Grade | Score | Plain meaning |
|---|---|---|
| **A** | 80–100 | Multiple signals aligned. Worth serious research. |
| **B** | 65–79 | Most signals positive. A solid candidate. |
| **C** | 50–64 | Mixed — something is interesting but not everything lines up. |
| **D** | 0–49 | Too many weak signals. Skip for now. |

Think of it like a restaurant hygiene grade. **A grade does NOT mean the stock will go up.**
It means the data picture looks relatively clean compared to others in the scan.

Importantly, the score is **sector-calibrated**. A bank scoring 11% ROE is judged
differently from a software company scoring 11% ROE — because 11% ROE is excellent
for a bank but mediocre for software. The system knows the difference.
        """)

    # ── INTRADAY ───────────────────────────────────────────────────────────
    with st.expander("⚡ Intraday Scanner — how it works"):
        st.markdown("""
### What it does
The intraday scanner looks at **today's price action** across US and Bursa Malaysia stocks.
It identifies which stocks are making meaningful moves right now — gaps, volume spikes,
VWAP reclaims, and momentum breaks.

> ⚠️ **Important:** Yahoo Finance 5-minute data has a 15–20 minute delay and
> inconsistent volume accuracy. Use this tab for directional research,
> not live trading execution.

---

### The 8 setup types it finds

| Setup | What it means |
|---|---|
| **Opening Momentum** | Strong gap at open with early volume surge |
| **Gap and Go** | Gapping up with a catalyst — continuation expected |
| **Intraday Breakout** | Breaking above the intraday high or pre-market range with volume |
| **VWAP Reclaim** | Dipped below VWAP, now reclaiming it — potential long area |
| **Pullback Buy** | Healthy pullback to EMA9/EMA20 within an intraday uptrend |
| **Unusual Volume** | Relative volume spike — watch for direction |
| **Gap Fade Watch** | Gapping into resistance — potential short/fade candidate |
| **Event Driven** | Earnings or news today — elevated volatility expected |

---

### Key indicators explained

**Gap %** — How much the stock opened above or below yesterday's close.
A positive gap means the stock opened higher than it closed yesterday.
A large gap with volume often signals strong intent from buyers or sellers.

**Session return %** — The move from today's first intraday open to the latest
available 5-minute price. It is separate from Gap %, so the opening gap is not counted twice.

**Relative Volume (RV)** — Today's volume compared to the average.
RV of 2.0 means twice the normal number of shares are trading today.
High RV = more people are paying attention. Low RV = quiet, inconclusive.

**VWAP** — The average price of every trade today, weighted by how many shares.
Think of it as the "fair price" for the day.
Stocks above VWAP tend to attract more buyers. Below VWAP = sellers in control.

**RSI** — A momentum gauge from 0 to 100.
Above 70 = stock has moved a lot recently and may be stretched.
Below 30 = stock has dropped a lot and may bounce.
Around 50 = neutral.

---

### Scan modes
- **Balanced** — all setup types equally considered
- **Scalp** — ultra-short moves, tight signals, high relative volume priority
- **Momentum** — strong trend + high volume priority
- **Breakout** — intraday highs and gap continuation focus
        """)

    # ── SWING ──────────────────────────────────────────────────────────────
    with st.expander("📈 Swing Scanner — how it works"):
        st.markdown("""
### What it does
The swing scanner looks at **daily charts** across US and Bursa Malaysia stocks
to find setups for moves lasting 2 days to 3 weeks.
It combines trend analysis with volume confirmation and entry timing.

---

### The 6 setup types it finds

| Setup | What it means |
|---|---|
| **Breakout** | Price breaking above a multi-day high with volume — showing new strength |
| **Pullback** | Strong stock dipping to a moving average — potential better entry point |
| **Trend Continuation** | Already trending stock showing signs it will keep going |
| **Momentum** | Strongest recent performers with elevated volume |
| **Reversal Watch** | Stock that has been weak but is starting to stabilise |
| **Event Driven** | Earnings within 14 days — volatility expansion window |

---

### How the scoring works (6 dimensions)

**Trend score** — Is the stock above its 20-, 50-, and 200-day moving averages?
The golden cross (50-day above 200-day) is a strong positive signal.
A stock below all its moving averages scores very low here.

**Momentum score** — How strong is the recent price move?
20-day return, 60-day return, and RSI position all contribute.
A stock that has already run hard scores lower — less room left.

**Volume score** — Is trading activity above average?
A price move on 2× normal volume is more convincing than on 0.8× volume.

**Structure score** — How close is the stock to a clean entry area?
Near a 20-day high in a breakout mode = high score.
Pulling back to EMA21 in pullback mode = high score.

**Risk/Reward score** — Is the ATR (average daily move) manageable?
Stocks with enormous daily swings score lower. Breakout mode rewards nearby upside
room; pullback/reversal modes reward proximity to support and the 20-day low.

**Event score** — Is there an upcoming earnings announcement?
8–21 days before earnings = slight positive (catalyst window).
3 days or fewer before earnings = penalty (gap risk is too high).

---

### Scan modes
- **Balanced** — neutral mix of all six dimensions
- **Trend-follow** — heavier weight on trend and momentum
- **Pullback** — favours stocks pulling back to key support levels
- **Breakout** — prioritises stocks near their multi-day highs with volume
- **Reversal** — looks for oversold stocks stabilising near lows
        """)

    # ── LONG-TERM ──────────────────────────────────────────────────────────
    with st.expander("💼 Long-Term Scanner — how it works"):
        st.markdown("""
### What it does
The long-term scanner ignores daily price moves entirely and focuses on the
**underlying business quality** — is this a good company at a reasonable price?

It scans US and Bursa Malaysia stocks across all sectors and classifies each into
an investment bucket based on fundamentals.

---

### Investment buckets

| Bucket | What it means |
|---|---|
| **Value** | Trading cheap relative to earnings or assets |
| **Quality** | High profitability, strong returns, durable business model |
| **GARP** | Growth at a Reasonable Price — growing fast but not overpriced |
| **Dividend Income** | Meaningful yield with sustainable payout |
| **Compounder** | Quality + growth + reasonable valuation — built to compound over years |
| **Turnaround Watch** | Weak now but showing early signs of recovery |
| **Overvalued Caution** | Price appears high relative to fundamentals |

---

### Key numbers explained

**P/E Ratio (Price to Earnings)**
How much you pay for every $1 the company earns per year.
P/E of 15 = you pay $15 for each $1 of profit. Lower = cheaper, but context matters.
*Important: a software company at P/E 40 may be fair value; a bank at P/E 40 is expensive.*

**ROE (Return on Equity)**
How well the company uses shareholders' money to generate profit.
ROE of 20% = for every $100 invested, the company earns $20.
*Context matters: a bank at 12% ROE is excellent; a tech company at 12% is mediocre.*

**Free Cash Flow (FCF)**
The real cash the business generates after paying all its bills.
Earnings can be massaged with accounting. FCF is much harder to fake.
Positive, growing FCF = the business is genuinely healthy.

**Gross Margin**
What percentage of sales revenue remains after the direct cost of making the product.
Software gross margin is typically 70–80%. Retailers may be 20–30%.
*The right number depends entirely on the industry.*

**Debt/Equity (D/E)**
How much the company has borrowed compared to what shareholders own.
*Banks structurally carry very high D/E — this is normal and not a warning sign.
Utilities also carry more debt than average. The scanner accounts for this.*

---

### Why "what's good" depends on the sector

The scanner uses **sector-specific thresholds** rather than one universal standard:

| Metric | SaaS/Software | Bank | Utility | REIT |
|---|---|---|---|---|
| ROE "good" | 25%+ | 10%+ | 8%+ | 8%+ |
| Revenue growth "good" | 18%+ | 6%+ | 3%+ | 4%+ |
| Main valuation metric | P/E or P/S | **P/B** | P/E | Dividend yield |
| High D/E treated as... | Warning | Normal | Normal | Normal |

A bank with ROE 11% and D/E 800% is a healthy bank.
A software company with the same numbers is weak. The scanner knows the difference.

---

### Scan modes
- **Balanced** — equal weight across quality, growth, valuation, balance sheet
- **Value** — extra weight on valuation and balance sheet
- **Quality** — extra weight on ROE, margins, FCF
- **Growth** — extra weight on revenue and earnings growth
- **Dividend** — extra weight on yield and payout sustainability
        """)

    # ── OPTIONS ────────────────────────────────────────────────────────────
    with st.expander("🎯 Options Scanner — how it works"):
        st.markdown("""
### What it does
The Options Opportunity Scanner starts with the **full available US-listed universe**.
It checks which symbols actually have usable option chains, filters for liquid and
tradeable contracts, and scores each candidate based on risk/reward. Symbols without
options or with insufficient liquidity remain excluded from the qualified results.

Every qualified candidate can be selected above the results table or opened from its
research card. The **Analyze** button routes directly to the Single Stock Options Analyzer
and pre-fills the selected stock symbol for a deeper review.

> ⚠️ **Data notice:** Open interest and volume data reflects the **previous session's close**.
> Always verify contract liquidity with your broker in real time before trading.

---

### Options basics (if you're new)

**What is an option?**
Instead of buying a stock, you buy the *right* to buy or sell it at a fixed price
before a fixed date. You pay a small fee (the premium) for this right.

**Call option** — the right to BUY at the strike price.
Profit if the stock goes UP above the strike.

**Put option** — the right to SELL at the strike price.
Profit if the stock goes DOWN below the strike.

---

### Key terms

| Term | Plain English |
|---|---|
| **Strike** | The fixed price in the contract |
| **Expiry / DTE** | When the contract expires. DTE = days left. |
| **Premium** | What you pay upfront to hold the option |
| **IV (Implied Volatility)** | How expensive the option is — based on expected future movement |
| **Bid / Ask Spread %** | Gap between buy and sell price. Smaller = more liquid |
| **Moneyness %** | How far strike is from current stock price. 0% = at-the-money |

---

### The two scanner buckets

**HIGH_IV_SELL** — Options are expensive right now (IV > 50%).
Strategies like selling credit spreads or covered calls tend to work well here.
You collect premium upfront and profit if the stock stays in a range.

**LOW_IV_BUY** — Options are cheap right now (IV < 25%).
Buying calls or puts is more affordable. You pay less for the right to profit
from a directional move.

---

### How the score is calculated

| Factor | Weight | What it rewards |
|---|---|---|
| Stock liquidity | 15% | Liquid underlying stock and adequate market size |
| Option liquidity | 30% | Contract volume and open interest only |
| Spread quality | 20% | Tight bid-ask spread — scored separately, not double-counted |
| IV environment | 10% | Absolute IV usability; this is **not** IV Rank or IV Percentile |
| Trend | 15% | Clear bullish, bearish, or range context without extension |
| Event safety | 5% | More distance from a near-term earnings gap |
| Risk safety | 5% | Independent beta and extreme-IV caution |

---

### Scan modes
- **Seller mode** — ranks HIGH_IV_SELL contracts first
- **Buyer mode** — ranks LOW_IV_BUY contracts first
- **Balanced** — neutral ranking by total score

### Full-universe behavior
- Default scanner runs use every symbol in that scanner's available universe; they no longer silently stop at the first 40, 50, or 100 names.
- Blank ticker fields in PEAD, Short Squeeze, Magic Formula, Graham Number, and Dividend Quality scans also use their full applicable US universe.
- A custom ticker list or custom watchlist is an intentional focused scan and therefore remains supported.
- Full-universe scans take longer and can encounter Yahoo Finance rate limits. Saved results and caches allow later review.
        """)

    # ── US / MY MARKET SCANNER ─────────────────────────────────────────────
    with st.expander("🇺🇸🇲🇾 US Scanner & MY Scanner — how they work"):
        st.markdown("""
### What they do
These two scanners run a **full market scan** — not just a watchlist —
across the entire US stock market or all of Bursa Malaysia.
They rank every stock, detect sector trends, and surface the most interesting names.

The two scanners are **completely independent**. Scanning one does not affect the other.

---

### Why two separate tabs?
Yahoo Finance fetches are slow. Scanning 200+ tickers takes 5–15 minutes.
By splitting US and MY into separate tabs, you can:
- Run only the market you care about
- See results faster
- Keep MY results visible while you re-run the US scan

---

### Scoring dimensions

The eight positive dimensions sum to 100%; the separate 10% risk term is a downside penalty.

| Dimension | Weight | What it measures |
|---|---|---|
| Quality | 20% | ROE, profit margin, free cash flow |
| Valuation | 20% | P/E, P/B, P/S, PEG — sector-calibrated |
| Growth | 15% | Revenue + earnings growth — lower bar for stable sectors |
| Trend | 15% | Price vs SMA50/200, RSI, 20-day return |
| Momentum | 10% | Short-term price strength, volume ratio, proximity to high |
| Dividend | 5% | Yield and payout sustainability |
| Sector Strength | 10% | How the whole sector is performing |
| Unusual Activity | 5% | Volume spikes and large moves; bearish moves get reduced positive credit |
| Risk (penalty) | 10% | Independent subtraction for overvaluation, overbought RSI, weak FCF |

---

### 8 alert categories

| Alert | What it means |
|---|---|
| **QUALITY_COMPOUNDER_WATCH** | High overall score — strong across most dimensions |
| **QUALITY_PULLBACK** | Quality stock that has pulled back to a better study area |
| **BREAKOUT_WATCH** | Moving above a recent range on elevated volume |
| **MOMENTUM_WATCH** | Strong recent price performance continuing |
| **VALUE_WATCH** | Looks cheap relative to quality fundamentals |
| **DIVIDEND_QUALITY_WATCH** | Meaningful yield with sustainable payout |
| **UNUSUAL_ACTIVITY** | Volume spike or large gap — something is happening |
| **VALUE_TRAP_RISK** | Looks cheap, but has fundamental problems — be careful |
| **CAUTION_ALERT** | Low score across multiple dimensions |

---

### Sector rotation
After the scan, the system groups stocks by sector and ranks which sectors are
strongest right now. A "LEADING" sector means most stocks in it are above their
50-day average and showing positive recent returns.
The scanner then performs a second scoring pass so the actual sector score—not a
neutral placeholder—is included in every final total.

---

### Data limitations for MY (Bursa) stocks
- Sector and industry data from Yahoo Finance is often incomplete for Malaysian stocks
- The scanner fills in missing sector information from a curated internal map
- Some Bursa stocks have limited coverage — treat MY alerts as lower-confidence than US
        """)

    # ── STOCK ANALYSIS ─────────────────────────────────────────────────────
    with st.expander("🔬 Stock Analysis — Learning Coach vs Professional Research"):
        st.markdown("""
### What it does
This tab lets you analyse **one stock at a time** in depth.
It has two modes — choose based on your experience level.

---

### 🎓 Learning Coach mode

**Who it's for:** Beginners, students, anyone building their first investing knowledge.

**What it does:**
For every section (business overview, price trend, financials, valuation),
the Coach explains:
1. **The raw data** — the actual numbers
2. **What it means** — in plain English with analogies
3. **Why it matters** — why investors care about this metric
4. **Coaching questions** — things to think about before going further

**Example — Profit Margin:**
> *"For every $100 this company earns in sales, it keeps $18 as profit.
> That means costs like salaries, rent, and materials take up $82.
> A company that keeps more profit usually has a stronger business model."*

**It never says "buy" or "sell."** It helps you ask better questions.

---

### 📑 Professional Research mode

**Who it's for:** Experienced investors who want a full structured write-up.

**What it does:**
Generates a sell-side style equity research note covering:

| Section | What's in it |
|---|---|
| Executive Summary | One-page overview of the investment case |
| Business Overview | What the company does and how it earns |
| Price & Trend | Technical analysis with indicators |
| Financial Review | Revenue, margins, growth, cash flow |
| Balance Sheet | Debt, liquidity, financial strength |
| Valuation | P/E, PEG, P/B, analyst targets |
| Peer Comparison | How it stacks up against competitors |
| SEC Filings | Links to latest 10-K, 10-Q, 8-K (US stocks only) |
| SWOT | Strengths, Weaknesses, Opportunities, Threats |
| Scenarios | Bull / Base / Bear case analysis |
| Conclusion | Research rating and recommended next action |

**Exports:** Markdown report, plain text, CSV snapshot — all saved locally.

---

### Research modes (Professional only)
- **Balanced** — equal weight across all dimensions
- **Value** — extra emphasis on cheap valuation and balance sheet
- **Quality** — extra emphasis on profitability and business resilience
- **Growth** — extra emphasis on revenue growth and scalability
- **Research** — most narrative-heavy, balanced explanation focus
        """)

    # ── PREDICTIVE SCANNER GUIDE ───────────────────────────────────────────
    with st.expander("🔮 Predictive Scanner — how it works"):
        st.markdown("""
### What it does
The Predictive Scanner looks for stocks that show early technical setup evidence.
It checks 11 indicators and gives each stock a **Setup Evidence Index** from 0–100.
Correlated signals are grouped and capped so they are not repeatedly counted.

It focuses on the **next 2–5 trading days** — not months, not years.

---

### The 6 Setup Types (what they mean)

| Setup | Plain English | What to do |
|---|---|---|
| 🚀 **Breaking Out** | Price just burst above resistance with high volume — buyers in control | Research whether volume holds into the close. |
| 🎯 **Pre-Breakout** | Price coiling in a tight range, momentum building — spring about to release | Wait for actual break with volume before entering. |
| 📈 **Momentum** | Moving averages aligned bullish, stock leading market | Enter on 1-2 day pullback to EMA9. |
| 🔄 **Bounce Setup** | Oversold and showing signs of recovery | Wait for next green candle above support to confirm. |
| 🤫 **Accumulation** | Smart money buying quietly while price is flat | Wait for breakout trigger. Don't rush. |
| 👁️ **Watchlist** | Not enough signals yet | Check back next day. |

---

### The 11 Signals (and what they actually mean)

**Technical indicators check specific mathematical conditions in the price and volume data.
Each one is worth different points. The total determines the score.**

1. **EMA Cross (20 pts)** — The 9-day moving average crossed above the 21-day average within the last 3 days. This is the earliest sign that short-term buyers are stronger than medium-term sellers.

2. **MACD Cross (15 pts)** — The MACD momentum line crossed above its signal line. Think of it like a car going from decelerating to accelerating — buying force is building.

3. **Volume Surge (15 pts)** — Today's volume is 2× or more the 20-day average, AND the price is near its recent high. Large buyers stepping in at resistance with conviction.

4. **BB Squeeze Breakout (12 pts)** — The Bollinger Bands (price range) were very narrow (stock coiling), and are now expanding upward. Compressed energy releasing.

5. **ADX DI Cross (10 pts)** — The buyers line (+DI) crossed above the sellers line (-DI) while the trend is meaningful (ADX > 20). Power balance shifting to buyers.

6. **RS Leader (10 pts)** — The stock gained 3%+ more than the S&P 500 (SPY) over the past 20 days. Leaders tend to keep leading.

7. **OBV Accumulation (10 pts)** — The On-Balance Volume (cumulative buy/sell volume) is rising while the price is flat. Quiet institutional buying.

8. **RSI Recovery (8 pts)** — RSI was below 35 (oversold) within the past week and is now recovering above it. Selling exhaustion turning to buying.

9. **Support Bounce (8 pts)** — Price touched the 20-day or 50-day moving average and bounced at least 0.5%. Key support level is being defended by buyers.

10. **Stoch Cross Up (5 pts)** — The Stochastic oscillator crossed upward from the oversold zone. Another oversold recovery signal, less powerful than RSI.

11. **BB Squeeze Setup (3 pts)** — Bands are still tight but haven't broken yet. A coiling spring — big move coming, direction not yet confirmed.

---

### How to use the Scan Scope selector

| Scope | Tickers | Time | Best for |
|---|---|---|---|
| Curated | 30 stocks | ~15 seconds | Quick daily check on most-watched names |
| By Sector | 20–65 per sector | ~1-2 minutes | Focused sector rotation analysis |
| Full US Market | ~570 stocks | ~20-30 minutes | Weekend deep scan — full S&P 500 + growth names |
| Custom | Your list | Varies | Your personal watchlist |

---

### Trade setup numbers

The stop loss and targets are calculated using **ATR (Average True Range)** — the average daily price movement.

- **Stop loss** = 1.5× ATR below your entry. Gives the stock room to breathe without cutting you on normal noise.
- **Target 1R** = 1.5× ATR above entry. Same distance above as the stop is below = 1:1 risk/reward.
- **Target 2R** = 3× ATR above entry = 2:1 risk/reward. This is the minimum recommended for swing trades.

> **Position sizing:** On a $10,000 account risking 1% per trade ($100), buy as many shares as you can while keeping your stop loss loss ≤ $100. The table shows this automatically.
        """)

    # ── STEP BY STEP GUIDE ─────────────────────────────────────────────────
    with st.expander("🚀 Step-by-step: How to use FinVision as a daily workflow"):
        st.markdown("""
### Suggested daily workflow (30 minutes or less)

---

#### Morning (before market open) — 10 minutes
**Goal:** Know what to watch before the day starts.

1. Open **🔮 Predictive** tab → Run a **Curated scan** (15 seconds)
2. Look for **Breaking Out** or **Pre-Breakout** setups with score above 50
3. Note the stop loss and target levels for your top 3 candidates
4. Cross-check: is the SPY 20-day return positive? (shown in benchmarks). If negative, be more selective.

---

#### Midweek (2-3x per week) — 15 minutes
**Goal:** Find swing setups for the next 3-10 days.

1. Open **📈 Swing** tab → Run in **Balanced** mode (or Breakout mode if market is trending)
2. Filter results to **Signal Quality A or B** only
3. Pick top 5 candidates, expand their setup cards to read thesis and trade note
4. Check if any have earnings in the next 7 days (Event Panel tab) — avoid those

---

#### Weekend (Sunday) — 20 minutes
**Goal:** Prepare for the week. Find the best stocks across the whole market.

1. Open **🔮 Predictive** tab → Run **Full US Market** scan
2. Look at which **sector** produces the most setups. This tells you where the market's momentum is.
3. Open **🇺🇸 US Scanner** → Run it for a full picture of quality + value names
4. Open **💼 Long-Term** tab → Run it once a month (or after earnings season) to update your investable universe

---

#### When you find an interesting stock — 5 minutes
**Goal:** Validate before committing money.

1. Go to **🔬 Stock Analysis** tab → Enter the ticker
2. If you're still learning: choose **Learning Coach** mode and read the explanations
3. If experienced: choose **Professional Research** mode for the full report
4. Check: is there an earnings date coming up within 14 days? If yes, wait or reduce size.
5. Set your stop loss (from the Predictive or Swing scanner) BEFORE entering the trade

---

### Common mistakes to avoid

❌ **Don't chase a score of 30 because there's nothing better** — 30 means weak signals. Wait for 50+.

❌ **Don't ignore the earnings date** — The biggest source of gap losses in swing trading is being long a stock that misses earnings. Check the Event Panel.

❌ **Don't skip the stop loss** — Every trade in this scanner comes with a pre-calculated stop. Use it.

❌ **Don't treat Signal A as a guaranteed winner** — A grade means the technical picture is clean. It doesn't mean the stock will go up.

❌ **Don't scan MY (Bursa) stocks expecting the same data quality as US** — Yahoo Finance coverage of Malaysian stocks is thinner. Treat MY signals as lower confidence.

✅ **Do use multiple scanners together** — A stock appearing in both the Predictive Scanner (short-term) and the Swing Scanner (medium-term) with a high score in both is much stronger than one that only appears in one.

✅ **Do look at the market context first** — If SPY is down 7% in 20 days, fewer long setups will work. Adjust your expectations.
        """)

    # ── SECTOR-AWARE SCORING ───────────────────────────────────────────────
    with st.expander("🏦 Why does the same score mean different things for different sectors?"):
        st.markdown("""
This is one of the most important concepts in the system.

**The problem with one-size-fits-all scoring:**
If you use the same thresholds for every company, you get absurd results:
- A bank with 11% ROE scores "mediocre" — but 11% ROE is actually excellent for a bank
- A utility growing at 4% per year scores "low growth" — but 4% is great for a regulated utility
- A REIT with 90% payout ratio gets flagged as "dangerous" — but REITs are legally required to pay out 90%+

**The fix: sector-specific thresholds**

The system uses 14 different scoring profiles, one for each sector type.
Here are the key differences:

| What changes | Why it changes |
|---|---|
| ROE threshold | Banks target 10–14% ROE; software companies target 25%+ |
| Revenue growth threshold | Utilities at 3% are healthy; SaaS at 3% is struggling |
| PE reference point | Software P/E 40 is fair; bank P/E 40 is expensive |
| Primary valuation metric | Banks use Price/Book; SaaS uses Price/Sales |
| D/E scoring | Banks/REITs skip D/E entirely — their leverage is structural |
| Dividend expectations | Utilities, REITs, Telecom: dividends are expected and rewarded more |
| Growth weight | Utilities weight growth at 40% of normal — slow growth is fine |
| Stability bonus | Utilities +10pts, REITs +8pts, Telecom +5pts — for reliability |
| Payout ratio | REITs: 95% payout is fine (they must by law). Others: 75% max |

**Result:** A utility scoring 60 is genuinely a better utility than one scoring 40.
A bank scoring 60 is genuinely a better bank than one scoring 40.
Comparing a bank's score to a software company's score is less meaningful.
        """)

    # ── SCORING EXPLAINED ──────────────────────────────────────────────────
    with st.expander("🧮 How are the scores calculated? (detailed)"):
        st.markdown("""
### Intraday Scanner — 6 dimensions

| Dimension | What it measures | Example |
|---|---|---|
| Momentum | Gap %, session return, RSI | Gap and open-to-latest move are measured separately |
| Volume | Relative volume vs 20-day average | 2.5× normal volume → high score |
| Structure | Position vs VWAP, intraday high | Stock near day high above VWAP → high |
| Trend | Above SMA20 and SMA50? | Both green → higher score |
| Execution | How close to an ideal entry area? | Near EMA9 support → high |
| Event | Days to next earnings | 5 days away → penalty |

---

### Swing Scanner — 6 dimensions

| Dimension | What it measures |
|---|---|
| Trend | Above SMA20, SMA50, SMA200? Golden cross? |
| Momentum | 20-day and 60-day returns, RSI |
| Volume | Volume ratio vs 20-day average |
| Structure | Distance from 20-day high, position vs SMA |
| Risk/Reward | ATR vs price, distance from 20-day low |
| Event | Days to earnings (8–21 days = positive; <3 days = penalty) |

---

### Long-Term Scanner — 6 dimensions

| Dimension | What it measures |
|---|---|
| Valuation | P/E, forward P/E, P/B, P/S, PEG, EV/EBITDA — sector-calibrated |
| Quality | ROE, operating margin, profit margin — sector-calibrated |
| Growth | Revenue growth and earnings growth only |
| Balance Sheet | D/E, current ratio, net cash position, FCF |
| Shareholder Return | Dividend yield and payout sustainability |
| Event | Earnings proximity |

---

### Options Scanner — 7 independent factors

| Factor | Weight |
|---|---|
| Stock liquidity | 15% |
| Option liquidity (volume + OI) | 30% |
| Bid-ask spread | 20% |
| Absolute IV environment | 10% |
| Trend context | 15% |
| Event safety | 5% |
| Risk safety | 5% |

---

### Market Scanner (US / MY) — 9 dimensions

| Dimension | Weight | Notes |
|---|---|---|
| Quality | 20% | Sector-calibrated ROE and margin thresholds |
| Valuation | 20% | Sector-calibrated PE, P/B, P/S |
| Growth | 15% | Adjusted by sector growth weight multiplier |
| Trend | 15% | Universal — chart is chart |
| Momentum | 10% | Short-term price and volume strength |
| Dividend | 5% | More credit for sectors where dividends are expected |
| Sector Strength | 10% | How the whole sector is doing |
| Unusual Activity | 5% | Volume spikes and large moves; downside activity is not rewarded equally |
| Risk | 10% | Subtracted from total — penalises stretched valuation, overbought RSI |

Scores with incomplete core data are pulled toward 50 and display a completeness/confidence label.
Missing fundamentals are neutral—not zero, cheap, safe, or a passed health check.

The **Today → Score Quality Diagnostics** panel audits saved results for missing scores,
weak dispersion, saturation near 0/100, low score resolution, and component correlations ≥ 0.85.
These are structural checks; historical usefulness must be assessed separately in Quant Lab.
        """)

    # ── GLOSSARY ───────────────────────────────────────────────────────────
    with st.expander("📚 Complete Glossary — every term explained"):
        st.markdown("""
**Price & Chart terms**

| Term | Plain English |
|---|---|
| **Ticker / Symbol** | Short code for a stock (AAPL = Apple, 1155.KL = Maybank) |
| **Bullish** | Expecting the price to go up |
| **Bearish** | Expecting the price to go down |
| **Breakout** | Price moving above a key resistance level — a sign of strength |
| **Pullback** | A temporary dip within an uptrend — can be a good entry area |
| **Volume** | How many shares traded. High volume = more conviction behind the move |
| **Relative Volume** | Today's volume vs the 20-day average. 2× = twice as busy as usual |
| **Gap** | When a stock opens significantly higher or lower than yesterday's close |
| **VWAP** | Volume Weighted Average Price — today's "fair value" line |
| **SMA / EMA** | Moving averages — smoothed price trend lines over N days |
| **Golden Cross** | 50-day SMA crosses above 200-day SMA — bullish long-term signal |
| **RSI** | Relative Strength Index — momentum gauge 0–100 |
| **ATR** | Average True Range — typical daily price movement size |
| **Support** | A price level where buyers tend to step in — acts like a floor |
| **Resistance** | A price level where sellers tend to appear — acts like a ceiling |

---

**Fundamental terms**

| Term | Plain English |
|---|---|
| **P/E** | Price divided by earnings — how expensive the stock is vs its profit |
| **Forward P/E** | P/E using next year's estimated earnings |
| **PEG** | P/E adjusted for growth rate. Under 1 = potentially good value |
| **P/B** | Price divided by book value. Most useful for banks |
| **P/S** | Price divided by revenue. Most useful for unprofitable growth companies |
| **EV/EBITDA** | Enterprise value vs operating earnings — useful for comparing leveraged companies |
| **ROE** | Return on Equity — how efficiently the company earns with shareholders' money |
| **ROA** | Return on Assets — similar to ROE but includes debt |
| **Gross Margin** | % of revenue remaining after direct production costs |
| **Operating Margin** | % of revenue after production AND operating costs |
| **Profit Margin** | % of revenue remaining as net profit |
| **FCF** | Free Cash Flow — real cash left after running the business |
| **D/E** | Debt-to-Equity — leverage ratio. High D/E = more borrowed money |
| **Current Ratio** | Short-term assets vs short-term liabilities. Above 1 = can pay near-term bills |
| **Dividend Yield** | Annual dividend as % of share price |
| **Payout Ratio** | % of earnings paid out as dividends |
| **EPS** | Earnings Per Share — profit divided by number of shares |

---

**Options terms**

| Term | Plain English |
|---|---|
| **Call** | Right to BUY at a fixed price — profits when stock rises |
| **Put** | Right to SELL at a fixed price — profits when stock falls |
| **Strike** | The fixed buy/sell price in the contract |
| **Expiry / DTE** | When the contract ends. DTE = Days To Expiration |
| **Premium** | The price you pay to buy an option |
| **IV** | Implied Volatility — how expensive options are based on expected movement |
| **IV Crush** | IV collapses after earnings — option buyers beware |
| **OI** | Open Interest — total outstanding contracts. Higher = more liquid |
| **Moneyness** | How far the strike is from the current stock price |
| **Spread %** | Gap between bid and ask as %. Smaller = tighter, better to trade |

---

**Research terms**

| Term | Plain English |
|---|---|
| **Setup** | A combination of signals that historically precedes a price move |
| **Signal Regime** | What type of market condition the scanner detected |
| **Thesis** | The reasoning behind why a stock looks interesting |
| **SWOT** | Strengths / Weaknesses / Opportunities / Threats — a structured analysis framework |
| **Sector Profile** | The scoring calibration applied based on the company's industry |
| **Alert Category** | The type of opportunity the scanner detected (breakout, pullback, value, etc.) |
| **Catalyst** | An event that could move the stock significantly (earnings, product launch, news) |
        """)

    # ── DATA LIMITATIONS ──────────────────────────────────────────────────
    with st.expander("⚠️ Data limitations — what you need to know"):
        st.markdown("""
All data in FinVision comes from **Yahoo Finance (yfinance)** — a free public data source.
This means there are real limitations you should understand before acting on anything.

---

**Delays**
- **Intraday data:** 15–20 minute delay. Never use for live order execution.
- **Daily prices:** Usually updated within minutes of market close.
- **Fundamental data (P/E, ROE, margins):** Updated quarterly. May be 1–3 months old.
- **Option chain data:** Reflects the previous session's close, not live.

---

**Accuracy issues**
- Earnings dates are approximate. Verify with the company's investor relations page or your broker.
- Some Bursa Malaysia (MY) stocks return incomplete fundamental data.
- Dividend data can be stale or missing for smaller companies.
- Free cash flow is not reported for banks — the scanner uses a neutral fallback.
- Option volume/OI can be slightly off due to settlement timing.

---

**What this means for you**
- Use FinVision to **identify candidates to research further** — not to make final decisions.
- Always cross-check any signal with your broker's live data.
- Always read the company's actual financial statements before investing.
- Nothing here is financial advice.

---

**Future improvements planned**
- Polygon.io or Alpaca integration for real-time US data
- Bursa Malaysia official data feed
- Broker API integration for live pricing
        """)

    # ── DISCLAIMER ─────────────────────────────────────────────────────────
    st.divider()
    st.warning(
        "**Disclaimer:** FinVision is a personal research and learning tool. "
        "All data is sourced from Yahoo Finance (free tier) and may be delayed, incomplete, or inaccurate. "
        "Nothing on this platform constitutes financial advice. "
        "Past performance of any indicator or signal does not guarantee future results. "
        "Always conduct your own independent research and consult a licensed financial adviser "
        "before making any investment decision."
    )


# ─── Inline Chart Renderer ───────────────────────────────────────────────────

def _render_inline_chart(symbol: str, period: str = "6mo"):
    """Candlestick chart with SMA20/50/200, BB, MACD and volume — rendered in Streamlit."""
    from app.shared.data_sources import get_daily_history
    import numpy as np

    with st.spinner(f"Loading chart for {symbol}..."):
        df = get_daily_history(symbol, period=period)

    if df is None or df.empty:
        st.warning(f"No chart data for {symbol}")
        return

    close = df["Close"]
    sma20 = close.rolling(20).mean()
    sma50 = close.rolling(50).mean()
    sma200 = close.rolling(200).mean()
    std   = close.rolling(20).std(ddof=0)
    bb_u  = sma20 + 2 * std
    bb_l  = sma20 - 2 * std
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd  = ema12 - ema26
    macd_sig = macd.ewm(span=9, adjust=False).mean()
    macd_hist = macd - macd_sig

    vol_colors = ["#ef4444" if df["Close"].iloc[i] < df["Open"].iloc[i] else "#22c55e"
                  for i in range(len(df))]
    hist_colors = ["#22c55e" if v >= 0 else "#ef4444" for v in macd_hist]

    fig = make_subplots(rows=3, cols=1, shared_xaxes=True,
                        row_heights=[0.60, 0.20, 0.20], vertical_spacing=0.03)

    # Candlestick
    fig.add_trace(go.Candlestick(x=df.index, open=df["Open"], high=df["High"],
                                  low=df["Low"], close=df["Close"], name="Price",
                                  increasing_line_color="#22c55e", decreasing_line_color="#ef4444"),
                  row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=sma20, name="SMA20", line=dict(color="#3b82f6", width=1.2)), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=sma50, name="SMA50", line=dict(color="#f59e0b", width=1.2)), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=sma200, name="SMA200", line=dict(color="#ef4444", width=1.2)), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=bb_u, name="BB Upper",
                              line=dict(color="rgba(150,150,150,0.5)", width=1, dash="dot")), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=bb_l, name="BB Lower",
                              line=dict(color="rgba(150,150,150,0.5)", width=1, dash="dot"),
                              fill="tonexty", fillcolor="rgba(150,150,150,0.07)"), row=1, col=1)
    # Fibonacci retracement levels (auto-detected swing high/low)
    try:
        hi = float(df["High"].max())
        lo = float(df["Low"].min())
        x_vals = [df.index[0], df.index[-1]]
        fib_data = [
            (0.236, "#c084fc", "Fib 23.6%"),
            (0.382, "#818cf8", "Fib 38.2% ★"),
            (0.500, "#f59e0b", "Fib 50.0%"),
            (0.618, "#818cf8", "Fib 61.8% ★"),
            (0.786, "#c084fc", "Fib 78.6%"),
        ]
        for pct, col, lbl in fib_data:
            level = hi - pct * (hi - lo)
            fig.add_trace(go.Scatter(
                x=x_vals, y=[level, level], name=lbl,
                line=dict(color=col, width=0.9, dash="dot"),
                showlegend=False,
                hovertemplate=f"{lbl}: ${level:.2f}<extra></extra>",
            ), row=1, col=1)
    except Exception:
        pass
    # Volume
    fig.add_trace(go.Bar(x=df.index, y=df["Volume"], name="Vol",
                          marker_color=vol_colors, opacity=0.6), row=2, col=1)
    # MACD
    fig.add_trace(go.Scatter(x=df.index, y=macd, name="MACD", line=dict(color="#3b82f6", width=1)), row=3, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=macd_sig, name="Signal", line=dict(color="#f59e0b", width=1)), row=3, col=1)
    fig.add_trace(go.Bar(x=df.index, y=macd_hist, name="Histogram", marker_color=hist_colors, opacity=0.7), row=3, col=1)

    fig.update_layout(
        title=f"{symbol} — {period} Daily",
        template="plotly_dark",
        height=580,
        showlegend=True,
        xaxis_rangeslider_visible=False,
        margin=dict(l=40, r=20, t=40, b=20),
        paper_bgcolor="#0f1117",
        plot_bgcolor="#161b27",
        font=dict(color="#cccccc", size=11),
        legend=dict(orientation="h", y=1.02, bgcolor="rgba(0,0,0,0)", font=dict(size=10)),
    )
    for axis in ["xaxis", "xaxis2", "xaxis3", "yaxis", "yaxis2", "yaxis3"]:
        fig.update_layout(**{axis: dict(showgrid=True, gridwidth=1, gridcolor="rgba(80,80,80,0.3)")})

    st.plotly_chart(fig, use_container_width=True)


# ─── Market Pulse Tab ─────────────────────────────────────────────────────────

def _market_pulse_tab():
    st.caption("Before acting, check major US macro releases: [FOMC](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm), [CPI/jobs](https://www.bls.gov/schedule/), and [GDP/spending](https://www.bea.gov/news/schedule). High-impact releases can invalidate normal technical levels.")
    from app.shared.market_breadth import (
        compute_breadth, compute_sector_rotation, get_macro_snapshot, US_BREADTH_SAMPLE
    )

    st.markdown("### 📊 Market Pulse")
    st.caption("Macro context · Market breadth · Sector rotation · All in one view")

    col_run, _ = st.columns([2, 5])
    with col_run:
        run_btn = st.button("▶ Refresh Market Pulse", key="run_breadth", type="primary", use_container_width=True)

    if run_btn:
        with st.spinner("Fetching market data..."):
            macro  = get_macro_snapshot()
            sector = compute_sector_rotation()
            breadth_progress = st.progress(0, "Computing breadth...")
            breadth = compute_breadth(US_BREADTH_SAMPLE, period="60d")
            breadth_progress.progress(100, "Done.")
        st.session_state["_breadth_macro"]   = macro
        st.session_state["_breadth_sector"]  = sector
        st.session_state["_breadth_data"]    = breadth

    macro   = st.session_state.get("_breadth_macro")
    sector  = st.session_state.get("_breadth_sector")
    breadth = st.session_state.get("_breadth_data")

    if not macro and not breadth:
        st.info("Click **▶ Refresh Market Pulse** to load live market context.")
        return

    # ── Macro snapshot ──────────────────────────────────────────────────────
    if macro:
        st.markdown("#### Macro Snapshot")
        cols = st.columns(len(macro))
        for col, m in zip(cols, macro):
            c1 = "#00e676" if m["chg_1d"] >= 0 else "#ef4444"
            col.markdown(
                f"<div style='background:#1e1e2e;border-radius:8px;padding:10px;text-align:center'>"
                f"<div style='color:#888;font-size:11px'>{m['name']}</div>"
                f"<div style='font-size:16px;font-weight:bold;color:white'>{m['price']:.2f}</div>"
                f"<div style='color:{c1};font-size:12px'>{m['chg_1d']:+.2f}%</div>"
                f"<div style='color:#666;font-size:11px'>20d: {m['chg_20d']:+.1f}%</div>"
                f"</div>", unsafe_allow_html=True
            )

    st.divider()

    # ── Breadth metrics ─────────────────────────────────────────────────────
    if breadth:
        st.markdown("#### Market Breadth")
        pct50  = breadth.get("pct_above_50", 0)
        pct200 = breadth.get("pct_above_200", 0)
        ad     = breadth.get("ad_ratio", 1)
        nh     = breadth.get("new_highs", 0)
        nl     = breadth.get("new_lows", 0)

        def _health(v):
            return "🟢" if v >= 60 else "🟡" if v >= 40 else "🔴"

        b1, b2, b3, b4, b5 = st.columns(5)
        b1.metric("% Above SMA50",  f"{pct50:.0f}%",  f"{_health(pct50)} breadth",
                  help="If >60% of stocks are above SMA50, the market is healthy. Below 40% = dangerous.")
        b2.metric("% Above SMA200", f"{pct200:.0f}%", f"{_health(pct200)} trend",
                  help=">60% = long-term bull market. <40% = bear market territory.")
        b3.metric("A/D Ratio",      f"{ad:.2f}",
                  help="Advance/Decline. >1 = more stocks rising than falling today.")
        b4.metric("New Highs",      nh, help="Stocks within 3% of 52-week high.")
        b5.metric("New Lows",       nl, help="Stocks within 3% of 52-week low.")

        # Visual breadth bar
        st.markdown(f"""
        <div style='margin:8px 0'>
          <div style='color:#888;font-size:11px;margin-bottom:4px'>SMA50 Breadth — {pct50:.0f}% of market above their 50-day average</div>
          <div style='background:#2a2a2a;border-radius:4px;height:12px;overflow:hidden'>
            <div style='background:{"#22c55e" if pct50>60 else "#f59e0b" if pct50>40 else "#ef4444"};
                        width:{pct50}%;height:100%'></div>
          </div>
        </div>
        """, unsafe_allow_html=True)

        # Market regime
        if pct50 >= 70: regime = ("🐂 Strong Bull Market", "#22c55e", "Most stocks above SMA50. Breakout and momentum strategies work best.")
        elif pct50 >= 50: regime = ("📈 Healthy Bull Market", "#40c4ff", "Majority above SMA50. Normal conditions — all strategies applicable.")
        elif pct50 >= 30: regime = ("⚠️ Choppy / Distribution", "#f59e0b", "Mixed signals. Be selective. Tighten stops. Prefer quality over momentum.")
        else: regime = ("🐻 Bear Market / Correction", "#ef4444", "Most stocks below SMA50. Only highest-RS stocks viable. Reduce exposure.")
        st.markdown(f"<div style='padding:10px;border-radius:8px;border-left:3px solid {regime[1]};background:#1e1e2e'>"
                    f"<b style='color:{regime[1]}'>{regime[0]}</b><br>"
                    f"<span style='color:#aaa;font-size:13px'>{regime[2]}</span></div>", unsafe_allow_html=True)

    st.divider()

    # ── Sector Rotation ─────────────────────────────────────────────────────
    if sector is not None and not sector.empty:
        st.markdown("#### Sector Rotation Heatmap")
        st.caption("Color = 20-day return. Green = leading. Red = lagging.")

        col_view = st.selectbox("View by", ["20D%", "5D%", "60D%", "1D%"], key="breadth_view")

        sector_sorted = sector.sort_values(col_view, ascending=False)

        # Plotly heatmap
        heat_fig = go.Figure(go.Bar(
            x=sector_sorted["Sector"],
            y=sector_sorted[col_view],
            text=[f"{v:+.1f}%" for v in sector_sorted[col_view]],
            textposition="outside",
            marker_color=[
                "#22c55e" if v > 2 else "#86efac" if v > 0 else "#fca5a5" if v > -2 else "#ef4444"
                for v in sector_sorted[col_view]
            ],
        ))
        heat_fig.update_layout(
            template="plotly_dark", height=320,
            margin=dict(l=20, r=20, t=20, b=60),
            paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
            font=dict(color="#cccccc", size=11),
            xaxis=dict(tickangle=-30),
            yaxis=dict(title=col_view, showgrid=True, gridcolor="rgba(80,80,80,0.3)"),
        )
        st.plotly_chart(heat_fig, use_container_width=True)

        st.dataframe(
            sector_sorted[["Sector", "ETF", "Price", "1D%", "5D%", "20D%", "60D%"]].reset_index(drop=True),
            use_container_width=True,
        )


# ─── Earnings Calendar Tab ────────────────────────────────────────────────────

def _earnings_calendar_tab():
    from app.shared.earnings_calendar import get_upcoming_earnings
    from app.shared.universe import get_universe

    st.markdown("### 📅 Earnings Calendar")
    st.caption("Upcoming earnings for the US universe · beat/miss history · position sizing context")

    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        days_ahead = st.slider("Show earnings within next N days", 7, 60, 30, key="earn_days")
    with c2:
        wl = load_watchlist()
        source_label = f"Watchlist ({len(wl)})" if wl else "US Universe"
        st.metric("Source", source_label)
    with c3:
        run_earn = st.button("▶ Load Calendar", key="run_earnings", type="primary", use_container_width=True)

    if run_earn:
        symbols = wl if wl else get_universe("swing")
        us_symbols = [s for s in symbols if not s.endswith(".KL")]
        with st.spinner(f"Checking earnings for {len(us_symbols)} stocks..."):
            df = get_upcoming_earnings(us_symbols, days_ahead=days_ahead)
        st.session_state["_earnings_result"] = df

    df = st.session_state.get("_earnings_result")
    if df is None:
        st.info("Click **▶ Load Calendar** to fetch upcoming earnings.")
        return

    if df.empty:
        st.info(f"No upcoming earnings in the next {days_ahead} days for the current universe.")
        return

    st.metric("Upcoming Earnings", len(df))

    # Color code by beat rate
    for _, row in df.iterrows():
        beat_rate = row.get("beat_rate_pct")
        avg_surp  = row.get("avg_eps_surprise_pct")
        days      = row.get("days_to_earnings", 99)
        sym       = row["symbol"]
        date      = row["earnings_date"]
        beats     = row.get("beats_last_4", 0)
        misses    = row.get("misses_last_4", 0)

        if beat_rate is None:
            badge_color = "#888"
            badge = "No history"
        elif beat_rate >= 75:
            badge_color = "#22c55e"
            badge = f"Consistent beater ({beat_rate:.0f}%)"
        elif beat_rate >= 50:
            badge_color = "#f59e0b"
            badge = f"Mixed ({beat_rate:.0f}%)"
        else:
            badge_color = "#ef4444"
            badge = f"Frequent miss ({beat_rate:.0f}%)"

        urgency = "#ef4444" if days <= 3 else "#f59e0b" if days <= 7 else "#cccccc"
        with st.expander(
            f"{'🔴' if days<=3 else '🟡' if days<=7 else '⚪'} {sym} — {date} ({days}d away)",
            expanded=(days <= 7)
        ):
            col_a, col_b, col_c, col_d = st.columns(4)
            col_a.metric("Days Away",    days)
            col_b.metric("Beat Rate",    f"{beat_rate:.0f}%" if beat_rate is not None else "N/A",
                         help="% of last 4 quarters where EPS beat consensus estimate")
            col_c.metric("Avg Surprise", f"{avg_surp:+.1f}%" if avg_surp is not None else "N/A",
                         help="Average % by which EPS beat or missed consensus")
            col_d.metric("Last 4Q",      f"{beats}B / {misses}M",
                         help="Beats vs Misses in last 4 quarters")

            st.markdown(f"<span style='background:#1e1e2e;color:{badge_color};padding:3px 8px;border-radius:4px;font-size:12px'>{badge}</span>", unsafe_allow_html=True)

            history = row.get("history", [])
            if history:
                st.markdown("**Last 4 quarters:**")
                h_cols = st.columns(4)
                for i, q in enumerate(reversed(history[-4:])):
                    beat = q.get("beat")
                    icon = "✅" if beat else ("❌" if beat is False else "❓")
                    surp = q.get("surprise_pct", 0)
                    h_cols[i].markdown(
                        f"**{q.get('period','')}** {icon}<br>"
                        f"<small>Est: ${q.get('eps_estimate',0):.2f}<br>"
                        f"Act: ${q.get('eps_actual',0):.2f}<br>"
                        f"Surp: {surp:+.1f}%</small>",
                        unsafe_allow_html=True
                    )

            if days <= 7:
                st.warning("⚠️ Earnings within 7 days — avoid new swing entries. Binary gap risk is high.")
            elif days <= 14:
                st.info("📌 Earnings within 2 weeks — reduce position size or use defined-risk options instead.")


# ─── Portfolio Analyzer Tab ───────────────────────────────────────────────────

def _latest_news_tab():
    from app.news.feed import fetch_latest_news

    st.markdown("### 📰 Latest Market News")
    st.caption(
        "Fresh business and ticker headlines · US and Malaysia · links open the original publisher"
    )

    with st.expander("ℹ How this news feed works", expanded=False):
        st.markdown("""
FinVision reads headline metadata from public Google News RSS feeds and the ticker-news
endpoint exposed by Yahoo through `yfinance`. It stores the headline, publisher, time,
short feed summary, and original link—not the full copyrighted article.

News is **not scored as bullish or bearish** because headlines alone often omit context.
Open the source, verify the publication time, and distinguish company announcements from
commentary, rumours, recycled stories, and sponsored content before changing a thesis.
        """)

    n1, n2, n3, n4 = st.columns([1.4, 1.2, 1, 1])
    with n1:
        news_scope = st.selectbox(
            "Coverage", ["Broad market", "Watchlist", "Custom tickers"], key="news_scope"
        )
    with n2:
        news_regions = st.multiselect(
            "Regions", ["US", "MY"], default=["US", "MY"], key="news_regions"
        )
    with n3:
        news_lookback = st.selectbox(
            "Freshness", [1, 2, 3, 7, 14, 30], index=3,
            format_func=lambda value: f"Last {value} day{'s' if value != 1 else ''}",
            key="news_lookback",
        )
    with n4:
        st.markdown("<br>", unsafe_allow_html=True)
        refresh_news = st.button(
            "🔄 Refresh News", key="refresh_news", type="primary", use_container_width=True
        )

    query = st.text_input(
        "Topic or keyword (optional)",
        placeholder="Examples: Federal Reserve, semiconductors, palm oil",
        key="news_query",
    )
    custom_text = ""
    if news_scope == "Custom tickers":
        custom_text = st.text_input(
            "Ticker symbols", placeholder="AAPL, NVDA, 1155.KL", key="news_custom_tickers"
        )

    if refresh_news:
        if not news_regions:
            st.warning("Select at least one region.")
        else:
            if news_scope == "Watchlist":
                news_symbols = load_watchlist()
            elif news_scope == "Custom tickers":
                news_symbols = [
                    token.strip().upper()
                    for token in custom_text.replace(";", ",").replace("\n", ",").split(",")
                    if token.strip()
                ]
            else:
                news_symbols = []

            if len(news_symbols) > 40:
                st.warning(
                    f"Fetching ticker-specific feeds for the first 40 of {len(news_symbols)} symbols "
                    "to respect provider rate limits. Broad regional headlines are still included."
                )
                news_symbols = news_symbols[:40]

            with st.spinner("Fetching and deduplicating recent headlines..."):
                news_df, news_errors = fetch_latest_news(
                    symbols=news_symbols, query=query.strip(), regions=news_regions,
                    lookback_days=news_lookback, max_items=400,
                )

            snapshot_id = None
            if not news_df.empty:
                try:
                    news_output_dir = os.path.join("data", "outputs", "news")
                    os.makedirs(news_output_dir, exist_ok=True)
                    news_df.to_csv(os.path.join(news_output_dir, "latest_news.csv"), index=False)
                    from app.validation.point_in_time import PointInTimeStore
                    snapshot = PointInTimeStore().capture_dataframe(
                        news_df, "latest_news_headlines",
                        source="google_news_rss+yfinance",
                        point_in_time_grade="CAPTURED_AS_OF",
                        metadata={
                            "coverage": news_scope, "regions": news_regions,
                            "query": query.strip(), "symbols": news_symbols,
                            "lookback_days": news_lookback,
                            "content_scope": "headline metadata and feed summaries only",
                        },
                    )
                    snapshot_id = snapshot["snapshot_id"]
                except Exception as snapshot_error:
                    news_errors.append(f"Snapshot: {snapshot_error}")

            st.session_state["_news_result"] = news_df
            st.session_state["_news_errors"] = news_errors
            st.session_state["_news_snapshot_id"] = snapshot_id
            st.session_state["_news_fetched_at"] = datetime.now().astimezone().isoformat(timespec="seconds")

    news_df = st.session_state.get("_news_result")
    if news_df is None:
        st.info("Click **🔄 Refresh News** to load current headlines.")
        return

    errors = st.session_state.get("_news_errors") or []
    if errors:
        st.warning(
            f"{len(errors)} feed request(s) failed, but available sources were retained. "
            "Expand Feed diagnostics below for details."
        )
        with st.expander("Feed diagnostics"):
            for error in errors:
                st.text(error)

    if news_df.empty:
        st.info("No headlines matched the selected coverage and freshness window.")
        return

    local_frame = news_df.copy()
    local_frame["published_at_utc"] = pd.to_datetime(
        local_frame["published_at_utc"], utc=True, errors="coerce"
    )
    available_publishers = sorted(local_frame["publisher"].dropna().unique().tolist())
    available_tickers = sorted([value for value in local_frame["ticker"].dropna().unique() if value])

    f1, f2, f3, f4 = st.columns([1.5, 1.2, 1.2, 0.8])
    with f1:
        headline_filter = st.text_input("Filter loaded headlines", key="news_filter")
    with f2:
        source_filter = st.multiselect("Publishers", available_publishers, key="news_sources")
    with f3:
        ticker_filter = st.multiselect("Tickers", available_tickers, key="news_tickers")
    with f4:
        display_limit = st.selectbox("Show", [10, 25, 50, 100], index=1, key="news_show")

    if headline_filter:
        mask = (
            local_frame["headline"].str.contains(headline_filter, case=False, na=False, regex=False)
            | local_frame["summary"].str.contains(headline_filter, case=False, na=False, regex=False)
        )
        local_frame = local_frame[mask]
    if source_filter:
        local_frame = local_frame[local_frame["publisher"].isin(source_filter)]
    if ticker_filter:
        local_frame = local_frame[local_frame["ticker"].isin(ticker_filter)]

    snapshot_id = st.session_state.get("_news_snapshot_id")
    fetched_at = st.session_state.get("_news_fetched_at")
    m1, m2, m3 = st.columns(3)
    m1.metric("Headlines loaded", len(news_df))
    m2.metric("After filters", len(local_frame))
    m3.metric("Publishers", local_frame["publisher"].nunique())
    st.caption(
        f"Last refreshed: {fetched_at or '—'}"
        + (f" · immutable snapshot `{snapshot_id}`" if snapshot_id else "")
    )

    now_utc = pd.Timestamp.now(tz="UTC")
    for _, article in local_frame.head(display_limit).iterrows():
        published = article["published_at_utc"]
        age_hours = max(0, (now_utc - published).total_seconds() / 3600) if pd.notna(published) else 0
        age_label = f"{age_hours:.0f}h ago" if age_hours < 48 else f"{age_hours / 24:.0f}d ago"
        ticker_badge = f" · {article['ticker']}" if article.get("ticker") else ""
        with st.container(border=True):
            safe_headline = str(article["headline"])
            for markdown_char in ["\\", "*", "_", "[", "]", "`", "#"]:
                safe_headline = safe_headline.replace(markdown_char, "")
            st.markdown(f"**{safe_headline}**")
            st.caption(
                f"{article['publisher']} · {age_label}{ticker_badge} · "
                f"{article['region']} · {article['feed']}"
            )
            if article.get("summary"):
                st.write(article["summary"])
            st.link_button("Open original article ↗", article["link"])

    st.download_button(
        "📥 Download filtered headlines",
        local_frame.to_csv(index=False).encode("utf-8"),
        "finvision_latest_news.csv", "text/csv",
    )


# ─── Portfolio Analyzer Tab ──────────────────────────────────────────

def _portfolio_analyzer_tab():
    from app.portfolio.analyzer import analyze_portfolio

    st.markdown("### 💼 Portfolio Risk Analyzer")
    st.caption("Input your holdings to get sector exposure, correlation, beta, and risk metrics")

    # Load/save holdings from session state
    if "_portfolio_holdings" not in st.session_state or st.session_state["_portfolio_holdings"] is None:
        st.session_state["_portfolio_holdings"] = [
            {"ticker": "", "shares": 0.0, "avg_cost": 0.0}
        ]

    holdings = st.session_state["_portfolio_holdings"]

    st.markdown("#### Enter Your Holdings")
    st.caption("Add one row per position. US and Bursa (.KL) tickers both supported.")

    # Input form as DataFrame editor
    holdings_df = pd.DataFrame(holdings)
    if "ticker" not in holdings_df.columns:
        holdings_df = pd.DataFrame([{"ticker": "", "shares": 0.0, "avg_cost": 0.0}])

    edited = st.data_editor(
        holdings_df,
        num_rows="dynamic",
        column_config={
            "ticker":   st.column_config.TextColumn("Ticker", help="e.g. AAPL or 1155.KL"),
            "shares":   st.column_config.NumberColumn("Shares", min_value=0.0, step=1.0),
            "avg_cost": st.column_config.NumberColumn("Avg Cost ($)", min_value=0.0, step=0.01, format="%.2f"),
        },
        hide_index=True,
        use_container_width=True,
        key="portfolio_editor",
    )

    col_save, col_analyze, _ = st.columns([1, 1, 4])
    with col_save:
        if st.button("💾 Save", key="save_portfolio"):
            st.session_state["_portfolio_holdings"] = edited.to_dict("records")
            st.success("Saved.")
    with col_analyze:
        run_port = st.button("▶ Analyze Portfolio", key="run_portfolio", type="primary")

    if run_port:
        valid = [r for r in edited.to_dict("records") if r.get("ticker") and r.get("shares", 0) > 0]
        if not valid:
            st.warning("Add at least one holding with a ticker and share count.")
        else:
            with st.spinner("Analyzing portfolio..."):
                result = analyze_portfolio(valid)
            st.session_state["_portfolio_result"] = result

    result = st.session_state.get("_portfolio_result")
    if not result:
        st.info("Enter your holdings above and click **▶ Analyze Portfolio**.")
        return

    # ── Summary ──────────────────────────────────────────────────────────────
    st.divider()
    st.markdown("#### Portfolio Summary")
    s1, s2, s3, s4, s5 = st.columns(5)
    s1.metric("Total Value",    f"${result['total_value']:,.2f}")
    s2.metric("Total Cost",     f"${result['total_cost']:,.2f}")
    pnl = result["total_pnl"]
    s3.metric("Total P&L",      f"${pnl:,.2f}", f"{result['total_pnl_pct']:+.1f}%")
    s4.metric("Portfolio Beta", f"{result['port_beta']:.2f}",
              help="Beta > 1 = moves more than the market. Beta < 1 = less volatile.")
    if result.get("daily_var_95"):
        s5.metric("Daily VaR 95%", f"${result['daily_var_95']:,.0f}",
                  help="95% confidence: your portfolio is unlikely to lose more than this in one day.")

    # ── Positions table ───────────────────────────────────────────────────────
    st.markdown("#### Positions")
    pos_df = pd.DataFrame(result["positions"])[
        ["ticker", "shares", "avg_cost", "current_price", "market_value", "pnl", "pnl_pct", "weight", "sector", "beta"]
    ]
    pos_df.columns = ["Ticker", "Shares", "Avg Cost", "Current", "Value", "P&L", "P&L%", "Weight%", "Sector", "Beta"]

    def color_pnl(val):
        if isinstance(val, (int, float)):
            return f"color: {'#22c55e' if val >= 0 else '#ef4444'}"
        return ""

    st.dataframe(pos_df.style.applymap(color_pnl, subset=["P&L", "P&L%"]),
                 use_container_width=True, hide_index=True)

    col_pie, col_corr = st.columns(2)

    # ── Sector Exposure Pie ───────────────────────────────────────────────────
    with col_pie:
        st.markdown("**Sector Exposure**")
        sec_exp = result.get("sector_exposure", {})
        if sec_exp:
            pie_fig = px.pie(
                names=list(sec_exp.keys()),
                values=list(sec_exp.values()),
                hole=0.4,
                color_discrete_sequence=px.colors.qualitative.Set2,
            )
            pie_fig.update_layout(
                template="plotly_dark", height=280, margin=dict(l=10, r=10, t=10, b=10),
                paper_bgcolor="#0f1117", showlegend=True,
                legend=dict(font=dict(size=10), orientation="v"),
            )
            st.plotly_chart(pie_fig, use_container_width=True)

        # Risk warning
        top = sorted(sec_exp.items(), key=lambda x: x[1], reverse=True)
        if top and top[0][1] > 40:
            st.warning(f"⚠️ **Concentration risk:** {top[0][1]:.0f}% in {top[0][0]}. Consider diversifying.")

    # ── Correlation Heatmap ────────────────────────────────────────────────────
    with col_corr:
        st.markdown("**Correlation Matrix**")
        corr = result.get("corr_matrix")
        if corr is not None and not corr.empty:
            corr_fig = go.Figure(go.Heatmap(
                z=corr.values,
                x=corr.columns.tolist(),
                y=corr.index.tolist(),
                colorscale="RdYlGn",
                zmin=-1, zmax=1,
                text=corr.round(2).values,
                texttemplate="%{text}",
                textfont=dict(size=9),
            ))
            corr_fig.update_layout(
                template="plotly_dark", height=280,
                margin=dict(l=20, r=20, t=10, b=10),
                paper_bgcolor="#0f1117",
            )
            st.plotly_chart(corr_fig, use_container_width=True)
            st.caption("High correlation (>0.8) between positions = concentrated risk, not true diversification.")
        else:
            st.info("Need 2+ positions with price history for correlation.")

    st.divider()
    st.markdown("#### Portfolio Stress Test")
    st.caption("A beta-based scenario estimate. It is not a forecast and does not capture gaps, changing correlations, currency moves, or position-specific news.")
    market_move = st.slider("Assumed broad-market move", min_value=-20, max_value=20, value=-5, step=1, format="%d%%", key="portfolio_stress_move")
    portfolio_beta = result.get("port_beta", 1.0) or 1.0
    estimated_pct = portfolio_beta * market_move
    total_value = result.get("total_value", 0) or 0
    estimated_change = total_value * estimated_pct / 100
    st1, st2, st3 = st.columns(3)
    st1.metric("Market scenario", f"{market_move:+d}%")
    st2.metric("Estimated portfolio move", f"{estimated_pct:+.1f}%")
    st3.metric("Estimated value change", f"${estimated_change:+,.0f}")
    st.caption("Interpretation: with beta {:.2f}, a {}% market move would imply an approximate {}% portfolio move under a simple linear model.".format(portfolio_beta, market_move, round(estimated_pct, 1)))


def _quant_lab_tab():
    """Quant Lab — eight quantitative research and diagnostic tools."""
    from app.quant.factor_engine  import compute_factor_scores
    from app.quant.regime         import detect_regime, REGIME_COLORS
    from app.quant.kelly          import compute_kelly, dollar_size
    from app.quant.walkforward    import run_walkforward, STRATEGIES
    from app.quant.pairs          import scan_pairs
    from app.quant.ml_classifier  import train_and_predict
    from app.quant.pead           import scan_pead
    from app.quant.squeeze        import scan_squeeze

    st.markdown("### 🧮 Quant Lab")
    st.caption("Quantitative analysis tools used by professional traders and hedge funds — now accessible to you")

    # ── Beginner's Guide ─────────────────────────────────────────────────────
    with st.expander("🎓 New here? Start with this — What is Quant Lab and how do you use it?", expanded=False):
        st.markdown("""
## What is Quantitative Trading?

Most traders pick stocks by gut feeling: *"This chart looks good"* or *"I heard this stock is hot."*
**Quantitative trading** replaces gut feeling with math. Instead of guessing, you ask:

> *"Based on 1,000 historical examples, when signal X fires, did the stock go up within 5 days — and by how much?"*

Quant Lab provides eight systematic research tools. The simplified implementations are educational and diagnostic, not substitutes for institutional data, execution, or risk systems.

---

## The 8 Tools — in plain English

| Tool | Analogy | What question it answers |
|---|---|---|
| 🏆 **Factor Ranking** | School report card | Which stocks score best across 5 important dimensions simultaneously? |
| 🌡️ **Market Regime** | Weather forecast | Is the market currently a bull market, bear market, or choppy? What strategy fits today? |
| 📊 **Rolling Signal Validation** | Test drive before buying | Did a fixed rule add historical return versus unconditional periods? |
| 🔗 **Pairs Trading** | Twin stocks | Two historically connected stocks diverged — can I profit when they reconnect? |
| 🤖 **ML Classifier** | Pattern-ranking model | Which stocks receive the strongest uncalibrated classifier score for a future gain? |
| 🎯 **Kelly Sizing** | Bet size calculator | Given my win rate and average gain, how much of my capital should I risk per trade? |
| 📈 **PEAD Drift** | Earnings momentum | After a company beats earnings estimates, how much does the stock keep rising? |
| 💥 **Squeeze Model** | Short seller trap | Which stocks have too many traders betting against them — setting up a violent move up? |

---

## Recommended Order for Beginners

**Step 1: Check Market Regime first** (🌡️) — always know if you're in a bull or bear market before anything else.

**Step 2: Run Factor Ranking** (🏆) — get a ranked list of the best-looking stocks right now.

**Step 3: Rolling Signal Validation** (📊) — inspect sample size and confidence intervals before relying on a signal.

**Step 4: Kelly Sizing** (🎯) — once you have a strategy, calculate exactly how much to risk per trade.

**Step 5: PEAD + Squeeze** (📈💥) — use these to find specific short-term opportunities.

---

## Key Numbers to Understand

| Number | What it is | Good value | Bad value |
|---|---|---|---|
| **Win Rate** | % of trades that made money | Above 55% | Below 50% |
| **Sharpe Ratio** | Return per unit of risk taken | Above 0.5 | Below 0 |
| **Max Drawdown** | Worst loss from peak | Less than -20% | Below -40% |
| **Factor Score** | Overall stock grade (0-100) | Above 70 | Below 40 |
| **AUC-ROC** | ML model accuracy | Above 0.60 | Below 0.53 |
| **Kelly %** | Optimal bet size | Half-Kelly (÷2) | Never use Full Kelly |

> **Remember:** These tools find opportunities. They don't guarantee profits. Always use a stop loss.
        """)

    # ── Quick stats bar ───────────────────────────────────────────────────────
    q1, q2, q3, q4 = st.columns(4)
    q1.markdown("**🏆 Factor**<br><small style='color:#888'>Multi-dimensional stock ranking</small>", unsafe_allow_html=True)
    q2.markdown("**🌡️ Regime**<br><small style='color:#888'>Market environment check</small>", unsafe_allow_html=True)
    q3.markdown("**📊 Backtest**<br><small style='color:#888'>Signal validation</small>", unsafe_allow_html=True)
    q4.markdown("**🎯 Kelly**<br><small style='color:#888'>Position sizing math</small>", unsafe_allow_html=True)

    st.divider()

    ql = st.tabs([
        "🏆 Factor Ranking",
        "🌡️ Market Regime",
        "📊 Signal Validation",
        "🔗 Pairs Trading",
        "🤖 ML Classifier",
        "🎯 Kelly Sizing",
        "📈 PEAD Drift",
        "💥 Squeeze Model",
    ])

    # ── 1. Factor Ranking ─────────────────────────────────────────────────────
    with ql[0]:
        st.markdown("#### 🏆 Multi-Factor Ranking Engine")
        st.caption("Composite of Momentum (25%) + Quality (20%) + Value (20%) + Technical (20%) + Volume (15%)")

        with st.expander("📚 What is Factor Ranking? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it like a school report card for stocks

Just like a student gets graded in English, Math, Science, History, and Sports — a stock is graded on 5 factors:

| Grade | Factor | What it measures | Analogy |
|---|---|---|---|
| 📈 | **Momentum** | Is the stock already trending up? | The student who's been improving all semester |
| 💎 | **Quality** | Is the company financially strong? | The student with good study habits |
| 💰 | **Value** | Is the stock cheap vs what you get? | Getting a good price for what you buy |
| 📊 | **Technical** | What do the charts and signals say? | Current exam performance |
| 📦 | **Volume** | Are buyers showing up actively? | How many people are paying attention |

**The Factor Score (0-100)** combines all five into one grade:
- **80-100** → Excellent — all dimensions aligned. Strong candidate.
- **60-79** → Good — most dimensions positive. Worth researching.
- **40-59** → Average — some good, some weak. Be selective.
- **Below 40** → Poor — multiple red flags. Avoid for now.

**Why this matters:** Any single signal can be noise. But when a stock scores high across ALL 5 dimensions simultaneously, that's a much more reliable signal than one indicator alone.

**Sector note:** Weights automatically adjust per sector. Utilities are ranked more on value and dividend yield. Tech stocks are ranked more on momentum and technical signals. A utility scoring 75 and a tech stock scoring 75 are both excellent — for their own sector.

**How to use it:**
1. Run the Swing Scanner or Long-Term Scanner first
2. Come back here and click **Compute Factors**
3. Focus on stocks with **Factor Score ≥ 70 AND Sector Factor Rank ≥ 70**
4. The second rank tells you if the stock is strong even within its own sector (not just overall)
            """)

        col_src, col_run = st.columns([3, 1])
        with col_src:
            factor_source = st.selectbox("Data source",
                ["Swing scan results (run Swing scan first)",
                 "Long-Term scan results (run Long-Term scan first)"],
                key="factor_src")
        with col_run:
            st.markdown("<br>", unsafe_allow_html=True)
            run_factor = st.button("▶ Compute Factors", key="run_factor", type="primary", use_container_width=True)

        if run_factor:
            base_df = st.session_state.get("df_swing" if "Swing" in factor_source else "df_longterm", pd.DataFrame())
            if base_df is None or base_df.empty:
                st.warning("Run the scanner first, then come back here.")
            else:
                with st.spinner("Computing factor scores..."):
                    result_df = compute_factor_scores(base_df)
                st.session_state["_factor_result"] = result_df

        factor_df = st.session_state.get("_factor_result")
        if factor_df is not None and not factor_df.empty:
            display_cols = [c for c in ["symbol", "sector_label", "factor_score", "factor_rank", "sector_factor_rank",
                                         "f_momentum", "f_quality", "f_value", "f_technical", "f_volume",
                                         "total_score", "rs_rank", "sector_rs_rank"] if c in factor_df.columns]
            st.markdown(f"**{len(factor_df)} stocks ranked by composite factor score**")

            # Top 10 visual cards
            top10 = factor_df.head(10)
            cols = st.columns(5)
            for idx, (_, row) in enumerate(top10.head(10).iterrows()):
                c = cols[idx % 5]
                score = row.get("factor_score", 0)
                color = "#22c55e" if score >= 70 else "#40c4ff" if score >= 50 else "#f59e0b"
                c.markdown(
                    f"<div style='background:#1e1e2e;border-radius:8px;padding:10px;text-align:center'>"
                    f"<div style='font-weight:bold;color:white'>{row.get('symbol','?')}</div>"
                    f"<div style='font-size:22px;font-weight:bold;color:{color}'>{score:.0f}</div>"
                    f"<div style='color:#888;font-size:11px'>Rank #{row.get('factor_rank','?')}</div>"
                    f"</div>", unsafe_allow_html=True
                )

            st.divider()

            # Factor breakdown chart
            if "f_momentum" in factor_df.columns:
                top20 = factor_df.head(20)
                factor_fig = go.Figure()
                for factor, color in [("f_momentum","#3b82f6"), ("f_quality","#22c55e"),
                                       ("f_value","#f59e0b"), ("f_technical","#a78bfa"), ("f_volume","#ef4444")]:
                    if factor in top20.columns:
                        factor_fig.add_trace(go.Bar(
                            name=factor.replace("f_","").title(),
                            x=top20.get("symbol", top20.index),
                            y=top20[factor],
                            marker_color=color,
                        ))
                factor_fig.update_layout(
                    barmode="stack", template="plotly_dark", height=350,
                    margin=dict(l=20, r=20, t=30, b=60),
                    paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                    font=dict(color="#ccc", size=11),
                    legend=dict(orientation="h", y=1.02),
                    title="Factor Score Breakdown — Top 20",
                )
                factor_fig.update_xaxes(tickangle=-45)
                st.plotly_chart(factor_fig, use_container_width=True)

            st.dataframe(factor_df[display_cols].reset_index(drop=True), use_container_width=True)

            # Export
            csv = factor_df[display_cols].to_csv(index=False).encode("utf-8")
            st.download_button("📥 Download Factor Rankings", csv, "factor_rankings.csv", "text/csv")
        else:
            st.info("Run a scanner (Swing or Long-Term) first, then click **▶ Compute Factors**.")

        with st.expander("ℹ What is Factor Investing?"):
            st.markdown("""
**Factor investing** is the institutional approach to stock selection: instead of picking stocks by gut, you score every stock on multiple independent dimensions simultaneously.

| Factor | Weight | What it measures |
|---|---|---|
| **Momentum** | 25% | RS rank + 20d/60d/1yr returns — is the stock already outperforming? |
| **Quality** | 20% | ROE, profit margin, Piotroski health score, ROIC — is the business excellent? |
| **Value** | 20% | P/E, P/B, P/S inversion — is it cheap relative to what you get? |
| **Technical** | 20% | SMA50/SMA200 position, 20-day return, and balanced RSI — independent price evidence |
| **Volume** | 15% | Volume ratio + OBV trend — is smart money active? |

The **Factor Score** combines all five. The **Factor Rank** shows percentile position (99 = top stock in universe).

**Why this matters:** Academic research (Fama & French 1992, Carhart 1997) shows that stocks scoring well on multiple factors simultaneously outperform over time. No single factor works all the time, but combining them reduces noise.
            """)

    # ── 2. Market Regime ──────────────────────────────────────────────────────
    with ql[1]:
        st.markdown("#### 🌡️ Market Regime Detection")
        st.caption("SPY trend + VIX + breadth → BULL / CHOPPY / BEAR / CRISIS")

        with st.expander("📚 What is Market Regime? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it as the weather forecast for the stock market

You wouldn't go surfing in a storm or wear a raincoat on a sunny day. The same logic applies to trading — different strategies work in different market conditions.

**The 4 Regimes:**

| Regime | Weather analogy | What's happening | What to do |
|---|---|---|---|
| 🐂 **BULL** | Sunny day | Most stocks are rising. Market above key averages. VIX low. | Full speed. Use Breakout and Momentum strategies. Buy dips. |
| 🌤️ **CHOPPY** | Cloudy with patches | Mixed signals. Some sectors up, some down. No clear direction. | Slow down. Reduce position sizes. Use Pairs Trading and Bounce setups. |
| 🐻 **BEAR** | Rainy season | Most stocks falling. Market below moving averages. | Stop buying. Hold only the strongest stocks. Use tight stops. Cash is a valid position. |
| ⛈️ **CRISIS** | Storm | VIX above 35. Panic selling. Everything falling together. | Raise 70-80% cash immediately. Stop all strategies. Wait for storm to pass. |

**The 3 Signals we watch:**
- **SPY trend** — Is the S&P 500 above its 50-day and 200-day averages? If yes, the market is in an uptrend.
- **VIX** — The "fear index." Below 15 = calm. Above 25 = worried. Above 35 = panic.
- **Breadth** — What % of all stocks are above their 50-day average? Above 60% = healthy. Below 40% = dangerous.

**Why check regime FIRST before every session:**
Imagine you have a great swing trade signal (score 85, Stage 2, all MAs aligned). In a BULL market, that's a great entry. In a BEAR market, that same signal fails because the tide is going out — even strong boats go down.

**Check regime every morning. Match your strategy to the weather.**
            """)

        run_regime = st.button("▶ Detect Current Regime", key="run_regime", type="primary")
        if run_regime:
            breadth_data = st.session_state.get("_breadth_data")
            breadth_pct  = breadth_data.get("pct_above_50") if breadth_data else None
            with st.spinner("Fetching market data..."):
                regime = detect_regime(breadth_pct)
            st.session_state["_regime_result"] = regime

        regime = st.session_state.get("_regime_result")
        if not regime:
            st.info("Click **▶ Detect Current Regime** to classify the current market environment.")
        else:
            r = regime["regime"]
            color = regime["color"]
            st.markdown(
                f"<div style='padding:20px;border-radius:12px;border:2px solid {color};background:#1e1e2e;margin:10px 0'>"
                f"<div style='font-size:28px;font-weight:bold;color:{color}'>{r}</div>"
                f"<div style='color:#ccc;margin-top:8px'>{regime['summary']}</div>"
                f"</div>", unsafe_allow_html=True
            )

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("SPY Price",   f"${regime.get('spy_last',0):.2f}")
            c2.metric("VIX",         f"{regime.get('vix',0):.1f}",
                      "High fear" if regime.get("vix",0) > 25 else "Low fear")
            c3.metric("Breadth",     f"{regime.get('breadth_pct',0):.0f}%")
            c4.metric("SPY 20D",     f"{regime.get('spy_20d_pct',0):+.1f}%")

            st.markdown(f"**📋 Action Guide:** {regime['advice']}")
            st.divider()

            # Strategy weight adjustments
            sw = regime.get("strategy_weights", {})
            if sw:
                st.markdown("**Regime-Adjusted Strategy Weights:**")
                for strat, mult in sw.items():
                    bar_color = "#22c55e" if mult >= 1.0 else "#ef4444"
                    st.markdown(
                        f"<div style='display:flex;align-items:center;gap:12px;margin:4px 0'>"
                        f"<span style='width:140px;color:#ccc'>{strat.replace('_',' ').title()}</span>"
                        f"<div style='background:#2a2a2a;border-radius:4px;height:16px;width:200px'>"
                        f"<div style='background:{bar_color};height:100%;width:{min(100,mult*50):.0f}%;border-radius:4px'></div></div>"
                        f"<span style='color:{bar_color}'>{mult}×</span>"
                        f"</div>", unsafe_allow_html=True
                    )

            # History timeline
            history = regime.get("history", [])
            if history:
                st.markdown("**Last 60 days — Regime History (weekly samples):**")
                hist_colors = [REGIME_COLORS.get(h, "#888") for h in history]
                hist_fig = go.Figure(go.Bar(
                    x=list(range(len(history))),
                    y=[1] * len(history),
                    marker_color=hist_colors,
                    text=history,
                    textposition="inside",
                    textfont=dict(color="white", size=9),
                ))
                hist_fig.update_layout(
                    template="plotly_dark", height=100, showlegend=False,
                    margin=dict(l=10, r=10, t=10, b=10),
                    paper_bgcolor="#0f1117", plot_bgcolor="#0f1117",
                    xaxis=dict(showticklabels=False),
                    yaxis=dict(showticklabels=False, showgrid=False),
                )
                st.plotly_chart(hist_fig, use_container_width=True)

    # ── 3. Rolling Signal Validation ──────────────────────────────────────────
    with ql[2]:
        st.markdown("#### 📊 Rolling Signal Validation")
        st.caption("Rolling historical validation of fixed rules using past-only indicator warm-up")

        with st.expander("📚 What is rolling signal validation? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it as a test drive before buying a car

You wouldn't buy a car without driving it first. Similarly, you shouldn't trade a strategy without testing it on real historical data first.

**The problem with regular backtesting:**
If you test a strategy on 10 years of data and it shows 80% win rate, that sounds great. But there's a hidden problem — the strategy may have been *designed* to fit those 10 years. It's like memorising the answers to a test. On the real exam (live trading), it fails.

**Rolling validation improves this by respecting time order:**
1. Take 2 years of historical data
2. Divide it into non-overlapping evaluation windows
3. Warm each indicator only with bars that occurred before that window
4. Skip overlapping positions in the same stock and compare signal returns with unconditional returns

The rules are fixed rather than trained, so this is validation—not model optimization or proof of causality.

---

**Understanding the results:**

| Metric | Plain English | Good | Bad |
|---|---|---|---|
| **Win Rate** | Out of every 100 trades, how many made money? | Above 55% | Below 50% = coin flip |
| **Avg Return** | On average, how much did each trade make/lose? | Positive | Negative |
| **Sharpe Ratio** | Return per unit of risk. Like miles per gallon for a strategy. | Above 0.5 | Below 0 |
| **Max Drawdown** | Worst losing streak from peak. "How much pain before recovery?" | Better than -20% | Worse than -40% |
| **Profit Factor** | For every $1 lost, how much was made? | Above 1.5 | Below 1.0 = losing strategy |

**The key insight: sector breakdown**
After results load, check the **By Sector** table. A strategy with:
- Tech win rate: 65% but Utility win rate: 42%

→ means you should ONLY use this strategy on tech stocks, not utilities.

**How to use:**
1. Pick a strategy (start with "EMA Cross 9/21" — most popular swing signal)
2. Set "5 trading days" as forward window
3. Click Run Backtest
4. Require at least 30 trades and inspect the 95% confidence interval for edge versus baseline
5. Treat an interval crossing zero as inconclusive
            """)

        wl = load_watchlist()
        from app.shared.universe import get_universe
        default_syms = wl if wl else get_universe("swing")
        us_syms = [s for s in default_syms if not s.endswith(".KL")]

        w1, w2, w3, w4 = st.columns([2, 1, 1, 1])
        with w1:
            strategy_choice = st.selectbox("Strategy to test", list(STRATEGIES.keys()), key="wf_strategy")
        with w2:
            forward_days = st.selectbox("Forward return window", [3, 5, 7, 10], index=1, key="wf_fwd")
        with w3:
            n_windows = st.slider("Rolling windows", 3, 12, 6, key="wf_windows")
        with w4:
            st.markdown("<br>", unsafe_allow_html=True)
            run_wf = st.button("▶ Run Backtest", key="run_wf", type="primary", use_container_width=True)

        with st.expander("💸 Execution and capacity assumptions", expanded=False):
            ec1, ec2, ec3, ec4 = st.columns(4)
            with ec1:
                wf_notional = st.number_input(
                    "Order notional ($)", min_value=100.0, value=10_000.0,
                    step=1_000.0, key="wf_notional",
                )
                wf_commission = st.number_input(
                    "Commission (bps/side)", min_value=0.0, value=0.0,
                    step=0.5, key="wf_commission",
                )
            with ec2:
                wf_half_spread = st.number_input(
                    "Half-spread (bps/side)", min_value=0.0, value=5.0,
                    step=0.5, key="wf_half_spread",
                )
                wf_slippage = st.number_input(
                    "Slippage (bps/side)", min_value=0.0, value=5.0,
                    step=0.5, key="wf_slippage",
                )
            with ec3:
                wf_base_impact = st.number_input(
                    "Base impact (bps/side)", min_value=0.0, value=2.0,
                    step=0.5, key="wf_base_impact",
                )
                wf_limit_impact = st.number_input(
                    "Extra impact at ADV limit", min_value=0.0, value=10.0,
                    step=0.5, key="wf_limit_impact",
                )
            with ec4:
                wf_adv_limit_pct = st.number_input(
                    "Maximum ADV participation (%)", min_value=0.01,
                    max_value=100.0, value=5.0, step=0.25, key="wf_adv_limit",
                )
                wf_borrow = st.number_input(
                    "Annual short borrow (bps)", min_value=0.0, value=0.0,
                    step=10.0, key="wf_borrow",
                )
            st.caption(
                "Costs apply on entry and exit. Market impact rises with the square root of ADV "
                "participation; orders beyond the capacity limit are rejected instead of assumed filled."
            )

        st.caption(f"Testing the full set of {len(us_syms)} US symbols from {'watchlist' if wl else 'market universe'}. Full-universe validation can take several minutes.")

        if run_wf:
            from app.validation.costs import CostModel
            from app.validation.point_in_time import PointInTimeStore, fingerprint_files
            cost_model = CostModel(
                commission_bps=wf_commission,
                half_spread_bps=wf_half_spread,
                slippage_bps=wf_slippage,
                base_market_impact_bps=wf_base_impact,
                impact_at_limit_bps=wf_limit_impact,
                annual_borrow_bps=wf_borrow,
                max_adv_participation=wf_adv_limit_pct / 100,
            )
            progress_bar = st.progress(0)
            status = st.empty()
            def wf_cb(i, total, sym):
                progress_bar.progress(int(i/total*100))
                status.text(f"Processing {sym} ({i+1}/{total})")
            with st.spinner(f"Running {strategy_choice} rolling validation on {len(us_syms)} symbols..."):
                wf_result = run_walkforward(us_syms, strategy_choice, forward_bars=forward_days,
                                            n_windows=n_windows, progress_cb=wf_cb,
                                            cost_model=cost_model, order_notional=wf_notional)
            progress_bar.progress(100)
            status.empty()

            # Register exact inputs, outputs, assumptions, and implementation.
            try:
                store = PointInTimeStore()
                snapshots = []
                universe_record = store.capture_dataframe(
                    pd.DataFrame({"symbol": us_syms}), "rolling_validation_universe",
                    source="finvision", point_in_time_grade="CAPTURED_AS_OF",
                    metadata={"strategy": strategy_choice},
                )
                snapshots.append(universe_record["snapshot_id"])
                validation_input = wf_result.pop("validation_input", pd.DataFrame())
                if not validation_input.empty:
                    input_record = store.capture_dataframe(
                        validation_input, "rolling_validation_price_volume_input",
                        source="yfinance", point_in_time_grade="CAPTURED_AS_OF",
                        metadata={
                            "strategy": strategy_choice,
                            "limitation": "Yahoo history captured now; not vendor-certified historical point-in-time data",
                        },
                    )
                    snapshots.append(input_record["snapshot_id"])
                trade_log_for_registry = wf_result.get("trade_log", pd.DataFrame())
                if not trade_log_for_registry.empty:
                    trade_record = store.capture_dataframe(
                        trade_log_for_registry, "rolling_validation_trade_log",
                        source="finvision", point_in_time_grade="DERIVED_REPRODUCIBLE",
                        metadata={"strategy": strategy_choice},
                    )
                    snapshots.append(trade_record["snapshot_id"])
                experiment_id = store.register_experiment(
                    experiment_type="ROLLING_SIGNAL_VALIDATION",
                    strategy_name=strategy_choice,
                    code_fingerprint=fingerprint_files([
                        "scanner/app/quant/walkforward.py",
                        "scanner/app/validation/costs.py",
                    ]),
                    snapshot_ids=snapshots,
                    config={
                        "forward_bars": forward_days, "rolling_windows": n_windows,
                        "symbols_requested": len(us_syms), "order_notional": wf_notional,
                        "cost_model": cost_model.to_dict(),
                    },
                    metrics=wf_result.get("aggregate", {}),
                    notes="Captured Yahoo history is reproducible from this run forward, but is not licensed reconstructed PIT data.",
                )
                wf_result["experiment_id"] = experiment_id
                wf_result["snapshot_ids"] = snapshots
            except Exception as registry_error:
                wf_result.pop("validation_input", None)
                wf_result["registry_error"] = str(registry_error)
            st.session_state["_wf_result"] = wf_result

        wf = st.session_state.get("_wf_result")
        if wf:
            agg = wf.get("aggregate", {})
            if agg.get("error"):
                st.error(agg["error"])
            elif agg:
                st.markdown("#### Aggregate Rolling Historical Performance")
                m1, m2, m3, m4, m5, m6, m7 = st.columns(7)
                wr = agg.get("win_rate", 0)
                sharpe = agg.get("sharpe", 0)
                m1.metric("Win Rate",      f"{wr:.1f}%",
                          f"95% CI {agg.get('win_rate_ci_low',0):.0f}–{agg.get('win_rate_ci_high',0):.0f}%")
                m2.metric("Avg Return",    f"{agg.get('avg_return',0):+.2f}%")
                edge = agg.get("edge_vs_baseline")
                m3.metric("Edge vs Baseline", f"{edge:+.2f}%" if edge is not None else "N/A")
                m4.metric("Trade Sharpe",  f"{sharpe:.2f}")
                m5.metric("Sequence Drawdown", f"{agg.get('max_drawdown',0):.1f}%")
                m6.metric("Profit Factor", f"{agg.get('profit_factor',0):.2f}",
                          ">1 = profitable")
                m7.metric("Non-overlap Trades", str(agg.get("trades", 0)))

                st.caption(
                    f"Gross average: {agg.get('avg_gross_return', 0):+.2f}% · "
                    f"average modeled round-trip cost: {agg.get('avg_cost_pct', 0):.3f}% · "
                    f"capacity-rejected signals: {agg.get('capacity_rejections', 0)}"
                )
                if wf.get("experiment_id"):
                    st.success(
                        f"Reproducible experiment registered: `{wf['experiment_id']}` "
                        f"with {len(wf.get('snapshot_ids', []))} immutable snapshots."
                    )
                elif wf.get("registry_error"):
                    st.warning(f"Validation completed, but registry persistence failed: {wf['registry_error']}")

                edge_lo, edge_hi = agg.get("edge_ci_low"), agg.get("edge_ci_high")
                if edge_lo is not None:
                    st.caption(
                        f"Bootstrap 95% interval for average edge versus unconditional {forward_days}-day returns: "
                        f"{edge_lo:+.2f}% to {edge_hi:+.2f}%. Trade-sequence drawdown is diagnostic, not a portfolio simulation."
                    )

                # Interpretation — plain English
                evidence = agg.get("evidence_status", "INSUFFICIENT_SAMPLE")
                if evidence == "POSITIVE_EVIDENCE":
                    st.success(
                        "✅ **Positive historical evidence:** the 95% bootstrap interval for average edge "
                        "is above zero with at least 30 non-overlapping trades. This supports further research; "
                        "it does not guarantee live performance."
                    )
                elif evidence == "NEGATIVE_EVIDENCE":
                    st.error("❌ **Negative historical evidence:** the confidence interval is below zero versus baseline.")
                elif evidence == "INSUFFICIENT_SAMPLE":
                    st.warning(
                        f"🟡 **Insufficient sample:** only {agg.get('trades',0)} non-overlapping trades. "
                        "At least 30 are required before the engine assigns evidence direction."
                    )
                else:
                    st.warning("🟡 **Inconclusive:** the 95% edge interval crosses zero. Use the signal only as research context.")

                # Trade distribution chart
                all_trades = wf.get("all_trades", [])
                if all_trades:
                    hist_fig = go.Figure(go.Histogram(
                        x=all_trades, nbinsx=30,
                        marker_color=[("#22c55e" if t > 0 else "#ef4444") for t in all_trades],
                        name="Trade Returns",
                    ))
                    hist_fig.add_vline(x=0, line_dash="dash", line_color="#888")
                    hist_fig.update_layout(
                        template="plotly_dark", height=300,
                        margin=dict(l=20, r=20, t=30, b=20),
                        paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                        title=f"Distribution of {forward_days}-Day Returns ({len(all_trades)} trades)",
                        xaxis_title="Return %", yaxis_title="Count",
                    )
                    st.plotly_chart(hist_fig, use_container_width=True)

                # Per-sector results
                sec_df = wf.get("sector_stats", pd.DataFrame())
                if not sec_df.empty:
                    st.markdown("**Results by Sector:**")
                    cols_show = [c for c in ["sector","trades","win_rate","avg_return","sharpe","profit_factor"] if c in sec_df.columns]
                    st.dataframe(sec_df[cols_show].reset_index(drop=True), use_container_width=True)
                    st.caption("Sector breakdown shows whether the strategy works for all sectors or only specific ones. A strategy with 60% win rate in Tech but 40% in Utilities should only be traded in Tech.")

                # Per-symbol results
                sym_df = wf.get("per_symbol", pd.DataFrame())
                if not sym_df.empty:
                    st.markdown("**Per-Symbol Results:**")
                    cols_show = [c for c in ["symbol","sector","trades","win_rate","avg_return","sharpe","max_drawdown","profit_factor"] if c in sym_df.columns]
                    st.dataframe(sym_df[cols_show].sort_values("sharpe", ascending=False).reset_index(drop=True), use_container_width=True)

                trade_log = wf.get("trade_log", pd.DataFrame())
                if not trade_log.empty:
                    st.download_button(
                        "📥 Download Validation Trade Log",
                        trade_log.to_csv(index=False).encode("utf-8"),
                        "rolling_validation_trade_log.csv", "text/csv",
                    )
                rejection_log = wf.get("rejection_log", pd.DataFrame())
                if not rejection_log.empty:
                    st.download_button(
                        "📥 Download Rejected-Fill Log",
                        rejection_log.to_csv(index=False).encode("utf-8"),
                        "rolling_validation_rejected_fills.csv", "text/csv",
                    )
        else:
            st.info("Select a strategy and click **▶ Run Backtest** to validate signal performance on historical data.")

        with st.expander("🗂 Point-in-time experiment registry"):
            try:
                from app.validation.point_in_time import PointInTimeStore
                registry = PointInTimeStore()
                recent_experiments = registry.list_experiments(limit=20)
                recent_snapshots = registry.list_snapshots().head(20)
                st.markdown("**Recent experiments**")
                if recent_experiments.empty:
                    st.info("No registered validation runs yet.")
                else:
                    st.dataframe(
                        recent_experiments[[c for c in [
                            "experiment_id", "created_at_utc", "strategy_name",
                            "code_fingerprint", "status",
                        ] if c in recent_experiments.columns]],
                        use_container_width=True,
                    )
                st.markdown("**Recent immutable snapshots**")
                if not recent_snapshots.empty:
                    st.dataframe(
                        recent_snapshots[[c for c in [
                            "snapshot_id", "dataset_name", "as_of_utc", "available_at_utc",
                            "point_in_time_grade", "row_count", "content_sha256",
                        ] if c in recent_snapshots.columns]],
                        use_container_width=True,
                    )
                st.caption(
                    "Knowledge-time rules prevent loading a snapshot before its recorded availability. "
                    "CAPTURED_AS_OF means FinVision preserves it from now onward; it does not certify "
                    "Yahoo's older fundamentals or constituent history as point-in-time."
                )
            except Exception as registry_error:
                st.warning(f"Registry unavailable: {registry_error}")

        with st.expander("ℹ Why time-ordered validation instead of a simple backtest?"):
            st.markdown("""
Regular backtesting fits a strategy to historical data and reports results. The problem: **overfitting**.

This implementation validates fixed rules rather than fitting parameters:
1. Divide history into non-overlapping chronological windows
2. Warm indicators with past bars only
3. Skip overlapping positions within each symbol
4. Compare signal returns with unconditional returns from the same periods
5. Apply spread, commission, slippage, market-impact, capacity, and borrow assumptions
6. Bootstrap a 95% interval for average net edge

At least 30 trades are required. An interval entirely above zero is positive historical
evidence—not proof that the rule is causal or profitable live.
            """)

    # ── 4. Pairs Trading ─────────────────────────────────────────────────────
    with ql[3]:
        st.markdown("#### 🔗 Statistical Pairs Trading")
        st.caption("Find historically stationary spread candidates for further validation")

        with st.expander("📚 What is Pairs Trading? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it like identical twins who always stay close

Imagine twins who always walk together. If one suddenly runs ahead, you'd expect the other to catch up — or the fast one to slow down — because they always end up at the same place eventually.

**JPM and BAC are financial twins.** Both are large US banks. They move together 90% of the time. If JPM drops 5% on a bad day but BAC doesn't move — that's unusual. The gap will almost certainly close within days.

**Pairs Trading = betting the gap will close.**

---

**The 3 numbers that matter:**

**Z-Score** — How far apart are the twins right now?
- 0 = perfectly together (no trade)
- +2 = twin A is unusually far ahead of twin B → **sell A, buy B**
- -2 = twin B is unusually far ahead of twin A → **buy A, sell B**
- Rule: Trade when |Z| > 2. Exit when Z returns to 0.

**Correlation** — How strongly do they normally move together?
- 0.9+ = very strong relationship (reliable pairs)
- 0.7-0.9 = good (tradeable)
- Below 0.7 = weak (we skip these)

**ADF p-value** — Evidence against a non-stationary spread, under model assumptions
- Below 0.05 = stronger historical stationarity evidence, not proof or safety
- Above 0.10 = weak evidence; avoid relying on mean reversion

---

**Why this strategy is "market-neutral":**
If the entire market crashes 10%, both stocks crash 10%. Your long and short cancel each other out. You make (or lose) money only on the *relationship* — not on market direction. This is why hedge funds love pairs trading during uncertain markets.

**How to use:**
1. Leave the tickers blank to auto-scan (it groups by sector — only tests related pairs)
2. Research pairs where |Z-Score| > 2.0, ADF p < 0.05, and Action = "RESEARCH"
3. Check borrow availability, beta neutrality, costs, corporate events, and stability on another period
4. Treat mean reversion and failure levels as hypotheses to validate—not order instructions
            """)

        p1, p2, p3 = st.columns([3, 1, 1])
        with p1:
            pair_input = st.text_input("Custom pairs (comma-sep: AAPL,MSFT or leave blank for auto-scan)",
                                       key="pair_input", placeholder="JPM,BAC or AAPL,MSFT,GOOGL,META")
        with p2:
            pair_max = st.slider("Max pairs to show", 5, 30, 15, key="pair_max")
        with p3:
            st.markdown("<br>", unsafe_allow_html=True)
            run_pairs = st.button("▶ Scan Pairs", key="run_pairs", type="primary", use_container_width=True)

        if run_pairs:
            if pair_input.strip():
                scan_syms = [t.strip().upper() for t in pair_input.split(",") if t.strip()]
            else:
                wl = load_watchlist()
                from app.shared.universe import get_universe
                scan_syms = wl if wl else [symbol for symbol in get_universe("swing") if not symbol.endswith(".KL")]

            progress_bar = st.progress(0)
            def pair_cb(i, total, sym):
                progress_bar.progress(int(i/total*100))
            with st.spinner(f"Scanning {len(scan_syms)} symbols for cointegrated pairs..."):
                pairs_df = scan_pairs(scan_syms, max_pairs=pair_max, progress_cb=pair_cb)
            progress_bar.progress(100)
            st.session_state["_pairs_result"] = pairs_df

        pairs_df = st.session_state.get("_pairs_result")
        if pairs_df is not None and not pairs_df.empty:
            st.markdown(f"**{len(pairs_df)} historically stationary pair candidates shown**")

            for _, row in pairs_df.iterrows():
                z = row.get("Z-Score", 0)
                action = row.get("Action", "WATCH")
                z_color = "#22c55e" if z < -2 else "#ef4444" if z > 2 else "#f59e0b"
                border = "#22c55e" if action == "RESEARCH" else "#f59e0b"

                with st.expander(
                    f"{'🟢' if action=='RESEARCH' else '🟡'} {row.get('Pair','?')} | Z={z:+.2f} | Corr={row.get('Correlation',0):.2f}",
                    expanded=(action == "RESEARCH")
                ):
                    dc1, dc2, dc3, dc4 = st.columns(4)
                    dc1.metric("Z-Score",     f"{z:+.2f}",  "|Z| > 2 = unusual historical divergence")
                    dc2.metric("Correlation", f"{row.get('Correlation',0):.2f}", "Higher = more reliable")
                    dc3.metric("ADF p-value", f"{row.get('ADF p-value',1):.3f}", "<0.05 = cointegrated")
                    dc4.metric("Hedge Ratio β", f"{row.get('Hedge Ratio β',1):.3f}")

                    st.markdown(f"<span style='color:{z_color};font-weight:bold;font-size:15px'>📍 {row.get('Signal','')}</span>", unsafe_allow_html=True)
                    st.caption("Research prompt: test whether the divergence and hedge ratio remain stable in a separate period and after estimated costs.")

            st.divider()
            st.dataframe(pairs_df.drop(columns=["Signal"], errors="ignore").reset_index(drop=True), use_container_width=True)

            csv = pairs_df.to_csv(index=False).encode("utf-8")
            st.download_button("📥 Download Pairs", csv, "pairs_trading.csv", "text/csv")
        elif run_pairs:
            st.info("No cointegrated pairs found with current Z-score threshold. Try a broader symbol list.")
        else:
            st.info("Click **▶ Scan Pairs** to find historically stationary pair candidates.")

        with st.expander("ℹ How pairs trading works"):
            st.markdown("""
**Pairs trading** is market-neutral: you're not betting on direction, you're betting on the **relationship between two stocks** reverting.

**Example: JPM and BAC**
- Both are US banks — they move together 90% of the time
- If JPM drops 5% but BAC doesn't move → JPM is temporarily cheap relative to BAC
- Trade: BUY JPM / SELL BAC → profit when the spread reverts

**Z-score measures divergence:**
- Z = (current spread - mean spread) / std of spread
- Z > +2: first stock expensive → sell first, buy second
- Z < -2: first stock cheap → buy first, sell second
- Z → 0: close both legs → profit

**Why this is market-neutral:**
If the whole market crashes, both legs crash together. Your long and short offset each other.
The profit comes purely from the relationship reverting — not from market direction.

**Risk:** The correlation breaks (sector rotation, company-specific event). Always use a stop at |Z| > 3.5.
            """)

    # ── 5. ML Classifier ─────────────────────────────────────────────────────
    with ql[4]:
        st.markdown("#### 🤖 ML Signal Classifier")
        st.caption("Classifier trained on two years of full-universe data with a purged chronological holdout; output is an uncalibrated model score")

        with st.expander("📚 What is the ML Classifier? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it like a doctor reviewing thousands of cases to make a diagnosis

A doctor who has seen 10,000 patients with certain symptoms can say: *"Based on everything I know, there's a 70% chance this patient has condition X."* They can't be certain, but their training makes them much better than guessing.

This is exactly what the ML (Machine Learning) classifier does:

1. It studies **hundreds of thousands of historical daily bars** from 40 stocks over 2 years
2. For each bar, it reads 11 technical signals (RSI, MACD, volume, trend, etc.) + which sector the stock is in
3. It learns: "When these conditions existed before, did the stock gain more than 2% in 5 days?"
4. Now it applies that knowledge to **today's conditions** for each stock

---

**Understanding the key metrics:**

**Accuracy** — What % of its predictions were right on the test data?
- 60%+ = useful (much better than random guessing)
- 55% = mild edge (combine with other signals)
- 50% = coin flip = useless

**AUC-ROC** — A more precise accuracy measure (0 to 1)
- 0.65+ = stronger historical ranking discrimination; still requires stability checks
- 0.60 = some edge — use as one of several filters
- 0.50 = random = throw away

**Baseline accuracy** — Accuracy from always choosing the majority class in the chronological test period
- If baseline is 48% and model accuracy is 63%, the model adds 15% above random. That's meaningful.
- **Lift = Accuracy - Baseline.** Higher lift = better model.

**Feature Importance** — What signals the model found most useful
- If "Volume Ratio" has 25% importance, the model learned that volume surges are very predictive
- If "RSI" has 5% importance, RSI alone is not very useful for this prediction

---

**How to use the ML score:**
- Treat it as a ranking feature, not a calibrated chance of profit
- Confirm stability across time, sector, transaction costs, and different market regimes
- Never convert a score threshold directly into an entry instruction

**Important:** The classifier does not know today's news, future earnings gaps, transaction costs, or structural regime changes.

**Sector note:** The model was trained with sector information included. It knows that RSI=75 in utilities means something different than RSI=75 in biotech.
            """)

        ml1, ml2, ml3 = st.columns([2, 1, 1])
        with ml1:
            ml_fwd = st.selectbox("Forward return target", [3, 5, 7, 10], index=1, key="ml_fwd",
                                  format_func=lambda x: f"{x} trading days")
        with ml2:
            wl = load_watchlist()
            from app.shared.universe import get_universe
            all_syms = wl if wl else get_universe("swing")
            us_syms_all = [s for s in all_syms if not s.endswith(".KL")]
            st.metric("Training tickers", len(us_syms_all))
        with ml3:
            st.markdown("<br>", unsafe_allow_html=True)
            run_ml = st.button("▶ Train & Predict", key="run_ml", type="primary", use_container_width=True)

        st.caption("Trains on the full selected US universe using two years of daily bars, then predicts that same full universe. This can take several minutes.")

        if run_ml:
            train_syms = us_syms_all
            pred_syms  = us_syms_all
            progress_bar = st.progress(0)
            status = st.empty()
            def ml_cb(i, total, sym):
                progress_bar.progress(int(i/total*100))
                status.text(sym)
            with st.spinner("Training ML model..."):
                ml_result = train_and_predict(train_syms, pred_syms, forward_bars=ml_fwd, progress_cb=ml_cb)
            progress_bar.progress(100)
            status.empty()
            st.session_state["_ml_result"] = ml_result

        ml = st.session_state.get("_ml_result")
        if ml:
            if ml.get("error"):
                st.error(ml["error"])
            else:
                st.markdown("#### Purged Chronological Holdout Performance")
                mm1, mm2, mm3, mm4, mm5 = st.columns(5)
                mm1.metric("Accuracy",    f"{ml.get('accuracy_pct',0):.1f}%",
                           f"{ml.get('lift',0):+.1f}% vs majority baseline",
                           delta_color="normal" if ml.get("lift",0) > 2 else "inverse")
                mm2.metric("AUC-ROC",     f"{ml.get('auc_roc',0):.3f}",
                           "0.5=random, 1.0=perfect")
                mm3.metric("Baseline",    f"{ml.get('baseline_pct',0):.1f}%",
                           "Always-predict-majority accuracy")
                mm4.metric("Train Size",  f"{ml.get('train_samples',0):,} bars")
                mm5.metric("Brier Score", f"{ml.get('brier_score',0):.3f}", "Lower is better; raw model is uncalibrated")
                st.caption(f"Train ends {ml.get('train_end_date','?')} · Test begins {ml.get('test_start_date','?')} · Forecast-horizon purge applied")

                auc = ml.get("auc_roc", 0)
                lift = ml.get("lift", 0)
                if auc >= 0.60:
                    st.success(
                        f"✅ **Stronger historical ranking discrimination (AUC {auc:.3f}).**\n\n"
                        f"Holdout accuracy is {lift:+.1f}% versus the majority-class baseline. "
                        "The raw classifier score is not a calibrated probability and should remain a research-ranking input."
                    )
                elif auc >= 0.53:
                    st.warning(
                        f"🟡 **Weak predictive edge (AUC {auc:.3f}, lift {lift:+.1f}%).**\n\n"
                        f"The model is slightly better than random, but not enough to rely on alone. "
                        f"Think of it as a tiebreaker: if two stocks both score 75 in the scanner, "
                        f"prefer the one with the higher model score only as a secondary research input."
                    )
                else:
                    st.error(
                        f"❌ **Model is not better than random guessing (AUC {auc:.3f}).**\n\n"
                        f"This happens when: (a) not enough training data, (b) the market is highly efficient "
                        f"for this timeframe, or (c) the selected stocks are too diverse. "
                        f"Try training on a specific sector only (e.g., only tech stocks) for better results."
                    )

                st.markdown(f"**Backend:** {ml.get('model_backend', 'unknown')}")

                # Feature importance
                importance = ml.get("feature_importance", {})
                if importance:
                    st.markdown("**Feature Importance:**")
                    feat_fig = go.Figure(go.Bar(
                        x=list(importance.values()),
                        y=list(importance.keys()),
                        orientation="h",
                        marker_color="#3b82f6",
                    ))
                    feat_fig.update_layout(
                        template="plotly_dark", height=300,
                        margin=dict(l=20, r=20, t=20, b=20),
                        paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                        xaxis_title="Importance %",
                    )
                    st.plotly_chart(feat_fig, use_container_width=True)

                # Predictions
                pred_df = ml.get("predictions", pd.DataFrame())
                if not pred_df.empty:
                    st.markdown("#### ML Predictions — Current Scan")
                    high_prob = pred_df[pred_df["Signal"] == "HIGH_MODEL_SCORE"]
                    st.metric("High Model Scores", len(high_prob))

                    for _, row in high_prob.head(10).iterrows():
                        prob = row.get("ML Score %", 0)
                        p_color = "#22c55e" if prob >= 65 else "#40c4ff"
                        st.markdown(
                            f"**{row['Symbol']}** — "
                            f"<span style='color:{p_color};font-weight:bold'>{prob:.0f}/100 model score</span>"
                            f" | RSI {row.get('RSI',0):.0f} | Vol {row.get('Vol Ratio',0):.1f}×"
                            f" | 20D: {row.get('Return 20D %',0):+.1f}%",
                            unsafe_allow_html=True
                        )
                    st.dataframe(pred_df.reset_index(drop=True), use_container_width=True)
        else:
            st.info("Click **▶ Train & Predict** to train the model and generate uncalibrated classifier scores.")

    # ── 6. Kelly Sizing ───────────────────────────────────────────────────────
    with ql[5]:
        st.markdown("#### 🎯 Kelly Criterion Position Sizing")
        st.caption("Mathematically optimal bet size based on your actual win rate and reward/risk ratio")

        with st.expander("📚 What is Kelly Criterion? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it as the "right amount to bet" calculator

Imagine you're flipping a biased coin. It lands heads 60% of the time. You win RM3 on heads, lose RM1 on tails. How much of your money should you bet each flip to grow your bankroll the fastest?

**Too little (bet 1%):** You're leaving money on the table. Growth is slow.
**Too much (bet 80%):** Even though you have an edge, one bad run wipes you out.
**The Kelly formula finds the exact sweet spot.**

---

**The Formula (don't worry, the calculator does the math):**

Kelly % = (Win Rate × Reward ÷ Risk) - (Loss Rate ÷ Reward ÷ Risk)

In plain English: *How strong is my edge, divided by how much I risk per trade.*

**Example:** You win 60% of trades. Average win = 3.5%. Average loss = 1.8%.
- Full Kelly = 39.4% — Never use this. Too risky.
- **Half-Kelly = 19.7%** — Recommended. Safer and still grows well.
- Quarter-Kelly = 9.9% — Very conservative. Good for new strategies.

---

**Why you should NEVER use the Full Kelly:**

Full Kelly maximizes long-term growth mathematically, but in practice:
- A 5-trade losing streak (which happens!) at 40% Kelly = you've lost 91% of your account
- At Half-Kelly, the same 5-trade losing streak = you've lost 67%
- At Quarter-Kelly = you've lost 41%

Professionals use **Half-Kelly** or less. Always.

---

**How to use the Position Size Calculator:**

After positive rolling-validation evidence, the historical win rate and avg win/loss can prefill this calculator.

1. Enter your account size (e.g., RM 10,000 or $10,000)
2. Enter the entry price of the stock
3. Enter your stop loss price (from the scanner's trade setup)
4. The calculator shows: how many shares to buy, total position size, dollar risk

**Rule of thumb:** Risk no more than 1-2% of your total account on any single trade. Kelly tells you the theoretically optimal amount — always round down to the nearest 0.5%.

---

**The Expected Value number:**

Expected Value (EV) = Win Rate × Avg Win − Loss Rate × Avg Loss

- **Positive EV** = the strategy makes money over time (even if individual trades lose)
- **Zero or Negative EV** = don't trade this strategy, no matter how confident you feel
- **EV of 0.5% per trade** = on a $10,000 account with 1 trade/day = $50/day expected profit
            """)

        wf_data = st.session_state.get("_wf_result", {})
        agg = wf_data.get("aggregate", {}) if wf_data else {}

        col_auto, col_manual = st.columns(2)
        with col_auto:
            st.markdown("**From Rolling Validation Results**")
            if agg and agg.get("evidence_status") == "POSITIVE_EVIDENCE":
                st.info(f"Prefilled from positive historical evidence: {agg.get('win_rate',0):.1f}% win rate")
                default_wr   = agg.get("win_rate", 55.0)
                default_win  = abs(agg.get("avg_win",  3.0))
                default_loss = abs(agg.get("avg_loss", 1.8))
            else:
                default_wr   = 55.0
                default_win  = 3.0
                default_loss = 1.8
                st.caption("Manual defaults are used unless rolling validation has positive evidence with at least 30 trades.")

        with col_manual:
            st.markdown("**Manual Input**")
            win_rate  = st.number_input("Win Rate %", 0.0, 100.0, default_wr,  0.5, key="kelly_wr",  format="%.1f")
            avg_win   = st.number_input("Avg Win %",  0.0, 50.0,  default_win,  0.1, key="kelly_win", format="%.1f")
            avg_loss  = st.number_input("Avg Loss %", 0.0, 50.0,  default_loss, 0.1, key="kelly_loss", format="%.1f")

        k = compute_kelly(win_rate/100, avg_win, avg_loss)

        st.divider()
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Full Kelly",    f"{k['full_kelly_pct']:.1f}%", "Maximum — never use")
        k2.metric("Half-Kelly",    f"{k['half_kelly_pct']:.1f}%", "Theoretical ceiling; reduce for live use")
        k3.metric("Quarter-Kelly", f"{k['quarter_kelly_pct']:.1f}%", "Conservative")
        k4.metric("Expected Value", f"{k['expected_value_pct']:+.3f}% per trade",
                  "Positive = tradeable")

        if k["has_edge"]:
            st.success(f"✅ **{k['recommendation']}**")
            st.markdown(f"""
**What this means for you:**
- Every trade you take with this strategy has an **expected profit of {k['expected_value_pct']:+.2f}%**
- Using Half-Kelly ({k['half_kelly_pct']:.1f}% of capital per trade), on a $10,000 account you'd risk ${10000 * k['half_kelly_pct'] / 100:.0f} per trade
- Your edge per $1 risked is **{k['edge']:.3f}** — meaning for every $1 you risk, you expect to make ${k['edge']:.3f} back over time
- Reward/Risk Ratio: For every $1 you lose on bad trades, you make **${k['reward_risk_ratio']:.2f}** on good trades
            """)
        else:
            st.error(f"❌ **{k['recommendation']}**")
            st.markdown("""
**What this means:** Your current win rate and average gain/loss don't produce positive expected value.
This could be because:
- Win rate is below 50% (losing more often than winning)
- Average loss is too large relative to average gain
- First run **Rolling Signal Validation** and require adequate positive evidence before using historical estimates

**Without positive expected value, even good position sizing cannot save you long-term.**
            """)

        st.divider()
        st.markdown("#### Position Size Calculator")
        s1, s2, s3, s4 = st.columns(4)
        account  = s1.number_input("Account Size ($)", 1000.0, 1e8, 10000.0, 1000.0, key="acct_size", format="%.0f")
        entry    = s2.number_input("Entry Price ($)",  0.01, 1e6, 100.0, 1.0, key="entry_price")
        stop     = s3.number_input("Stop Price ($)",   0.01, 1e6,  95.0, 1.0, key="stop_price")
        kelly_use = s4.selectbox("Kelly fraction", ["Half-Kelly", "Quarter-Kelly", "Full Kelly (risky)"], key="kelly_choice")

        kelly_pct = {
            "Half-Kelly":           k["half_kelly_pct"],
            "Quarter-Kelly":        k["quarter_kelly_pct"],
            "Full Kelly (risky)":   k["full_kelly_pct"],
        }[kelly_use]

        if entry > stop and kelly_pct > 0:
            sizing = dollar_size(kelly_pct, account, entry, stop)
            ps1, ps2, ps3, ps4, ps5 = st.columns(5)
            ps1.metric("Shares to Buy",     str(sizing.get("shares", 0)),
                       help="Buy exactly this many shares. Not more, not less.")
            ps2.metric("Position Size",     f"${sizing.get('position_size', 0):,.0f}",
                       help="Total dollars committed to this trade.")
            ps3.metric("Dollar Risk",       f"${sizing.get('dollar_risk', 0):,.2f}",
                       help="Maximum loss if stock hits your stop. This should be ≤1% of account.")
            ps4.metric("% of Account",      f"{sizing.get('pct_of_account', 0):.1f}%",
                       help="What % of your total account this trade represents. Kelly optimized value.")
            ps5.metric("Target 2R",         f"${sizing.get('target_2r', 0):.2f}",
                       help="If the trade works, this is your 2:1 reward target. For every $1 risked, you make $2.")

            # Plain-English summary
            dr = sizing.get("dollar_risk", 0)
            sh = sizing.get("shares", 0)
            ps = sizing.get("position_size", 0)
            t2 = sizing.get("target_2r", 0)
            if sh > 0 and dr > 0:
                st.info(
                    f"**In plain English:** Buy **{sh} shares** at ${entry:.2f}. "
                    f"Set stop loss at ${stop:.2f}. "
                    f"If you're wrong and the stop hits, you lose **${dr:.2f}** — that's the planned maximum loss. "
                    f"If you're right and it reaches ${t2:.2f}, you make **${(t2-entry)*sh:.2f}** (2× what you risked). "
                    f"This is how professional traders think: risk a small amount, target twice that in reward."
                )

    # ── 7. PEAD Drift ────────────────────────────────────────────────────────
    with ql[6]:
        st.markdown("#### 📈 Post-Earnings Announcement Drift (PEAD)")
        st.caption("One of the most persistent market anomalies — stocks continue drifting after a strong earnings beat")

        with st.expander("📚 What is PEAD? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it like a party that keeps going after the announcement

A company announces better-than-expected profits. The stock jumps 8% on earnings day. Most people think: *"The move already happened. Too late to buy."*

But research going back to 1989 shows: **the stock keeps going up for another 30-60 days after the announcement.** This is called PEAD — Post-Earnings Announcement Drift.

---

**Why does PEAD happen? (the boring explanation that makes you money)**

1. **Institutional investors are slow.** A big fund can't buy 5 million shares in one day — it would move the price. They spread their buying over 4-8 weeks.
2. **Analysts are slow to upgrade.** After a beat, analysts update their price targets over the next few weeks. Each upgrade = more institutional buying.
3. **Retail investors are late.** Most people don't read earnings reports on the day. They hear about it 2-3 weeks later and buy in.

All three forces push the stock higher for weeks after the initial jump.

---

**What makes a PEAD trade?**

| Ingredient | Why it matters |
|---|---|
| **EPS beat > sector threshold** | Not all beats are equal. Biotech needs >8% surprise; utilities only need >2% to be significant. Sector-calibrated thresholds are used automatically. |
| **Revenue beat too (preferred)** | Revenue is harder to manipulate than EPS. If revenue also beat, the business is genuinely growing. |
| **Stock holds the gap** | If the stock opened up 8% on earnings day and didn't close that gap by end of day → institutional buyers are supporting the price. |
| **Positive drift already showing** | Drift 5D > 2% after earnings = momentum is real, not a dead-cat bounce |

---

**The sector matters here:**

Tech companies typically drift **8%+ on average** after a big beat.
Utility companies typically drift only **2-3%** — they're just not that exciting.

This scanner automatically uses your stock's sector to decide what's a "notable" EPS surprise and what drift to expect.

---

**How to use PEAD:**

1. Leave tickers blank to scan the full universe (or enter specific stocks)
2. Look for **Direction = BEAT** + **Drift 5D% > 0** (momentum already confirmed)
3. Enter 1-3 days after the earnings date (not on earnings day — wait for the dust to settle)
4. Stop loss: below the earnings-day low (if the stock broke below that level, the thesis is wrong)
5. Target: 15-25% gain over 20-30 days, or use the scanner's Target 2R
6. Check "Beat History" — stocks that have beaten 3 of the last 4 quarters are more reliable
            """)

        pa1, pa2, pa3 = st.columns([2, 1, 1])
        with pa1:
            pead_syms_input = st.text_input("Tickers to scan (comma-sep, or blank for universe)",
                                            key="pead_syms", placeholder="AAPL,MSFT,NVDA,GOOGL")
        with pa2:
            pead_min_surp = st.slider("Min EPS surprise %", 2.0, 20.0, 5.0, 0.5, key="pead_surp")
        with pa3:
            st.markdown("<br>", unsafe_allow_html=True)
            run_pead = st.button("▶ Scan PEAD", key="run_pead", type="primary", use_container_width=True)

        if run_pead:
            if pead_syms_input.strip():
                pead_syms = [t.strip().upper() for t in pead_syms_input.split(",") if t.strip()]
            else:
                wl = load_watchlist()
                from app.shared.universe import get_universe
                pead_syms = wl if wl else get_universe("swing")
                pead_syms = [s for s in pead_syms if not s.endswith(".KL")]

            progress_bar = st.progress(0)
            def pead_cb(i, total, sym):
                progress_bar.progress(int(i/total*100))
            with st.spinner(f"Scanning {len(pead_syms)} stocks for PEAD opportunities..."):
                pead_df = scan_pead(pead_syms, min_surprise_pct=pead_min_surp, progress_cb=pead_cb)
            progress_bar.progress(100)
            st.session_state["_pead_result"] = pead_df

        pead_df = st.session_state.get("_pead_result")
        if pead_df is not None:
            if pead_df.empty:
                st.info("No significant earnings surprises found in the scan universe. Try a broader list or lower the minimum surprise threshold.")
            else:
                st.metric("PEAD Candidates Found", len(pead_df))
                for _, row in pead_df.iterrows():
                    direction = row.get("Direction", "")
                    surp = row.get("Surprise %", 0)
                    surp_color = "#22c55e" if direction == "BEAT" else "#ef4444"

                    with st.expander(
                        f"{'✅' if direction=='BEAT' else '❌'} {row['Symbol']} | {direction} {surp:+.1f}% | {row.get('Signal','')}",
                        expanded=(direction == "BEAT" and abs(surp) > 10)
                    ):
                        dc1, dc2, dc3, dc4 = st.columns(4)
                        dc1.metric("EPS Surprise", f"{surp:+.1f}%", direction)
                        dc2.metric("EPS Est",  f"${row.get('EPS Est',0):.2f}")
                        dc3.metric("EPS Act",  f"${row.get('EPS Actual',0):.2f}")
                        dc4.metric("Price",    f"${row.get('Current Price',0):.2f}")

                        d1, d2, d3 = st.columns(3)
                        d1.metric("Drift 5D",   f"{row.get('Drift 5D %',0):+.1f}%")
                        d2.metric("Drift 10D",  f"{row.get('Drift 10D %',0):+.1f}%")
                        d3.metric("Drift 20D+", f"{row.get('Drift 20D+ %',0):+.1f}%")

                        st.caption(f"Historical: {row.get('Beat History','')}")
                        if direction == "BEAT":
                            st.success("📈 **PEAD Long:** Enter long position. Drift typically continues 20-60 days post-beat. Use ATR stop.")
                        else:
                            st.error("📉 **Negative drift expected:** Avoid new longs. Stock likely to continue lower.")

                st.dataframe(pead_df.drop(columns=["Signal"], errors="ignore").reset_index(drop=True), use_container_width=True)
        else:
            st.info("Click **▶ Scan PEAD** to find stocks with recent earnings surprises and ongoing drift opportunities.")

        with st.expander("ℹ What is PEAD and why does it work?"):
            st.markdown("""
**Post-Earnings Announcement Drift (PEAD)** was documented by Bernard & Thomas in 1989 and remains one of the most robust stock market anomalies.

**The pattern:** After a strong earnings beat, stocks continue to drift **upward for 30-60 days**.
After a miss, they continue **downward**.

**Why does it persist (why doesn't it get arbitraged away)?**
1. **Institutional underreaction**: Large funds can't reposition immediately after earnings — too much AUM to move quickly
2. **Analyst revision lag**: Analysts upgrade/raise targets slowly over weeks, each revision adds buying pressure
3. **Investor anchoring**: Retail investors anchor to the old price and buy dips, but institutions keep accumulating
4. **Options hedging**: Market makers buying delta-hedge through expiration adds mechanical buying

**Edge for retail traders:**
- No minimum lot size limitation (unlike institutions)
- Can enter same day as earnings
- Clear catalyst = clear stop level (below earnings-day low)

**The setup:**
- EPS beat > 5% surprise
- Revenue beat preferred (top-line confirms)
- Stock gaps up on earnings
- Holds above the opening price on earnings day (no gap fill = institutional support)
- Enter: day 1-3 post-earnings
- Stop: below earnings-day low
- Target: 15-25% gain over 30-45 days
            """)

    # ── 8. Squeeze Model ─────────────────────────────────────────────────────
    with ql[7]:
        st.markdown("#### 💥 Short Squeeze Setup Evidence Model")
        st.caption("An uncalibrated 0-100 evidence index based on short float, days-to-cover, RS rank, volume, stage, and float size")

        with st.expander("📚 What is a Short Squeeze? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it like a crowded exit in a fire drill

**What is short selling?**
When traders *short* a stock, they borrow shares and sell them, hoping the price drops. If the stock falls to $80 from $100, they buy back at $80 and pocket $20 profit. But if the stock rises instead — they *lose* money and must eventually buy back the shares to close their position.

**What is a squeeze?**
When a stock starts rising against short sellers, they panic and rush to buy back their borrowed shares — all at once. But there's only so many shares available. This desperate buying pushes the price even higher, which forces even more short sellers to panic-buy. It snowballs.

The result: a stock can jump 30%, 100%, or even 1000% (GameStop) in days or weeks during a squeeze.

---

**The 6 ingredients we measure:**

| Ingredient | What it means | Good sign |
|---|---|---|
| **Short Float %** | % of the company's shares that are currently borrowed and sold short | Higher = more potential fuel for a squeeze |
| **Days to Cover** | At the average daily volume, how many days would it take all short sellers to buy back? | 5+ days = shorts are trapped |
| **RS Rank** | Is the stock already moving UP against short sellers? | Higher RS = momentum already working against shorts |
| **Volume Ratio** | Is trading volume unusually high? (a catalyst may be happening) | 2×+ = something is triggering the move |
| **Stage** | Is the stock in a confirmed uptrend (Stage 2)? | Stage 2 = trend is working against shorts |
| **Float Size** | How many shares are available to trade? | Smaller float = fewer shares = bigger price impact per buyer |

---

**Sector matters for short interest:**
- Biotech stocks typically have 15-25% short interest (normal for that sector, drug trial risk)
- Utility stocks with 15% short interest are extremely unusual — that's a much stronger signal
- The scanner automatically calibrates what "high" means for each sector

---

**Squeeze Score 0-100:**
- **75-100** → High setup evidence. Monitor for an independent volume/news catalyst.
- **55-74** → Moderate. Conditions exist. Watch for a news/volume trigger.
- **35-54** → Low. Some conditions, not enough for conviction.
- **Below 35** → Unlikely. Not worth watching for squeeze specifically.

---

**How to trade a squeeze:**
1. **Find:** Score ≥ 60, Short Float > sector elevated bar, stock in Stage 2
2. **Wait for catalyst:** Volume surge (2×+), news event, or sector move
3. **Enter:** On the day of the volume catalyst, after price breaks above a key resistance level
4. **Exit:** When RSI exceeds 80 (overbought) OR short interest drops significantly (squeeze over)
5. **Stop loss:** Below the catalyst day's low — if that breaks, the squeeze failed

**⚠️ Warning:** Squeezes are high-reward but also high-risk. A stock can drop just as fast as it rises. Always use a stop loss and trade with reduced position size.
            """)

        sq1, sq2, sq3 = st.columns([3, 1, 1])
        with sq1:
            sq_syms_input = st.text_input("Tickers (comma-sep, or blank for watchlist/universe)",
                                          key="sq_syms", placeholder="GME,AMC,BBBY or leave blank")
        with sq2:
            sq_min = st.slider("Min squeeze score", 0, 80, 35, 5, key="sq_min")
        with sq3:
            st.markdown("<br>", unsafe_allow_html=True)
            run_sq = st.button("▶ Scan Squeeze", key="run_sq", type="primary", use_container_width=True)

        if run_sq:
            if sq_syms_input.strip():
                sq_syms = [t.strip().upper() for t in sq_syms_input.split(",") if t.strip()]
            else:
                wl = load_watchlist()
                from app.shared.universe import get_universe
                sq_syms = wl if wl else get_universe("swing")
                sq_syms = [s for s in sq_syms if not s.endswith(".KL")]

            progress_bar = st.progress(0)
            def sq_cb(i, total, sym):
                progress_bar.progress(int(i/total*100))

            # Check if swing results available for faster scoring
            sw_df = st.session_state.get("df_swing", pd.DataFrame())
            sw_lookup = {}
            if sw_df is not None and not sw_df.empty and "symbol" in sw_df.columns:
                for _, r in sw_df.iterrows():
                    sw_lookup[r["symbol"]] = r.to_dict()

            with st.spinner(f"Scoring {len(sq_syms)} stocks for short squeeze setup evidence..."):
                sq_df = scan_squeeze(sq_syms, min_score=sq_min, progress_cb=sq_cb)
            progress_bar.progress(100)
            st.session_state["_sq_result"] = sq_df

        sq_df = st.session_state.get("_sq_result")
        if sq_df is not None:
            if sq_df.empty:
                st.info(f"No stocks scored above {sq_min} on squeeze setup evidence. Lower the threshold or try stocks with known high short interest.")
            else:
                st.metric("Squeeze Candidates", len(sq_df))
                for _, row in sq_df.head(15).iterrows():
                    score = row.get("squeeze_score", 0)
                    color = row.get("squeeze_color", "#888")
                    label = row.get("squeeze_label", "")

                    with st.expander(
                        f"{'🔥' if score >= 70 else '⚡' if score >= 50 else '👀'} {row['symbol']} | Score {score:.0f}/100 | {label}",
                        expanded=(score >= 70)
                    ):
                        r1, r2, r3, r4, r5 = st.columns(5)
                        r1.metric("Squeeze Score",   f"{score:.0f}/100")
                        r2.metric("Short Float %",   f"{row.get('short_pct_float',0):.1f}%",
                                  help=">15% = high. >25% = very high. >40% = extreme.")
                        r3.metric("Days to Cover",   f"{row.get('days_to_cover',0):.1f}",
                                  help="Days it would take all shorts to cover at avg volume. >5 = dangerous for shorts.")
                        r4.metric("Volume Ratio",    f"{row.get('volume_ratio',0):.1f}×")
                        r5.metric("RS Rank",         str(row.get("rs_rank", "—")))

                        # Component breakdown bar
                        st.markdown("**Score Breakdown:**")
                        components = {
                            "Short Float (30%)": row.get("c_short", 0),
                            "Days to Cover (20%)": row.get("c_dtc", 0),
                            "RS Rank (20%)": row.get("c_rs", 0),
                            "Volume (15%)": row.get("c_volume", 0),
                            "Stage (10%)": row.get("c_stage", 0),
                            "Float Size (5%)": row.get("c_float", 0),
                        }
                        for comp, val in components.items():
                            bar_color = "#22c55e" if val >= 60 else "#f59e0b" if val >= 35 else "#ef4444"
                            st.markdown(
                                f"<div style='display:flex;align-items:center;gap:8px;margin:2px 0'>"
                                f"<span style='width:180px;font-size:12px;color:#aaa'>{comp}</span>"
                                f"<div style='background:#2a2a2a;border-radius:3px;height:12px;width:160px'>"
                                f"<div style='background:{bar_color};height:100%;width:{val:.0f}%;border-radius:3px'></div></div>"
                                f"<span style='font-size:12px;color:{bar_color}'>{val:.0f}</span>"
                                f"</div>", unsafe_allow_html=True
                            )

                        float_m = row.get("float_m")
                        float_text = f"{float(float_m):.0f}M shares" if pd.notna(float_m) else "unavailable"
                        st.caption(f"Stage: {row.get('stage','?')} | Float: {float_text}")
                        if score >= 60:
                            st.info("💡 Elevated squeeze setup evidence. Confirm with an independent catalyst and volume; the score is not a probability or entry instruction.")

                st.divider()
                st.dataframe(sq_df[["symbol","squeeze_score","squeeze_label","short_pct_float",
                                     "days_to_cover","volume_ratio","rs_rank","stage"]].reset_index(drop=True),
                             use_container_width=True)
        else:
            st.info("Click **▶ Scan Squeeze** to score short squeeze setup evidence.")



# ─── Excel Export Helper ──────────────────────────────────────────────────────

def _df_to_excel_bytes(sheets: dict) -> bytes | None:
    """Convert {sheet_name: DataFrame} to Excel bytes. Returns None if openpyxl not installed."""
    import io
    try:
        import openpyxl  # noqa: F401
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as w:
            for name, df in sheets.items():
                if df is not None and not df.empty:
                    df.to_excel(w, sheet_name=str(name)[:31], index=False)
        return buf.getvalue()
    except ImportError:
        return None
    except Exception:
        return None


# ─── Valuation Lab Tab ────────────────────────────────────────────────────────

def _valuation_lab_tab():
    from app.valuation.dcf import run_dcf
    from app.valuation.quality_scores import run_full_quality
    from app.valuation.screener import (
        screen_magic_formula, screen_graham, compute_canslim, screen_dividend,
        compute_graham_number, compute_magic_formula,
    )
    from app.valuation.comps import build_comps

    st.markdown("### 💰 Professional Valuation Lab")
    st.caption("DCF Intrinsic Value · Piotroski / Altman Z / Beneish M · Magic Formula · Graham Number · Peer Comps")

    vtabs = st.tabs(["📐 DCF Model", "🏆 Quality Scores", "🎯 Pro Screeners", "📊 Peer Comps"])

    # ── DCF Model ──────────────────────────────────────────────────────────────
    with vtabs[0]:
        st.subheader("📐 Discounted Cash Flow (DCF) Valuation")
        st.caption(
            "Two-stage model: high-growth phase → terminal value. "
            "WACC computed from live 10-year treasury rate + beta + equity risk premium (5.5%)."
        )

        with st.expander("📚 What is DCF? (Professional primer)", expanded=False):
            st.markdown("""
**DCF (Discounted Cash Flow)** is the foundational valuation method used by every investment bank,
private equity firm, and institutional investor.

**Core idea:** A company is worth the sum of all future cash flows it will generate, discounted back
to today's value. A dollar received in 10 years is worth less than a dollar today.

**Formula:**
`Intrinsic Value = Σ(FCF_t / (1+WACC)^t) + Terminal Value / (1+WACC)^n`

**Key inputs:**
| Input | What it is | How we compute it |
|---|---|---|
| **FCF** | Free Cash Flow = Operating CF - Capex | From Yahoo Finance cash flow statement |
| **WACC** | Weighted Average Cost of Capital | Beta × Equity Risk Premium + Risk-Free Rate |
| **Growth rate** | Expected FCF growth | Analyst estimates or historical CAGR |
| **Terminal growth** | Long-run GDP growth (default 2.5%) | Conservative floor |

**Margin of Safety** = Buffer below intrinsic value. Graham recommended 25-50%.
A stock at $100 intrinsic value bought at $75 (25% MoS) gives you room to be wrong.
            """)

        c1, c2, c3 = st.columns([2, 1, 1])
        with c1:
            dcf_ticker = st.text_input("Ticker", placeholder="AAPL, MSFT, 1155.KL", key="dcf_ticker").strip().upper()
        with c2:
            dcf_years  = st.slider("Projection years", 5, 15, 10, key="dcf_years")
        with c3:
            dcf_mos    = st.slider("Margin of Safety %", 0, 50, 25, key="dcf_mos")

        with st.expander("⚙️ Override assumptions (optional)"):
            oc1, oc2, oc3 = st.columns(3)
            dcf_custom_g    = oc1.number_input("Growth rate % (0 = auto)", 0.0, 40.0, 0.0, step=0.5, key="dcf_g")
            dcf_custom_wacc = oc2.number_input("WACC % (0 = auto)",        0.0, 30.0, 0.0, step=0.5, key="dcf_wacc")
            dcf_tg          = oc3.number_input("Terminal growth %", 1.0,  5.0, 2.5, step=0.1, key="dcf_tg")

        run_dcf_btn = st.button("▶ Run DCF Valuation", key="run_dcf", type="primary")
        if run_dcf_btn and dcf_ticker:
            with st.spinner(f"Running DCF for {dcf_ticker}..."):
                res = run_dcf(
                    dcf_ticker,
                    projection_years=dcf_years,
                    terminal_growth=dcf_tg / 100,
                    custom_growth_rate=dcf_custom_g if dcf_custom_g > 0 else None,
                    custom_wacc=dcf_custom_wacc if dcf_custom_wacc > 0 else None,
                    margin_of_safety_pct=dcf_mos,
                )
            st.session_state["_val_dcf_result"] = res

        res = st.session_state.get("_val_dcf_result")
        if not res:
            st.info("Enter a ticker and click **▶ Run DCF Valuation** to begin.")
            return

        if res.get("error"):
            st.error(res["error"])
            return

        # ── Results ────────────────────────────────────────────────────────────
        price = res["current_price"]
        iv    = res["intrinsic_value"]
        up    = res["upside_pct"]
        mos_px = res["margin_of_safety_price"]

        up_color = "#22c55e" if up > 0 else "#ef4444"

        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Current Price",    f"${price:.2f}")
        m2.metric("Intrinsic Value",  f"${iv:.2f}")
        m3.markdown(f"**Upside / Downside**<br>"
                    f"<span style='font-size:1.8em;font-weight:bold;color:{up_color}'>{up:+.1f}%</span>",
                    unsafe_allow_html=True)
        m4.metric("MoS Entry Price",  f"${mos_px:.2f}",
                  help=f"Buy at or below this price to have a {dcf_mos}% margin of safety")
        m5.metric("WACC Used",        f"{res['wacc']:.1%}")

        # Model assumptions
        a1, a2, a3, a4 = st.columns(4)
        a1.metric("Beta",              f"{res['beta']:.2f}")
        a2.metric("Risk-Free Rate",    f"{res['risk_free_rate']:.2%}")
        a3.metric("Growth Rate",       f"{res['growth_rate']:.1%}")
        a4.metric("Terminal Growth",   f"{res['terminal_growth']:.1%}")

        tv_pct = res["tv_pct_of_ev"]
        if tv_pct > 70:
            st.warning(f"⚠️ Terminal value is {tv_pct:.0f}% of enterprise value — model is highly sensitive to terminal growth assumption. Check sensitivity table.")
        else:
            st.info(f"Terminal value = {tv_pct:.0f}% of EV. Growth phase captures {100-tv_pct:.0f}%.")

        st.divider()

        col_proj, col_sens = st.columns(2)
        with col_proj:
            st.markdown("**Projected FCF Cash Flows**")
            proj_df = res["projection_df"]
            st.dataframe(proj_df, use_container_width=True, hide_index=True)

            fig_fcf = go.Figure(go.Bar(
                x=proj_df["Year"], y=proj_df["PV of FCF ($M)"],
                marker_color=["#22c55e" if p == "Growth" else "#f59e0b" for p in proj_df["Phase"]],
                name="PV of FCF",
            ))
            fig_fcf.update_layout(
                title="Present Value of Projected FCFs ($M)",
                template="plotly_dark", height=280,
                paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                margin=dict(l=20, r=20, t=40, b=20),
            )
            st.plotly_chart(fig_fcf, use_container_width=True, key="dcf_fcf_bar")

        with col_sens:
            st.markdown("**Sensitivity Analysis** — Intrinsic Value by WACC × Growth Rate")
            st.caption("Green cells = above current price. Red = below. Current assumptions highlighted.")
            sens_df = res["sensitivity_df"]

            # Color-code the sensitivity table
            def _color_sens(val):
                try:
                    num = float(str(val).replace("$", "").replace("neg.", "-999"))
                    return f"color: {'#22c55e' if num > price else '#ef4444'}"
                except Exception:
                    return ""

            st.dataframe(
                sens_df.style.applymap(_color_sens),
                use_container_width=True,
            )

        # Excel export
        xlsx = _df_to_excel_bytes({
            "DCF Projections": proj_df,
            "Sensitivity": sens_df.reset_index(),
        })
        if xlsx:
            st.download_button(
                "📥 Export to Excel", xlsx,
                f"{dcf_ticker}_DCF_Valuation.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="dcf_xl",
            )

    # ── Quality Scores ─────────────────────────────────────────────────────────
    with vtabs[1]:
        st.subheader("🏆 Accounting Quality & Risk Scores")
        st.caption("Piotroski F-Score · Altman Z-Score · Beneish M-Score (manipulation detector) · DuPont ROE decomposition")

        with st.expander("📚 What these scores measure", expanded=False):
            st.markdown("""
| Model | Created by | What it detects | Range |
|---|---|---|---|
| **Piotroski F-Score** | Joseph Piotroski (2000) | Accounting quality, financial strength | 0-9 (7+ = strong) |
| **Altman Z-Score** | Edward Altman (1968) | Bankruptcy probability | Z>2.99 safe; Z<1.81 distress |
| **Beneish M-Score** | Messod Beneish (1999) | Earnings manipulation | M>-1.78 = risk |
| **DuPont ROE** | E.I. du Pont (1920s) | What drives return on equity | Decomposed to 3 factors |

**Piotroski F-Score** is widely used by institutional investors to identify fundamentally improving companies.
A score of 7-9 historically produced 23% annual returns in Piotroski's original research.

**Altman Z-Score** was 72% accurate in predicting bankruptcies 2 years in advance.
Firms in the "grey zone" (1.81–2.99) are at elevated risk.

**Beneish M-Score** detected Enron's accounting fraud before the SEC did.
Used by forensic accountants and institutional short-sellers.
            """)

        qs_ticker = st.text_input("Ticker", placeholder="e.g. AAPL, NVDA, 1155.KL", key="qs_ticker").strip().upper()
        run_qs = st.button("▶ Analyse Quality", key="run_qs", type="primary")

        if run_qs and qs_ticker:
            with st.spinner(f"Running quality analysis for {qs_ticker}..."):
                qres = run_full_quality(qs_ticker)
            st.session_state["_val_quality_result"] = qres

        qres = st.session_state.get("_val_quality_result")
        if not qres:
            st.info("Enter a ticker above and click **▶ Analyse Quality**.")
        else:
            grade = qres["quality_grade"]
            grade_color = {"A": "#22c55e", "B": "#40c4ff", "C": "#f59e0b", "D": "#ef4444"}.get(grade, "#888")

            g1, g2, g3 = st.columns([1, 2, 3])
            g1.markdown(f"**Overall Quality Grade**<br>"
                        f"<span style='font-size:3em;font-weight:bold;color:{grade_color}'>{grade}</span>",
                        unsafe_allow_html=True)
            with g2:
                st.markdown(f"**{qres['company_name']}**")
                if qres["flags"]:
                    for f in qres["flags"]:
                        st.warning(f)
                else:
                    st.success("No critical quality flags detected.")
            with g3:
                p = qres["piotroski"]
                a = qres["altman"]
                b = qres["beneish"]
                st.metric("Piotroski F-Score", f"{p['f_score']}/9 — {p['grade']}")
                z = a.get("z_score")
                st.metric("Altman Z-Score", f"{z:.2f} — {a['zone']}" if z else f"N/A — {a['zone']}")
                m = b.get("m_score")
                st.metric("Beneish M-Score", f"{m:.2f} — {b['risk']}" if m else f"N/A — {b['risk']}")

            st.divider()

            pcol, zcol, bcol = st.columns(3)

            # Piotroski detail
            with pcol:
                st.markdown(f"#### Piotroski F-Score: **{p['f_score']}/9**")
                st.markdown(f"<span style='color:{p['color']};font-weight:bold'>{p['grade']}</span>",
                            unsafe_allow_html=True)
                for criterion, passed in p["scores"].items():
                    icon = "✅" if passed else "❌"
                    st.markdown(f"{icon} {criterion}")

            # Altman Z detail
            with zcol:
                st.markdown("#### Altman Z-Score")
                if z:
                    fig_z = go.Figure(go.Indicator(
                        mode="gauge+number",
                        value=min(z, 5.0),
                        title={"text": "Z-Score"},
                        gauge={
                            "axis": {"range": [0, 5]},
                            "bar": {"color": a["color"]},
                            "steps": [
                                {"range": [0, 1.81], "color": "#fee2e2"},
                                {"range": [1.81, 2.99], "color": "#fef9c3"},
                                {"range": [2.99, 5], "color": "#dcfce7"},
                            ],
                            "threshold": {"line": {"color": "white", "width": 2}, "value": z}
                        }
                    ))
                    fig_z.update_layout(height=200, template="plotly_dark", paper_bgcolor="#0f1117",
                                        margin=dict(l=10, r=10, t=40, b=10))
                    st.plotly_chart(fig_z, use_container_width=True, key="z_gauge")
                    st.markdown(f"**Zone:** {a['zone']}")
                    st.caption(a["note"])
                    for k, v in a.get("components", {}).items():
                        st.markdown(f"- {k}: `{v}`")
                else:
                    st.info(a["note"])

            # Beneish M detail
            with bcol:
                st.markdown("#### Beneish M-Score")
                if m:
                    st.markdown(f"**M = {m:.2f}**")
                    st.markdown(f"<span style='color:{b['color']};font-weight:bold'>{b['risk']}</span>",
                                unsafe_allow_html=True)
                    st.caption(b["note"])
                    st.markdown("**Component drivers:**")
                    for k, v in b.get("components", {}).items():
                        flag = "⚠️" if abs(v) > 1.2 else ""
                        st.markdown(f"{flag} {k}: `{v}`")
                else:
                    st.info(b["note"])

            # DuPont
            st.divider()
            st.markdown("#### DuPont ROE Decomposition")
            d = qres["dupont"]
            d1, d2, d3, d4, d5 = st.columns(5)
            d1.metric("Reported ROE",        f"{d['roe_reported']:.1f}%")
            d2.metric("Net Profit Margin",   f"{d['net_margin']:.1f}%")
            d3.metric("Asset Turnover",      f"{d['asset_turnover']:.2f}×")
            d4.metric("Equity Multiplier",   f"{d['equity_multiplier']:.2f}×")
            d5.metric("DuPont ROE Check",    f"{d['roe_dupont']:.1f}%")
            st.caption(f"**ROE Driver:** {d['driver']}")

    # ── Screeners ──────────────────────────────────────────────────────────────
    with vtabs[2]:
        st.subheader("🎯 Professional Investment Screeners")
        st.caption("Magic Formula · Graham Number · CANSLIM · Dividend Quality")

        sc_tabs = st.tabs(["🔮 Magic Formula", "📐 Graham Number", "📈 CANSLIM", "💰 Dividend Quality"])

        with sc_tabs[0]:
            st.markdown("#### Greenblatt's Magic Formula Screener")
            st.caption("Rank by Earnings Yield (EBIT/EV) + Return on Invested Capital (ROIC). High both = cheap quality business.")
            with st.expander("📚 What is Magic Formula investing?"):
                st.markdown("""
Joel Greenblatt's *The Little Book That Beats the Market* (2005) showed a simple two-factor model:

1. **Earnings Yield** = EBIT / Enterprise Value → measures **cheapness**
   - High EY = you get a lot of earnings per dollar of enterprise value
   - Opposite of EV/EBIT multiple — high EY means low multiple

2. **Return on Invested Capital (ROIC)** = EBIT / (Net Working Capital + Fixed Assets) → measures **quality**
   - High ROIC = company generates high returns on the capital it deploys
   - Means the business has a **competitive moat**

**The strategy:** Rank all stocks by EY (separately) and ROIC (separately).
Add both ranks. Lowest combined rank = best Magic Formula stock.

Historically produced ~30% annual returns in backtests (1988–2004). Real-world results are lower but still significant.
                """)

            mf_c1, mf_c2 = st.columns([3, 1])
            with mf_c1:
                mf_tickers_input = st.text_input(
                    "Tickers to screen (comma-sep, or leave blank for swing scan universe)",
                    key="mf_tickers",
                    placeholder="AAPL,MSFT,NVDA,GOOG — or leave blank",
                )
            with mf_c2:
                st.markdown("<br>", unsafe_allow_html=True)
                run_mf = st.button("▶ Screen", key="run_mf", type="primary", use_container_width=True)

            if run_mf:
                if mf_tickers_input.strip():
                    mf_syms = [t.strip().upper() for t in mf_tickers_input.split(",") if t.strip()]
                else:
                    wl = load_watchlist()
                    from app.shared.universe import get_universe
                    mf_syms = wl if wl else [s for s in get_universe("swing") if not s.endswith(".KL")]

                mf_prog = st.progress(0)
                def mf_cb(i, n, sym): mf_prog.progress(int(i/n*100))
                with st.spinner(f"Screening {len(mf_syms)} stocks..."):
                    mf_df = screen_magic_formula(mf_syms, progress_cb=mf_cb)
                mf_prog.progress(100)
                st.session_state["_val_mf_result"] = mf_df

            mf_df = st.session_state.get("_val_mf_result")
            if mf_df is not None and not mf_df.empty:
                st.metric("Stocks Ranked", len(mf_df))
                show_cols = [c for c in ["mf_rank","ticker","company_name","sector","current_price",
                                          "earnings_yield","roic","pe","ev_ebitda","ebit_m","ev_m"] if c in mf_df.columns]
                st.dataframe(mf_df[show_cols].reset_index(drop=True), use_container_width=True, hide_index=True)

                # Top 10 visual
                top10 = mf_df.head(10)
                fig_mf = go.Figure()
                fig_mf.add_trace(go.Bar(x=top10["ticker"], y=top10["earnings_yield"], name="Earnings Yield %",
                                        marker_color="#22c55e", yaxis="y"))
                fig_mf.add_trace(go.Scatter(x=top10["ticker"], y=top10["roic"], name="ROIC %",
                                            line=dict(color="#f59e0b", width=2), mode="lines+markers", yaxis="y2"))
                fig_mf.update_layout(
                    title="Top 10 Magic Formula — Earnings Yield vs ROIC",
                    yaxis=dict(title="Earnings Yield %", side="left"),
                    yaxis2=dict(title="ROIC %", overlaying="y", side="right"),
                    template="plotly_dark", height=320,
                    paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                    margin=dict(l=20, r=20, t=40, b=40),
                )
                st.plotly_chart(fig_mf, use_container_width=True, key="mf_chart")

                xlsx = _df_to_excel_bytes({"Magic Formula": mf_df[show_cols]})
                if xlsx:
                    st.download_button("📥 Export Excel", xlsx, "magic_formula_screen.xlsx",
                                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                       key="mf_xl")
            elif mf_df is not None:
                st.info("No stocks passed the Magic Formula screen criteria.")
            else:
                st.info("Click **▶ Screen** to rank stocks by Magic Formula.")

        with sc_tabs[1]:
            st.markdown("#### Benjamin Graham Number Screener")
            st.caption("Graham Number = √(22.5 × EPS × Book Value per Share). Stocks below Graham Number may be undervalued.")

            gn_c1, gn_c2 = st.columns([3, 1])
            with gn_c1:
                gn_input = st.text_input("Tickers (comma-sep, or blank for universe)",
                                         key="gn_tickers", placeholder="JNJ,BAC,INTC — or leave blank")
            with gn_c2:
                st.markdown("<br>", unsafe_allow_html=True)
                run_gn = st.button("▶ Screen", key="run_gn", type="primary", use_container_width=True)

            if run_gn:
                if gn_input.strip():
                    gn_syms = [t.strip().upper() for t in gn_input.split(",") if t.strip()]
                else:
                    wl = load_watchlist()
                    from app.shared.universe import get_universe
                    gn_syms = wl if wl else [s for s in get_universe("longterm") if not s.endswith(".KL")]

                gn_prog = st.progress(0)
                def gn_cb(i, n, sym): gn_prog.progress(int(i/n*100))
                with st.spinner(f"Computing Graham Numbers for {len(gn_syms)} stocks..."):
                    gn_df = screen_graham(gn_syms, progress_cb=gn_cb)
                gn_prog.progress(100)
                st.session_state["_val_graham_result"] = gn_df

            gn_df = st.session_state.get("_val_graham_result")
            if gn_df is not None and not gn_df.empty:
                undervalued = gn_df[gn_df["margin_of_safety_pct"] > 0] if "margin_of_safety_pct" in gn_df.columns else pd.DataFrame()
                st.metric("Undervalued Stocks Found", len(undervalued))
                show_g = [c for c in ["ticker","company_name","sector","current_price",
                                       "graham_number","margin_of_safety_pct","eps","bvps","pe","pb","verdict"] if c in gn_df.columns]
                for _, row in gn_df.head(30).iterrows():
                    mos = row.get("margin_of_safety_pct", 0)
                    color = row.get("verdict_color", "#888")
                    with st.expander(
                        f"**{row['ticker']}** — Graham: ${row.get('graham_number','N/A')} | Current: ${row.get('current_price','N/A')} | MoS: {mos:+.0f}%",
                        expanded=(mos > 20)
                    ):
                        gc1, gc2, gc3, gc4 = st.columns(4)
                        gc1.metric("Current Price",  f"${row.get('current_price',0):.2f}")
                        gc2.metric("Graham Number",  f"${row.get('graham_number',0):.2f}" if row.get("graham_number") else "N/A")
                        gc3.metric("EPS",            f"${row.get('eps',0):.2f}")
                        gc4.metric("Book Value/Sh",  f"${row.get('bvps',0):.2f}")
                        st.markdown(f"<span style='color:{color};font-weight:bold'>{row.get('verdict','')}</span>",
                                    unsafe_allow_html=True)
                        st.caption(f"P/E: {row.get('pe','N/A')} | P/B: {row.get('pb','N/A')} | Sector: {row.get('sector','')}")

                xlsx = _df_to_excel_bytes({"Graham Screen": gn_df[show_g]})
                if xlsx:
                    st.download_button("📥 Export Excel", xlsx, "graham_screen.xlsx",
                                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                       key="gn_xl")
            elif gn_df is not None:
                st.info("No qualifying stocks found.")
            else:
                st.info("Click **▶ Screen** to compute Graham Numbers.")

        with sc_tabs[2]:
            st.markdown("#### CANSLIM Criteria Checker (O'Neil)")
            st.caption("7-criteria growth stock system. 5+ criteria = Strong CANSLIM candidate.")
            with st.expander("📚 CANSLIM explained"):
                st.markdown("""
William O'Neil's CANSLIM system identified the best-performing growth stocks before their big moves:

| Letter | Criteria | What to look for |
|---|---|---|
| **C** | Current quarterly EPS | >25% growth YoY |
| **A** | Annual earnings growth | >25% over 3 years |
| **N** | New product/highs | Within 15% of 52-week high |
| **S** | Supply/demand | Volume surge — institutions buying |
| **L** | Leader in industry | Top RS rank in sector |
| **I** | Institutional support | >30% institutional ownership |
| **M** | Market direction | Stock above 50-day SMA |

CANSLIM works best in bull markets. In bear markets, fewer stocks will score well — that itself is a market signal.
                """)

            cl_ticker = st.text_input("Single ticker for CANSLIM check", placeholder="NVDA, AAPL", key="cl_ticker").strip().upper()
            run_cl = st.button("▶ Check CANSLIM", key="run_cl", type="primary")

            if run_cl and cl_ticker:
                with st.spinner(f"Running CANSLIM check for {cl_ticker}..."):
                    cl_res = compute_canslim(cl_ticker)
                st.session_state["_val_canslim_result"] = cl_res

            cl_res = st.session_state.get("_val_canslim_result")
            if cl_res and not cl_res.get("error"):
                score = cl_res["canslim_score"]
                color = cl_res["color"]
                st.markdown(
                    f"**{cl_res.get('company_name', cl_ticker)}** — "
                    f"<span style='color:{color};font-weight:bold;font-size:1.2em'>{cl_res['grade']}</span> "
                    f"({score}/{cl_res['canslim_max']} criteria met)",
                    unsafe_allow_html=True,
                )
                for c in cl_res["checks"]:
                    icon = "✅" if c["pass"] else "❌"
                    st.markdown(
                        f"{icon} **{c['label']}** — {c['value']} _(target: {c['target']})_"
                    )
            elif cl_res and cl_res.get("error"):
                st.error(cl_res["error"])
            else:
                st.info("Enter a ticker and click **▶ Check CANSLIM**.")

        with sc_tabs[3]:
            st.markdown("#### Dividend Quality Screener")
            st.caption("Score dividend sustainability: yield, payout ratio, FCF coverage, revenue growth.")

            dv_c1, dv_c2, dv_c3 = st.columns([3, 1, 1])
            with dv_c1:
                dv_input = st.text_input("Tickers (blank = universe)", key="dv_tickers",
                                          placeholder="JNJ,KO,PEP,O — or leave blank")
            with dv_c2:
                dv_min_yield = st.number_input("Min yield %", 0.5, 15.0, 2.0, step=0.5, key="dv_yield")
            with dv_c3:
                st.markdown("<br>", unsafe_allow_html=True)
                run_dv = st.button("▶ Screen", key="run_dv", type="primary", use_container_width=True)

            if run_dv:
                if dv_input.strip():
                    dv_syms = [t.strip().upper() for t in dv_input.split(",") if t.strip()]
                else:
                    wl = load_watchlist()
                    from app.shared.universe import get_universe
                    dv_syms = wl if wl else [s for s in get_universe("longterm") if not s.endswith(".KL")]

                dv_prog = st.progress(0)
                def dv_cb(i, n, sym): dv_prog.progress(int(i/n*100))
                with st.spinner(f"Screening {len(dv_syms)} stocks..."):
                    dv_df = screen_dividend(dv_syms, min_yield=dv_min_yield, progress_cb=dv_cb)
                dv_prog.progress(100)
                st.session_state["_val_dv_result"] = dv_df

            dv_df = st.session_state.get("_val_dv_result")
            if dv_df is not None and not dv_df.empty:
                st.metric("Qualifying Dividend Stocks", len(dv_df))
                show_dv = [c for c in ["ticker","company_name","sector","current_price",
                                        "dividend_yield_pct","annual_dps","payout_ratio_pct",
                                        "fcf_coverage","revenue_growth_pct",
                                        "sustainability_score","grade"] if c in dv_df.columns]
                st.dataframe(dv_df[show_dv].reset_index(drop=True), use_container_width=True, hide_index=True)

                if "dividend_yield_pct" in dv_df.columns and "ticker" in dv_df.columns:
                    fig_dv = px.bar(
                        dv_df.head(20),
                        x="ticker", y="dividend_yield_pct",
                        color="grade" if "grade" in dv_df.columns else None,
                        title="Dividend Yield — Top 20",
                        color_discrete_map={"A": "#22c55e", "B": "#40c4ff", "C": "#f59e0b", "D": "#ef4444"},
                    )
                    fig_dv.update_layout(template="plotly_dark", height=280, paper_bgcolor="#0f1117",
                                         plot_bgcolor="#161b27", margin=dict(l=20, r=20, t=40, b=40))
                    st.plotly_chart(fig_dv, use_container_width=True, key="dv_bar")

                xlsx = _df_to_excel_bytes({"Dividend Screen": dv_df[show_dv]})
                if xlsx:
                    st.download_button("📥 Export Excel", xlsx, "dividend_screen.xlsx",
                                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                       key="dv_xl")
            elif dv_df is not None:
                st.info("No stocks met the minimum dividend yield threshold.")
            else:
                st.info("Click **▶ Screen** to run the dividend quality screen.")

    # ── Peer Comps ─────────────────────────────────────────────────────────────
    with vtabs[3]:
        st.subheader("📊 Comparable Company Analysis (Trading Comps)")
        st.caption(
            "Build a peer multiples table and derive implied valuation. "
            "Median peer P/E, EV/EBITDA, P/S, and P/B applied to company metrics → implied price range."
        )
        with st.expander("📚 How comps analysis works"):
            st.markdown("""
Trading comps is how investment banks and hedge funds value companies.

**Steps:**
1. Select a peer group (similar sector, size, business model)
2. Compute trading multiples for every peer: P/E, EV/EBITDA, EV/Revenue, P/B, P/S
3. Take the peer **median** for each multiple
4. Apply median multiple to the target company's own metrics (EPS, EBITDA, Revenue, Book Value)
5. Average implied prices = consensus valuation from the peer group

**Premium/Discount:** If the target trades at a 20% premium to peers on P/E — is it justified by
higher growth? Better margins? A durable moat? This is where professional judgment comes in.

**Limitations:** Comps only work if the peer group is truly comparable. A fast-growing SaaS company
should not be valued against a stagnant legacy software vendor.
            """)

        cp_ticker = st.text_input("Ticker for comps analysis", placeholder="AAPL, MSFT, 1155.KL",
                                   key="cp_ticker").strip().upper()
        run_cp = st.button("▶ Run Comps Analysis", key="run_cp", type="primary")

        if run_cp and cp_ticker:
            with st.spinner(f"Fetching peer data for {cp_ticker}..."):
                cp_res = build_comps(cp_ticker)
            st.session_state["_val_comps_result"] = cp_res

        cp_res = st.session_state.get("_val_comps_result")
        if not cp_res:
            st.info("Enter a ticker above and click **▶ Run Comps Analysis**.")
        elif cp_res.get("error"):
            st.error(cp_res["error"])
        else:
            price = cp_res["current_price"]
            avg_iv = cp_res.get("avg_implied_price")
            avg_up = cp_res.get("avg_upside_pct")

            cm1, cm2, cm3, cm4 = st.columns(4)
            cm1.metric("Current Price",   f"${price:.2f}")
            if avg_iv:
                up_color = "#22c55e" if avg_up and avg_up > 0 else "#ef4444"
                cm2.metric("Avg Implied Price", f"${avg_iv:.2f}")
                cm3.markdown(f"**Implied Upside**<br>"
                             f"<span style='color:{up_color};font-size:1.5em;font-weight:bold'>{avg_up:+.1f}%</span>",
                             unsafe_allow_html=True)
            cm4.metric("Peer Count", cp_res["peer_count"])

            # Implied prices by method
            imp = cp_res.get("implied_prices", {})
            if imp:
                st.markdown("**Implied Price Range by Multiple Method:**")
                imp_cols = st.columns(len(imp))
                for col, (method, iv) in zip(imp_cols, imp.items()):
                    diff = (iv / price - 1) * 100 if price > 0 else 0
                    c = "#22c55e" if diff > 0 else "#ef4444"
                    col.markdown(
                        f"<div style='background:#1e1e2e;border-radius:8px;padding:10px;text-align:center'>"
                        f"<div style='color:#888;font-size:11px'>{method}</div>"
                        f"<div style='font-size:18px;font-weight:bold;color:white'>${iv:.2f}</div>"
                        f"<div style='color:{c};font-size:12px'>{diff:+.0f}%</div>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )

            st.divider()
            # Premium/discount vs peers
            pd_data = cp_res.get("premium_discount", {})
            if pd_data:
                st.markdown("**Premium / Discount to Peer Medians:**")
                pd_cols = st.columns(len(pd_data))
                for col, (metric, pct) in zip(pd_cols, pd_data.items()):
                    c = "#ef4444" if pct > 20 else "#f59e0b" if pct > 0 else "#22c55e"
                    label = f"{pct:+.0f}% {'premium' if pct > 0 else 'discount'}"
                    col.markdown(
                        f"<div style='background:#1e1e2e;border-radius:8px;padding:8px;text-align:center'>"
                        f"<div style='color:#888;font-size:11px'>{metric}</div>"
                        f"<div style='color:{c};font-weight:bold'>{label}</div>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )

            # Full multiples table
            st.divider()
            st.markdown("**Full Peer Multiples Table:**")
            all_df = cp_res.get("all_df", pd.DataFrame())
            if not all_df.empty:
                # Highlight target row
                target_mask = all_df["ticker"] == cp_ticker

                def _hl(row):
                    if row.name in all_df[target_mask].index:
                        return ["background-color: #1e3a5f"] * len(row)
                    return [""] * len(row)

                display_df = all_df.drop(columns=["sector"], errors="ignore")
                st.dataframe(display_df.style.apply(_hl, axis=1),
                             use_container_width=True, hide_index=True)

                # Peer medians row
                peer_med = cp_res.get("peer_medians", {})
                if peer_med:
                    med_str = "  |  ".join(f"**{k}:** {v}" for k, v in peer_med.items())
                    st.caption(f"Peer medians — {med_str}")

                xlsx = _df_to_excel_bytes({"Comps Table": display_df})
                if xlsx:
                    st.download_button("📥 Export Excel", xlsx, f"{cp_ticker}_comps.xlsx",
                                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                       key="cp_xl")


# ─── Bursa Pro Tab ────────────────────────────────────────────────────────────

def _bursa_pro_tab():
    from app.malaysia.klci import (
        fetch_klci_data, fetch_constituent_snapshot,
        compute_sector_heatmap, KLCI_30, BURSA_SECTORS,
    )

    st.markdown("### 🇲🇾 Bursa Malaysia Professional Analytics")
    st.caption("FBM KLCI benchmark · Sector heatmap · Constituent performance vs index · Professional ratios")

    bp_tabs = st.tabs(["📊 KLCI Dashboard", "🌡️ Sector Heatmap", "🏆 Constituent Analysis", "📐 Bursa Valuation"])

    # ── KLCI Dashboard ─────────────────────────────────────────────────────────
    with bp_tabs[0]:
        st.subheader("FBM KLCI Index Dashboard")
        col_run, _ = st.columns([2, 5])
        with col_run:
            run_klci = st.button("▶ Refresh KLCI Data", key="run_klci", type="primary", use_container_width=True)

        if run_klci:
            with st.spinner("Fetching KLCI data..."):
                klci = fetch_klci_data(period="1y")
            st.session_state["_bursa_klci_result"] = klci

        klci = st.session_state.get("_bursa_klci_result")
        if not klci:
            st.info("Click **▶ Refresh KLCI Data** to load the index.")
        else:
            k1, k2, k3, k4, k5 = st.columns(5)
            k1.metric("KLCI Level",   f"{klci['level']:,.2f}")
            k2.metric("YTD Return",   f"{klci['return_ytd']:+.2f}%")
            k3.metric("1-Month",      f"{klci['return_1m']:+.2f}%")
            k4.metric("5-Day",        f"{klci['return_5d']:+.2f}%")
            k5.metric("RSI (14)",     f"{klci['rsi']:.0f}")

            sma50  = klci.get("sma50")
            sma200 = klci.get("sma200")
            level  = klci["level"]
            trend  = klci["trend"]

            t1, t2, t3 = st.columns(3)
            t1.metric("SMA50",  f"{sma50:,.2f}" if sma50 else "N/A",
                      f"{'Above ✓' if sma50 and level > sma50 else 'Below ✗'}")
            t2.metric("SMA200", f"{sma200:,.2f}" if sma200 else "N/A",
                      f"{'Above ✓' if sma200 and level > sma200 else 'Below ✗'}")
            t3.metric("Trend", trend)

            hist = klci.get("history")
            if hist is not None and not hist.empty:
                c = hist["Close"]
                fig_klci = go.Figure()
                fig_klci.add_trace(go.Scatter(x=hist.index, y=c, name="KLCI",
                                              line=dict(color="#40c4ff", width=2)))
                if sma50:
                    fig_klci.add_trace(go.Scatter(x=hist.index, y=c.rolling(50).mean(),
                                                  name="SMA50", line=dict(color="#f59e0b", width=1.5)))
                if sma200:
                    fig_klci.add_trace(go.Scatter(x=hist.index, y=c.rolling(200).mean(),
                                                  name="SMA200", line=dict(color="#ef4444", width=1.5)))
                fig_klci.update_layout(
                    title="FBM KLCI — 1 Year",
                    template="plotly_dark", height=350,
                    paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                    margin=dict(l=20, r=20, t=40, b=20),
                    xaxis_rangeslider_visible=False,
                )
                st.plotly_chart(fig_klci, use_container_width=True, key="klci_chart")

    # ── Sector Heatmap ─────────────────────────────────────────────────────────
    with bp_tabs[1]:
        st.subheader("Bursa Malaysia Sector Performance Heatmap")

        sh_c1, sh_c2 = st.columns([2, 1])
        with sh_c1:
            sh_period = st.selectbox("Performance window", ["5d", "1m", "3m"], index=1, key="sh_period")
            period_days = {"5d": 5, "1m": 20, "3m": 60}
        with sh_c2:
            st.markdown("<br>", unsafe_allow_html=True)
            run_sh = st.button("▶ Compute Sector Heatmap", key="run_sh", type="primary", use_container_width=True)

        if run_sh:
            sh_prog = st.progress(0)
            total_t = sum(len(v) for v in BURSA_SECTORS.values())
            def sh_cb(i, n, sym): sh_prog.progress(int(i/n*100))
            with st.spinner("Fetching sector data..."):
                sh_df = compute_sector_heatmap(
                    days=period_days.get(sh_period, 20),
                    progress_cb=sh_cb,
                )
            sh_prog.progress(100)
            st.session_state["_bursa_sector_result"] = sh_df

        sh_df = st.session_state.get("_bursa_sector_result")
        if sh_df is not None and not sh_df.empty:
            # Heatmap-style bar chart
            colors = ["#22c55e" if s == "LEADING" else "#ef4444" if s == "LAGGING" else "#f59e0b"
                      for s in sh_df.get("status", [])]
            fig_sh = go.Figure(go.Bar(
                x=sh_df["avg_return"],
                y=sh_df["sector"],
                orientation="h",
                marker_color=colors,
                text=[f"{v:+.1f}%" for v in sh_df["avg_return"]],
                textposition="outside",
            ))
            fig_sh.update_layout(
                title=f"Bursa Sector Performance ({sh_period})",
                xaxis_title="Average Return %",
                template="plotly_dark", height=400,
                paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                margin=dict(l=160, r=60, t=40, b=40),
            )
            st.plotly_chart(fig_sh, use_container_width=True, key="sh_bar")

            # Sector cards
            for _, row in sh_df.iterrows():
                status = row.get("status", "NEUTRAL")
                color  = "#22c55e" if status == "LEADING" else "#ef4444" if status == "LAGGING" else "#f59e0b"
                st.markdown(
                    f"<span style='color:{color};font-weight:bold'>{row['sector']}</span> — "
                    f"Avg {row['avg_return']:+.2f}% | Best: {row.get('best',0):+.2f}% | "
                    f"Worst: {row.get('worst',0):+.2f}% ({row.get('n',0)} stocks)",
                    unsafe_allow_html=True,
                )
        elif sh_df is not None:
            st.info("No sector data returned. Check internet connection.")
        else:
            st.info("Click **▶ Compute Sector Heatmap** to load sector performance.")

    # ── Constituent Analysis ───────────────────────────────────────────────────
    with bp_tabs[2]:
        st.subheader("FBM KLCI Constituent vs Benchmark Analysis")
        st.caption("Each constituent's return vs the KLCI index, RSI, P/E, and dividend yield.")

        ca_c1, ca_c2 = st.columns([3, 1])
        with ca_c1:
            ca_tickers_input = st.text_input(
                "Custom Bursa tickers (or leave blank for KLCI 30)",
                key="ca_tickers",
                placeholder="1155.KL, 1023.KL, 0166.KL — or leave blank for KLCI 30",
            )
        with ca_c2:
            st.markdown("<br>", unsafe_allow_html=True)
            run_ca = st.button("▶ Analyse Constituents", key="run_ca", type="primary", use_container_width=True)

        if run_ca:
            if ca_tickers_input.strip():
                ca_syms = [t.strip() for t in ca_tickers_input.split(",") if t.strip()]
            else:
                ca_syms = KLCI_30

            ca_prog = st.progress(0)
            def ca_cb(i, n, sym): ca_prog.progress(int(i/n*100))
            with st.spinner(f"Fetching data for {len(ca_syms)} constituents..."):
                ca_df = fetch_constituent_snapshot(ca_syms, progress_cb=ca_cb)
            ca_prog.progress(100)
            st.session_state["_bursa_const_result"] = ca_df

        ca_df = st.session_state.get("_bursa_const_result")
        if ca_df is not None and not ca_df.empty:
            st.metric("Constituents Loaded", len(ca_df))

            # Summary stats
            above = ca_df["above_sma50"].sum() if "above_sma50" in ca_df.columns else 0
            total_c = len(ca_df)
            pct_above = above / total_c * 100 if total_c > 0 else 0
            health = "🟢 Healthy" if pct_above > 60 else "🟡 Mixed" if pct_above > 40 else "🔴 Weak"

            s1, s2, s3 = st.columns(3)
            s1.metric("Above SMA50", f"{above}/{total_c}", f"{pct_above:.0f}% — {health}")
            s2.metric("Avg 20D Return", f"{ca_df['return_20d'].mean():+.2f}%" if "return_20d" in ca_df.columns else "N/A")
            s3.metric("vs KLCI (avg)", f"{ca_df['vs_klci'].mean():+.2f}%" if "vs_klci" in ca_df.columns else "N/A")

            # Leaders and laggards
            if "vs_klci" in ca_df.columns:
                leaders  = ca_df.nlargest(5, "vs_klci")
                laggards = ca_df.nsmallest(5, "vs_klci")

                lc, ll = st.columns(2)
                with lc:
                    st.markdown("**🟢 Leaders vs KLCI (20D)**")
                    for _, r in leaders.iterrows():
                        st.markdown(f"- **{r['ticker']}** ({r.get('name','')}) — {r['vs_klci']:+.2f}%")
                with ll:
                    st.markdown("**🔴 Laggards vs KLCI (20D)**")
                    for _, r in laggards.iterrows():
                        st.markdown(f"- **{r['ticker']}** ({r.get('name','')}) — {r['vs_klci']:+.2f}%")

            # Full table
            st.markdown("**Full Constituent Table:**")
            show_ca = [c for c in ["ticker","name","sector","price","return_5d","return_20d","return_60d",
                                    "vs_klci","rsi","above_sma50","pe","pb","div_yield","mktcap_b","roe"]
                       if c in ca_df.columns]
            st.dataframe(ca_df[show_ca].sort_values("vs_klci", ascending=False).reset_index(drop=True),
                         use_container_width=True, hide_index=True)

            # Scatter: Return vs RSI
            if "rsi" in ca_df.columns and "return_20d" in ca_df.columns:
                fig_ca = px.scatter(
                    ca_df, x="rsi", y="return_20d",
                    color="vs_klci" if "vs_klci" in ca_df.columns else None,
                    hover_data=["ticker","name","sector"],
                    title="RSI vs 20-Day Return (bubble = vs KLCI)",
                    color_continuous_scale="RdYlGn",
                    labels={"rsi": "RSI (14)", "return_20d": "20D Return %"},
                )
                fig_ca.add_vline(x=50, line_dash="dot", line_color="#888", opacity=0.5)
                fig_ca.add_hline(y=0,  line_dash="dot", line_color="#888", opacity=0.5)
                fig_ca.update_layout(template="plotly_dark", height=350,
                                     paper_bgcolor="#0f1117", plot_bgcolor="#161b27")
                st.plotly_chart(fig_ca, use_container_width=True, key="ca_scatter")

            xlsx = _df_to_excel_bytes({"KLCI Constituents": ca_df[show_ca]})
            if xlsx:
                st.download_button("📥 Export Excel", xlsx, "klci_constituents.xlsx",
                                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                   key="ca_xl")
        elif ca_df is not None:
            st.warning("No constituent data returned.")
        else:
            st.info("Click **▶ Analyse Constituents** to load KLCI constituent data.")

    # ── Bursa Valuation ───────────────────────────────────────────────────────
    with bp_tabs[3]:
        st.subheader("Bursa Malaysia Valuation — Individual Stock Deep Dive")
        st.caption("Bursa-specific analysis: NTA for property stocks, DY for REITs, loan growth for banks.")

        bv_ticker = st.text_input("Bursa ticker", placeholder="1155.KL, 5225.KL, 5109.KL",
                                   key="bv_ticker").strip().upper()
        run_bv = st.button("▶ Analyse", key="run_bv", type="primary")

        if run_bv and bv_ticker:
            with st.spinner(f"Fetching data for {bv_ticker}..."):
                try:
                    import yfinance as yf
                    from app.shared.utils import safe_float
                    t    = yf.Ticker(bv_ticker)
                    info = t.info or {}

                    price  = safe_float(info.get("currentPrice") or info.get("regularMarketPrice", 0))
                    pe     = safe_float(info.get("trailingPE", 0))
                    pb     = safe_float(info.get("priceToBook", 0))
                    bvps   = safe_float(info.get("bookValue", 0))
                    dy     = safe_float(info.get("dividendYield", 0)) * 100
                    roe    = safe_float(info.get("returnOnEquity", 0)) * 100
                    pm     = safe_float(info.get("profitMargins", 0)) * 100
                    rev_g  = safe_float(info.get("revenueGrowth", 0))
                    if abs(rev_g) < 0.5: rev_g *= 100
                    mcap   = safe_float(info.get("marketCap", 0))
                    sector = info.get("sector", "")
                    name   = info.get("longName", bv_ticker)

                    bv_result = {
                        "ticker": bv_ticker, "name": name, "sector": sector,
                        "price": price, "pe": pe, "pb": pb, "bvps": bvps,
                        "div_yield": dy, "roe": roe, "profit_margin": pm,
                        "revenue_growth": rev_g, "market_cap_b": mcap / 1e9,
                        "info": info,
                    }
                    st.session_state["_bv_result"] = bv_result
                except Exception as e:
                    st.error(f"Error fetching {bv_ticker}: {e}")

        bv_res = st.session_state.get("_bv_result")
        if bv_res:
            info   = bv_res["info"]
            name   = bv_res["name"]
            sector = bv_res["sector"]
            from app.shared.universe import MY_SECTOR_MAP, MY_INDUSTRY_MAP
            my_sector = MY_SECTOR_MAP.get(bv_res["ticker"], sector)

            st.markdown(f"**{name}** | {my_sector} | MCap: MYR {bv_res['market_cap_b']:.2f}B")
            st.divider()

            r1, r2, r3, r4 = st.columns(4)
            r1.metric("Price (MYR)", f"{bv_res['price']:.3f}")
            r2.metric("P/E", f"{bv_res['pe']:.1f}×" if bv_res['pe'] else "N/A")
            r3.metric("P/B", f"{bv_res['pb']:.2f}×" if bv_res['pb'] else "N/A")
            r4.metric("NTA/Share", f"MYR {bv_res['bvps']:.3f}" if bv_res['bvps'] else "N/A")

            r5, r6, r7, r8 = st.columns(4)
            r5.metric("Dividend Yield", f"{bv_res['div_yield']:.2f}%")
            r6.metric("ROE", f"{bv_res['roe']:.1f}%")
            r7.metric("Net Margin", f"{bv_res['profit_margin']:.1f}%")
            r8.metric("Revenue Growth", f"{bv_res['revenue_growth']:+.1f}%")

            # Sector-specific commentary
            st.divider()
            if "Financial" in my_sector or "Bank" in my_sector:
                st.markdown("**Banking Sector Focus:**")
                nim  = "NIM (Net Interest Margin) — key profitability metric for banks."
                st.info(f"ROE {bv_res['roe']:.1f}% — " + ("Excellent (>12% target for ASEAN banks)" if bv_res['roe'] >= 12 else "Below target for Malaysian banks"))
                st.caption("Key metrics to watch: NIM, Loan Growth %, NPL Ratio, CET1 Capital Ratio, Cost-to-Income Ratio")

            elif "Real Estate" in my_sector or "REIT" in my_sector:
                st.markdown("**REIT / Property Focus:**")
                nta_discount = (bv_res['price'] / bv_res['bvps'] - 1) * 100 if bv_res['bvps'] > 0 else 0
                if nta_discount < -10:
                    st.success(f"Trading at {abs(nta_discount):.0f}% **discount** to NTA — potentially undervalued for REIT")
                elif nta_discount > 20:
                    st.warning(f"Trading at {nta_discount:.0f}% **premium** to NTA — requires strong DPU growth justification")
                st.info(f"Dividend Yield {bv_res['div_yield']:.2f}% — " + ("Attractive for REIT" if bv_res['div_yield'] >= 5 else "Below average REIT yield of 5%"))
                st.caption("Key REIT metrics: DPU (Distribution Per Unit), Occupancy Rate, WALE, Gearing Ratio, NTA premium/discount")

            elif "Technology" in my_sector:
                st.markdown("**Technology / Semiconductor Focus:**")
                st.caption("Key metrics: Revenue growth, EBIT margin, order book, capex intensity, USD/MYR exposure")

            elif "Plantation" in my_sector:
                st.markdown("**Plantation Focus:**")
                st.caption("Key metrics: CPO price realisation, FFB yield (tonnes/ha), planted area, cost of production, Indonesia CPO export levy impact")

            else:
                st.markdown(f"**{my_sector} sector.**")

            # Historical price chart
            try:
                hist = yf.Ticker(bv_res["ticker"]).history(period="1y", interval="1d", auto_adjust=True)
                if not hist.empty:
                    fig_bv = go.Figure()
                    fig_bv.add_trace(go.Scatter(x=hist.index, y=hist["Close"],
                                                name=bv_res["ticker"], line=dict(color="#40c4ff", width=2)))
                    c = hist["Close"]
                    if len(c) >= 50:
                        fig_bv.add_trace(go.Scatter(x=hist.index, y=c.rolling(50).mean(),
                                                    name="SMA50", line=dict(color="#f59e0b", width=1.2)))
                    if len(c) >= 200:
                        fig_bv.add_trace(go.Scatter(x=hist.index, y=c.rolling(200).mean(),
                                                    name="SMA200", line=dict(color="#ef4444", width=1.2)))
                    fig_bv.update_layout(
                        title=f"{bv_res['name']} — 1Y Price (MYR)",
                        template="plotly_dark", height=320,
                        paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                        xaxis_rangeslider_visible=False,
                        margin=dict(l=20, r=20, t=40, b=20),
                    )
                    st.plotly_chart(fig_bv, use_container_width=True, key="bv_chart")
            except Exception:
                pass


def _confluence_scanner_tab():
    from app.confluence.engine import (
        SCENARIOS, SCENARIO_DESCRIPTIONS, REGIME_SCENARIO,
        SUB_SCORE_COLS, batch_confluence,
    )
    from app.market_scanner.data_sources import batch_fetch
    from app.market_scanner.universes import get_universe as ms_get_universe
    from app.quant.regime import detect_regime, REGIME_COLORS, REGIME_ADVICE

    st.subheader("🏆 Confluence Scanner — Scenario-Adaptive Stock Ranking")
    st.caption("Combines technical + fundamental + momentum signals into one score. Adjusts automatically to market regime.")
    st.warning("Research use only — not financial advice. Always verify with your own analysis.")

    # ── Regime banner ────────────────────────────────────────────────────────
    regime_data = detect_regime()
    regime      = regime_data.get("regime", "UNKNOWN")
    r_color     = REGIME_COLORS.get(regime, "#888888")
    r_summary   = regime_data.get("summary", "")
    r_advice    = regime_data.get("advice", ("", ""))

    st.markdown(
        f"<div style='background:{r_color}22;border-left:4px solid {r_color};"
        f"padding:10px 16px;border-radius:6px;margin-bottom:12px'>"
        f"<b style='color:{r_color}'>Market Regime: {regime}</b>&nbsp;&nbsp;"
        f"<span style='color:#ccc'>{r_summary}</span><br>"
        f"<small style='color:#aaa'>{r_advice[1] if isinstance(r_advice, tuple) and len(r_advice) > 1 else ''}</small>"
        f"</div>",
        unsafe_allow_html=True,
    )

    auto_scenario = REGIME_SCENARIO.get(regime, "quality_growth")

    # ── Controls ─────────────────────────────────────────────────────────────
    col_a, col_b, col_c, col_d = st.columns([2, 1, 1, 1])

    with col_a:
        scenario_labels = list(SCENARIOS.values())
        scenario_keys   = list(SCENARIOS.keys())
        sel_label = st.selectbox(
            "Scenario",
            scenario_labels,
            index=0,
            key="conf_scenario",
            help="Auto uses regime-detected strategy. Others override manually.",
        )
        sel_scenario = scenario_keys[scenario_labels.index(sel_label)]
        active_scenario = auto_scenario if sel_scenario == "auto" else sel_scenario
        st.caption(f"_{SCENARIO_DESCRIPTIONS.get(sel_scenario, '')}_{' → **' + SCENARIOS.get(active_scenario,'') + '**' if sel_scenario == 'auto' else ''}")

    with col_b:
        market = st.selectbox("Market", ["US", "MY", "Watchlist"], key="conf_market")

    with col_c:
        max_tickers = st.number_input(
            "Max tickers (0 = all)", min_value=0, max_value=10000,
            value=0,
            step=10, key="conf_max_t",
        )

    with col_d:
        st.markdown("<br>", unsafe_allow_html=True)
        run_btn = st.button("▶ Run Scan", type="primary", key="conf_run")

    if run_btn:
        st.session_state["_conf_trigger"]  = True
        st.session_state["_conf_scenario"] = active_scenario
        st.session_state["_conf_market"]   = market
        st.session_state["_conf_max"]      = int(max_tickers)

    if st.session_state.get("_conf_trigger", False):
        st.session_state["_conf_trigger"] = False
        _scenario = st.session_state.get("_conf_scenario", "quality_growth")
        _market   = st.session_state.get("_conf_market", "US")
        _max_t    = st.session_state.get("_conf_max", 100)

        progress = st.progress(0, text="Loading universe...")
        status   = st.empty()

        try:
            if _market == "Watchlist":
                wl = load_watchlist()
                if not wl:
                    st.error("Watchlist is empty. Add symbols in Settings.")
                    progress.empty()
                    return
                tickers = wl[:_max_t] if _max_t else wl
                mkt_code = "US"
            else:
                univ_df  = ms_get_universe(market_mode=_market)
                tickers  = univ_df["ticker"].tolist()
                if _max_t:
                    tickers = tickers[:_max_t]
                mkt_code = _market

            progress.progress(5, text=f"Universe: {len(tickers)} tickers. Fetching data...")

            def _cb(i, total, sym):
                pct = 5 + int((i / total) * 80)
                progress.progress(pct, text=f"Fetching {sym} ({i+1}/{total})")
                status.text(sym)

            raw_df = batch_fetch(tickers, market=mkt_code, progress_cb=_cb, use_cache=True)

            if raw_df.empty:
                st.error("No data returned.")
                progress.empty(); status.empty()
                return

            progress.progress(88, text="Scoring confluence...")
            scored_df = batch_confluence(raw_df, _scenario)
            progress.progress(100, text="Done.")
            status.empty()

            st.session_state["_conf_result"]   = scored_df
            st.session_state["_conf_scen_used"] = _scenario
            st.session_state["_conf_mkt_used"]  = _market

        except Exception as e:
            st.error(f"Scan failed: {e}")
            progress.empty(); status.empty()
            return

    # ── Results ───────────────────────────────────────────────────────────────
    scored_df  = st.session_state.get("_conf_result")
    scen_used  = st.session_state.get("_conf_scen_used", "")
    mkt_used   = st.session_state.get("_conf_mkt_used", "")

    if scored_df is None or (isinstance(scored_df, __import__("pandas").DataFrame) and scored_df.empty):
        st.info("Configure your scenario and market above, then click **Run Scan**.")
        return

    import pandas as pd
    import plotly.graph_objects as go
    import plotly.express as px

    scen_label = SCENARIOS.get(scen_used, scen_used)
    st.markdown(f"**Last scan:** {scen_label} · {mkt_used} · {len(scored_df)} stocks scored")

    # ── Summary metrics ───────────────────────────────────────────────────────
    grade_counts = scored_df["grade"].value_counts()
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Stocks Scanned", len(scored_df))
    m2.metric("Avg Score", f"{scored_df['confluence_score'].mean():.1f}")
    m3.metric("Grade S (≥80)", int(grade_counts.get("S", 0)), delta="Elite setup")
    m4.metric("Grade A (≥70)", int(grade_counts.get("A", 0)))
    m5.metric("Grade B (≥58)", int(grade_counts.get("B", 0)))

    # ── Tabs: Table | Top Cards | Score Breakdown ─────────────────────────────
    rt1, rt2, rt3 = st.tabs(["📋 Ranked Table", "🏆 Top Picks", "📊 Score Breakdown"])

    # Grade → color map
    GRADE_COLORS = {"S": "#00e676", "A": "#40c4ff", "B": "#ffab40", "C": "#ff9800", "D": "#ff5252"}

    with rt1:
        min_score = st.slider("Min confluence score", 0, 100, 40, key="conf_min_score")
        show_cols = [
            "symbol", "company", "sector", "current_price", "daily_return_pct",
            "confluence_score", "grade", "setup_hint",
            "quality_score", "valuation_score", "growth_score",
            "trend_score", "momentum_score", "dividend_score",
            "rsi_14", "volume_ratio", "pct_vs_sma200",
            "confidence_label", "days_to_earnings",
        ]
        disp_df = scored_df[scored_df["confluence_score"] >= min_score][
            [c for c in show_cols if c in scored_df.columns]
        ].reset_index(drop=True)

        st.caption(f"{len(disp_df)} stocks with confluence ≥ {min_score}")

        def _color_grade(val):
            return f"color: {GRADE_COLORS.get(str(val), '#aaa')}; font-weight: bold"

        def _color_score(val):
            try:
                v = float(val)
                if v >= 80: return "background-color: #00e67622"
                if v >= 70: return "background-color: #40c4ff22"
                if v >= 58: return "background-color: #ffab4022"
                return ""
            except Exception:
                return ""

        styled = disp_df.style.applymap(_color_grade, subset=["grade"]) \
            .applymap(_color_score, subset=["confluence_score"])
        st.dataframe(styled, use_container_width=True)

        # Download
        try:
            csv = disp_df.to_csv(index=False).encode("utf-8")
            st.download_button("⬇️ Download CSV", csv, "confluence_scan.csv", "text/csv", key="conf_dl")
        except Exception:
            pass

    with rt2:
        top_n = st.slider("Show top N picks", 5, min(30, len(scored_df)), min(10, len(scored_df)), key="conf_topn")
        top   = scored_df.head(top_n)

        for _, row in top.iterrows():
            grade  = row.get("grade", "D")
            score  = row.get("confluence_score", 0)
            sym    = row.get("symbol", "")
            co     = row.get("company", sym)
            sector = row.get("sector", "")
            hint   = row.get("setup_hint", "")
            price  = row.get("current_price")
            ret1d  = row.get("daily_return_pct")
            conf_l = row.get("confidence_label", "LOW")
            g_color = GRADE_COLORS.get(grade, "#aaa")

            ret_str = f"{ret1d:+.1f}%" if ret1d is not None else "—"
            price_str = f"${price:.2f}" if price else "—"

            st.markdown(
                f"<div style='background:#1e1e2e;border-left:4px solid {g_color};"
                f"padding:10px 14px;border-radius:6px;margin-bottom:8px'>"
                f"<span style='color:{g_color};font-size:1.1em;font-weight:bold'>Grade {grade} &nbsp; {score:.0f}/100</span>"
                f"&nbsp;&nbsp;<b>{sym}</b> — {co}<br>"
                f"<small style='color:#aaa'>{sector} &nbsp;|&nbsp; {price_str} &nbsp; {ret_str} today"
                f" &nbsp;|&nbsp; Data: {conf_l}</small><br>"
                f"<small style='color:#7ec8e3'>{hint}</small>"
                f"</div>",
                unsafe_allow_html=True,
            )

    with rt3:
        pick = st.selectbox(
            "Select stock for score breakdown",
            scored_df["symbol"].tolist(),
            key="conf_pick",
        )
        row = scored_df[scored_df["symbol"] == pick]
        if not row.empty:
            row = row.iloc[0]
            sub_scores = {
                "Quality":   row.get("quality_score", 0),
                "Valuation": row.get("valuation_score", 0),
                "Growth":    row.get("growth_score", 0),
                "Trend":     row.get("trend_score", 0),
                "Momentum":  row.get("momentum_score", 0),
                "Dividend":  row.get("dividend_score", 0),
            }

            # Radar chart
            categories = list(sub_scores.keys())
            values     = list(sub_scores.values())
            fig_radar = go.Figure(go.Scatterpolar(
                r=values + [values[0]],
                theta=categories + [categories[0]],
                fill="toself",
                line_color="#40c4ff",
                fillcolor="rgba(64,196,255,0.15)",
            ))
            fig_radar.update_layout(
                polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
                showlegend=False,
                title=f"{pick} — Sub-Score Radar (Confluence: {row.get('confluence_score',0):.0f}/100)",
                paper_bgcolor="#0e1117",
                font=dict(color="#ccc"),
            )
            st.plotly_chart(fig_radar, use_container_width=True, key=f"conf_radar_{pick}")

            # Key stats row
            s1, s2, s3, s4, s5, s6 = st.columns(6)
            s1.metric("Confluence", f"{row.get('confluence_score',0):.0f}")
            s2.metric("RSI", f"{row.get('rsi_14',0):.0f}" if row.get("rsi_14") else "—")
            s3.metric("vs SMA200", f"{row.get('pct_vs_sma200',0):.1f}%" if row.get("pct_vs_sma200") is not None else "—")
            s4.metric("Vol Ratio", f"{row.get('volume_ratio',0):.1f}x" if row.get("volume_ratio") else "—")
            s5.metric("5D Return", f"{row.get('return_5d_pct',0):.1f}%" if row.get("return_5d_pct") is not None else "—")
            s6.metric("To Earnings", f"{int(row.get('days_to_earnings',0))}d" if row.get("days_to_earnings") is not None else "—")

            st.caption(f"Setup: {row.get('setup_hint','')}")


def _build_sidebar():
    """Single centralized sidebar. Renders only the filter panel for the selected scanner."""
    from app.market_scanner.config import ALERT_CATEGORIES

    with st.sidebar:
        st.markdown("## FinVision")
        active = st.selectbox(
            "🔧 Filter panel for",
            ["⚡ Intraday", "📈 Swing", "💼 Long-Term",
             "🎯 Options Scanner", "🇺🇸 US Scanner", "🇲🇾 MY Scanner"],
            key="sidebar_active",
        )
        st.divider()

        # ── Intraday ────────────────────────────────────────────────────────
        if active == "⚡ Intraday":
            st.subheader("Intraday Filters")
            df_id = st.session_state.get("df_intraday", pd.DataFrame())
            syms    = ["All"] + sorted(df_id["symbol"].dropna().unique().tolist()) if not df_id.empty and "symbol" in df_id else ["All"]
            buckets = ["All"] + sorted(df_id["setup_bucket"].dropna().unique().tolist()) if not df_id.empty and "setup_bucket" in df_id else ["All"]
            regimes = ["All"] + sorted(df_id["signal_regime"].dropna().unique().tolist()) if not df_id.empty and "signal_regime" in df_id else ["All"]
            st.selectbox("Symbol",         syms,                                       key="id_sym")
            st.selectbox("Setup Bucket",   buckets,                                    key="id_bucket")
            st.selectbox("Signal Quality", ["All","A","B","C","D"],                    key="id_quality")
            st.selectbox("Event Tag",      ["All","EARNINGS_NEAR","EARNINGS_UPCOMING","NO_NEAR_EVENT"], key="id_event_tag")
            st.selectbox("Signal Regime",  regimes,                                    key="id_regime")
            st.slider   ("Min Score",      0, 100, 0,               key="id_min_score")
            st.slider   ("Min Rel Volume", 0.0, 10.0, 0.0, step=0.5,key="id_min_rv")
            st.slider   ("RSI Range",      0, 100, (0, 100),         key="id_rsi")
            st.slider   ("Gap % Range",    -20, 20, (-20, 20),       key="id_gap")
            st.selectbox("Sort By",        ["total_score","momentum_score","volume_score",
                                            "intraday_structure_score","trend_score",
                                            "relative_volume","gap_pct","rsi_14"],     key="id_sort")

        # ── Swing ────────────────────────────────────────────────────────────
        elif active == "📈 Swing":
            st.subheader("Swing Filters")
            df_sw = st.session_state.get("df_swing", pd.DataFrame())
            syms    = ["All"] + sorted(df_sw["symbol"].dropna().unique().tolist())       if not df_sw.empty and "symbol"       in df_sw else ["All"]
            buckets = ["All"] + sorted(df_sw["setup_bucket"].dropna().unique().tolist()) if not df_sw.empty and "setup_bucket" in df_sw else ["All"]
            regimes = ["All"] + sorted(df_sw["signal_regime"].dropna().unique().tolist())if not df_sw.empty and "signal_regime"in df_sw else ["All"]
            events  = ["All"] + sorted(df_sw["event_tag"].dropna().unique().tolist())    if not df_sw.empty and "event_tag"    in df_sw else ["All"]
            st.selectbox("Symbol",        syms,                             key="sw_sym")
            st.selectbox("Setup Bucket",  buckets,                          key="sw_bucket")
            st.selectbox("Signal Quality",["All","A","B","C","D"],           key="sw_quality")
            st.selectbox("Event Tag",     events,                            key="sw_event_tag")
            st.selectbox("Signal Regime", regimes,                           key="sw_regime")
            st.slider   ("Min Score",     0, 100, 0,                         key="sw_min_score")
            st.slider   ("Min Vol Ratio", 0.0, 5.0, 0.0, step=0.1,          key="sw_min_vr")
            st.slider   ("RSI Range",     0, 100, (0, 100),                  key="sw_rsi")
            st.slider   ("% vs SMA50",    -50, 100, (-50, 100),              key="sw_sma50")
            st.slider   ("% vs SMA200",   -50, 150, (-50, 150),              key="sw_sma200")
            st.selectbox("Sort By",       ["total_score","trend_score","momentum_score",
                                           "volume_score","return_20d_pct","volume_ratio","rsi_14"], key="sw_sort")

        # ── Long-Term ────────────────────────────────────────────────────────
        elif active == "💼 Long-Term":
            st.subheader("Long-Term Filters")
            df_lt = st.session_state.get("df_longterm", pd.DataFrame())
            syms    = ["All"] + sorted(df_lt["symbol"].dropna().unique().tolist())            if not df_lt.empty and "symbol"            in df_lt else ["All"]
            sectors = ["All"] + sorted(df_lt["sector"].dropna().unique().tolist())            if not df_lt.empty and "sector"            in df_lt else ["All"]
            buckets = ["All"] + sorted(df_lt["investment_bucket"].dropna().unique().tolist()) if not df_lt.empty and "investment_bucket" in df_lt else ["All"]
            regimes = ["All"] + sorted(df_lt["signal_regime"].dropna().unique().tolist())     if not df_lt.empty and "signal_regime"     in df_lt else ["All"]
            events  = ["All"] + sorted(df_lt["event_tag"].dropna().unique().tolist())         if not df_lt.empty and "event_tag"         in df_lt else ["All"]
            st.selectbox("Symbol",              syms,                                key="lt_sym")
            st.selectbox("Sector",              sectors,                             key="lt_sector")
            st.selectbox("Investment Bucket",   buckets,                             key="lt_bucket")
            st.selectbox("Signal Quality",      ["All","A","B","C","D"],             key="lt_quality")
            st.selectbox("Event Tag",           events,                              key="lt_event_tag")
            st.selectbox("Signal Regime",       regimes,                             key="lt_regime")
            st.slider   ("Min Total Score",     0, 100, 0,                           key="lt_min_score")
            st.number_input("Min Market Cap $B",min_value=0.0, value=0.0, step=1.0, key="lt_min_mcap")
            st.number_input("Max P/E",          min_value=0.0, value=200.0, step=5., key="lt_pe_max")
            st.slider   ("Min Div Yield %",     0.0, 10.0, 0.0, step=0.5,           key="lt_min_div")
            st.slider   ("Min Revenue Growth %",-50, 100, -50,                       key="lt_min_rev_g")
            st.number_input("Max D/E",          min_value=0.0, value=500.0, step=10.,key="lt_max_de")
            st.selectbox("Sort By",             ["total_score","valuation_score","quality_score",
                                                 "growth_score","dividend_yield","revenue_growth",
                                                 "roe","debt_to_equity"],            key="lt_sort")

        # ── Options ──────────────────────────────────────────────────────────
        elif active == "🎯 Options Scanner":
            st.subheader("Options Research Workstation")
            st.caption("Filters apply to the Opportunity Scanner results.")
            from app.options_workstation.config import ALERT_CATEGORIES as OW_CATS
            scan_df = st.session_state.get("_opt_ws_scan", pd.DataFrame())
            cats = ["All"] + OW_CATS
            st.selectbox("Alert Category", cats,                                    key="opt_ws_cat")
            st.slider   ("Min Score",      0, 100, 50,                              key="opt_ws_min_score")
            st.number_input("Min Avg Option Volume", min_value=0, value=0, step=50, key="opt_ws_min_vol")
            st.slider   ("Max Spread %",   0.0, 15.0, 15.0, step=0.5,              key="opt_ws_max_spread")
            st.checkbox ("Show low-liquidity (avoid) list", value=False,            key="opt_ws_show_avoid")

        # ── Options Workstation (Scanner sub-tool) ───────────────────────────
        # Note: Single Stock Analyzer has no sidebar — all controls are inline.
        # The scanner sub-tool reads these keys from session state.
        # (Sidebar selects "🎯 Options Scanner" which controls the old per-contract filters;
        #  the workstation scanner filters are inline above the scan button.)

        # ── US Scanner ───────────────────────────────────────────────────────
        elif active == "🇺🇸 US Scanner":
            st.subheader("US Market Filters")
            st.text_input("Sector (partial)",placeholder="Technology",              key="ms_us_sector")
            st.selectbox("Alert Category",   ["All"] + ALERT_CATEGORIES,            key="ms_us_alert_cat")
            st.selectbox("Rating",           ["All","STRONG_WATCH","WATCH","LIGHT_WATCH","IGNORE"], key="ms_us_rating")
            st.selectbox("Risk Level",       ["All","LOW","MEDIUM","HIGH"],          key="ms_us_risk")
            st.slider   ("Min Total Score",  0, 100, 40,                            key="ms_us_min_score")
            st.slider   ("Min Vol Ratio",    0.0, 5.0, 0.0, step=0.1,              key="ms_us_min_vr")
            st.number_input("Max P/E (0=off)",min_value=0.0, value=0.0, step=5.,   key="ms_us_max_pe")
            st.slider   ("Min Div Yield %",  0.0, 10.0, 0.0, step=0.5,             key="ms_us_min_div")
            st.checkbox ("Show all tickers", value=False,                           key="ms_us_show_all")
            st.divider()
            st.number_input("Max tickers (0=all)", min_value=0, value=0, step=50, key="ms_us_max_t")
            st.checkbox ("Refresh universe", value=False,                           key="ms_us_refresh_univ")

        # ── MY Scanner ───────────────────────────────────────────────────────
        elif active == "🇲🇾 MY Scanner":
            st.subheader("Bursa Malaysia Filters")
            st.caption("MY stocks: prices in MYR. The default 0 scans the full available Bursa universe.")
            st.text_input("Sector (partial)",placeholder="Financial Services",      key="ms_my_sector")
            st.selectbox("Alert Category",   ["All"] + ALERT_CATEGORIES,            key="ms_my_alert_cat")
            st.selectbox("Rating",           ["All","STRONG_WATCH","WATCH","LIGHT_WATCH","IGNORE"], key="ms_my_rating")
            st.selectbox("Risk Level",       ["All","LOW","MEDIUM","HIGH"],          key="ms_my_risk")
            st.slider   ("Min Total Score",  0, 100, 40,                            key="ms_my_min_score")
            st.slider   ("Min Vol Ratio",    0.0, 5.0, 0.0, step=0.1,              key="ms_my_min_vr")
            st.number_input("Max P/E (0=off)",min_value=0.0, value=0.0, step=5.,   key="ms_my_max_pe")
            st.slider   ("Min Div Yield %",  0.0, 10.0, 0.0, step=0.5,             key="ms_my_min_div")
            st.checkbox ("Show all tickers", value=False,                           key="ms_my_show_all")
            st.divider()
            st.number_input("Max tickers (0=all)", min_value=0, value=0, step=10,  key="ms_my_max_t")
            st.checkbox ("Refresh universe", value=False,                           key="ms_my_refresh_univ")

        st.divider()
        st.caption("Switch 'Filter panel for' above to see filters for a different scanner.")


def _predictive_backtest_subtab():
    from app.shared.backtest import backtest_universe
    from app.predictive.scanner import PREDICTIVE_TICKERS

    st.markdown("#### 📊 Signal Historical Backtest")
    st.caption("Exploratory historical outcomes for each signal across the full built-in predictive universe; not a calibrated probability.")

    c1, c2 = st.columns([2, 1])
    with c1:
        bt_days = st.slider("Forward return window (days)", 3, 15, 5, key="bt_days")
    with c2:
        run_bt = st.button("▶ Run Backtest", key="run_backtest", type="primary", use_container_width=True)

    if run_bt:
        with st.spinner("Running historical signal backtest (1 year of data per ticker)..."):
            bt_df = backtest_universe(PREDICTIVE_TICKERS, forward_days=bt_days)
        st.session_state["_backtest_result"] = bt_df

    bt_df = st.session_state.get("_backtest_result")
    if bt_df is None:
        st.info("Click **▶ Run Backtest** to test how each signal performed historically.")
        return

    if bt_df.empty:
        st.warning("Not enough historical data to run backtest.")
        return

    st.markdown(f"**Results: {bt_days}-day forward return after each signal fires**")

    for _, row in bt_df.iterrows():
        wr = row.get("Win Rate %", 0)
        ar = row.get("Avg 5D Return", 0)
        wr_color = "#22c55e" if wr >= 60 else "#f59e0b" if wr >= 50 else "#ef4444"
        ar_color = "#22c55e" if ar > 0 else "#ef4444"

        r1, r2, r3, r4, r5, r6 = st.columns([2.5, 1.2, 1.2, 1.2, 1.2, 1.2])
        r1.markdown(f"**{row['Signal']}**")
        r2.markdown(f"<span style='color:{wr_color};font-weight:bold'>{wr:.0f}% win</span>", unsafe_allow_html=True)
        r3.markdown(f"<span style='color:{ar_color}'>{ar:+.2f}% avg</span>", unsafe_allow_html=True)
        r4.markdown(f"<small style='color:#888'>{row.get('Tickers Tested',0)} tickers</small>", unsafe_allow_html=True)
        r5.markdown(f"<small style='color:#22c55e'>Best: {row.get('Best',0):+.1f}%</small>", unsafe_allow_html=True)
        r6.markdown(f"<small style='color:#ef4444'>Worst: {row.get('Worst',0):+.1f}%</small>", unsafe_allow_html=True)

    st.divider()
    st.caption("""
**How to interpret:** Win Rate = % of times the signal was followed by a positive return within N days.
Avg Return = average return across all occurrences (wins + losses).
Higher win rate + positive average = signal has edge. Below 50% win rate = signal alone is not enough.
Always combine multiple signals for higher conviction trades.
    """)
    st.warning("⚠️ Past performance does not guarantee future results. Backtest results can be affected by market conditions that differ from the test period.")


def _predictive_scanner_section():
    from app.predictive.scanner import (
        run_predictive_scan, PREDICTIVE_TICKERS,
        FULL_US_UNIVERSE, SECTOR_UNIVERSES,
    )

    st.markdown("### 🔮 Predictive Scanner")
    st.caption("Forward-looking technical signals · identifies stocks likely to move in the next 2–5 days · live Yahoo Finance data")

    SETUP_COLORS = {
        "BREAKING_OUT":  "#00e676",
        "PRE_BREAKOUT":  "#40c4ff",
        "MOMENTUM":      "#82b1ff",
        "BOUNCE":        "#ffab40",
        "ACCUMULATION":  "#ce93d8",
        "WATCHLIST":     "#888888",
    }
    SETUP_LAYMAN = {
        "BREAKING_OUT": {
            "emoji": "🚀", "label": "Breaking Out",
            "plain": "The stock is moving above a price ceiling it couldn't break before, with unusually high trading volume. Think of it like a dam bursting — the price has been blocked and is now rushing through.",
            "action": "Can enter now if volume stays high. Risk is it could be a false breakout — set a stop just below the breakout level.",
        },
        "PRE_BREAKOUT": {
            "emoji": "🎯", "label": "Pre-Breakout",
            "plain": "The stock has been trading in a very tight range (like a coiled spring), and momentum indicators are turning bullish. It hasn't moved yet, but the conditions for a breakout are building.",
            "action": "Wait for the actual breakout with volume confirmation before entering. Good risk/reward if you catch the early move.",
        },
        "MOMENTUM": {
            "emoji": "📈", "label": "Momentum",
            "plain": "The stock's short-term moving averages just crossed bullish and it's outperforming the market. Think of it like a runner who just accelerated — the trend is your friend here.",
            "action": "Best to enter on a small 1-2 day pullback back to the 9-day moving average, rather than chasing the peak.",
        },
        "BOUNCE": {
            "emoji": "🔄", "label": "Bounce Setup",
            "plain": "The stock got oversold (sold too much, too fast) and is showing early signs of recovery. Like a rubber ball that's been pushed underwater — it wants to come back up.",
            "action": "Wait for the next green (up) day to confirm the bounce before entering. High risk if the overall market is still falling.",
        },
        "ACCUMULATION": {
            "emoji": "🤫", "label": "Accumulation",
            "plain": "The trading volume (money flowing in) is increasing while the price is barely moving. This often means professional investors are quietly buying without pushing the price up yet.",
            "action": "Be patient — wait for a breakout trigger signal (EMA cross or volume surge) before acting. Don't chase it early.",
        },
        "WATCHLIST": {
            "emoji": "👁️", "label": "Watchlist",
            "plain": "Not enough signals are aligned yet to suggest an imminent move. The stock is worth monitoring but doesn't have a clear setup today.",
            "action": "Add to your watchlist and check back tomorrow. Don't force a trade.",
        },
    }

    # ── How It Works Panel ────────────────────────────────────────────────────
    with st.expander("📖 How does the Predictive Scanner work? (click to learn)", expanded=False):
        st.markdown("""
### What is this scanner doing?

Every day, the market generates signals that often appear **before** a stock makes a big move.
This scanner checks **11 different signals** for each stock and gives it a score from 0 to 100.
The higher the score, the more signals agree that the stock may move upward in the next **2–5 trading days**.

**Important:** This is an uncalibrated **setup-evidence index**, not a probability or forecast.
Higher score means more grouped evidence, not a guaranteed direction or return.

---

### The 11 Signals Explained (Plain English)

| # | Signal | Points | What it actually means |
|---|---|---|---|
| 1 | **EMA Cross** | 20 | The 9-day average price crossed above the 21-day average. Like a faster boat overtaking a slower one — short-term buyers are now stronger than medium-term sellers. This is the earliest warning of a new uptrend. |
| 2 | **MACD Cross** | 15 | A momentum indicator (MACD) just crossed its own signal line upward. Think of it as a car's speedometer going from slowing down to speeding up — buying pressure is building. |
| 3 | **Volume Surge** | 15 | Today's trading volume is 2× or more than the 20-day average, AND the price is near its recent high. Unusual volume near a high means large buyers are stepping in with conviction. |
| 4 | **BB Squeeze Breakout** | 12 | The price had been trading in a very tight range (Bollinger Bands narrow = low volatility), and now that range is expanding upward. Like a compressed spring releasing — the longer it coils, the bigger the move. |
| 5 | **ADX DI Cross** | 10 | The "buyers" line (+DI) just crossed above the "sellers" line (-DI) while the overall trend strength (ADX) is meaningful. The balance of power is shifting to buyers. |
| 6 | **RS Leader** | 10 | The stock gained more than SPY (the S&P 500 ETF) by at least 3% over the past 20 days. Stocks that lead the market when it rises tend to keep leading. |
| 7 | **OBV Accumulation** | 10 | The "On-Balance Volume" is rising while the price is flat or slightly down. This means more shares are being bought than sold, even though the price hasn't moved yet — a sign of stealth buying. |
| 8 | **RSI Recovery** | 8 | The RSI (speed of price change) recently dropped below 35 (oversold = too much selling) and is now climbing back above it. Like a spring bouncing back from being pushed too far down. |
| 9 | **Support Bounce** | 8 | The price touched the 20-day or 50-day moving average (a floor that buyers historically defend) and bounced off it. Floor is holding = buyers are protecting this level. |
| 10 | **Stoch Cross Up** | 5 | The Stochastic indicator crossed upward from the oversold zone. Similar to RSI Recovery — another way to measure when selling exhaustion is turning to buying. |
| 11 | **BB Squeeze Setup** | 3 | Bands are still tight but haven't broken yet. A warning that a big move is coming soon — direction not yet confirmed. |

---

### How to read the results table

| Column | What it means |
|---|---|
| **Setup Evidence** | 0-100. Above 50 = more grouped evidence; it is not calibrated conviction or probability. |
| **Setup** | The category of setup (see colored badges above results). |
| **Top Signals** | The highest-scoring signals currently active on this stock. |
| **RSI** | Speed of buying/selling. Red >70 (overbought), orange <35 (oversold), white = healthy. |
| **Vol×** | How much higher today's volume is vs the 20-day average. 2× = unusual. Green = significant. |
| **vs SPY** | How this stock performed vs the S&P 500 over 20 days. Green = outperforming the market. |
| **ADX** | Trend strength. Below 20 = choppy/no trend. Above 25 = real trend. Above 40 = strong trend. |

### Stop Loss and Targets
- **Stop Loss** = 1.5× ATR below your entry price. ATR is the average daily price range — this gives the stock room to breathe without being stopped out by normal noise.
- **Target 1R** = Same distance above entry as stop is below. 1:1 risk/reward.
- **Target 2R** = Double the distance above entry. 2:1 risk/reward (recommended minimum for swing trades).

> ⚠️ **This is research, not financial advice. Always verify with your own analysis before trading.**
        """)

    st.divider()

    # ── Universe Selection ────────────────────────────────────────────────────
    st.markdown("#### Scan Scope")
    scope_col, sector_col, custom_col = st.columns([2, 2, 3])

    with scope_col:
        scope = st.selectbox(
            "Universe",
            ["Full US Market (~570 stocks — ~20-30 min)", "By Sector (20-65 stocks — ~1 min)", "Curated (30 stocks — ~15s)", "Custom"],
            key="pred_scope",
        )

    sector_choice = None
    with sector_col:
        if "By Sector" in scope:
            sector_choice = st.selectbox("Pick Sector", list(SECTOR_UNIVERSES.keys()), key="pred_sector")
            st.caption(f"{len(SECTOR_UNIVERSES[sector_choice])} stocks · ~1-2 min")
        elif "Full US" in scope:
            st.metric("Tickers to scan", len(FULL_US_UNIVERSE))
            st.caption("S&P 500 constituents + high-liquidity growth names · ~20-30 min")
        elif "Curated" in scope:
            st.metric("Tickers to scan", len(PREDICTIVE_TICKERS))
            st.caption("Top US large-caps + sector ETFs · ~15 seconds")

    custom_input = ""
    with custom_col:
        if "Custom" in scope:
            custom_input = st.text_input(
                "Enter tickers (comma-separated)",
                key="pred_custom_tickers",
                placeholder="AAPL, MSFT, NVDA, TSLA, 1155.KL ...",
            )
            st.caption("US and Bursa Malaysia (.KL) tickers supported")
        else:
            min_score_filter = st.slider("Min score to display", 0, 100, 0, 5, key="pred_min_score",
                                         help="Filter results by minimum predictive score")

    run_col, _ = st.columns([2, 5])
    with run_col:
        run_btn = st.button("▶ Run Predictive Scan", key="run_pred", type="primary", use_container_width=True)

    # ── Execute Scan ──────────────────────────────────────────────────────────
    if run_btn:
        if "Curated" in scope:
            tickers = PREDICTIVE_TICKERS
        elif "By Sector" in scope:
            tickers = SECTOR_UNIVERSES.get(sector_choice, PREDICTIVE_TICKERS)
        elif "Full US" in scope:
            tickers = FULL_US_UNIVERSE
        else:
            tickers = [t.strip().upper() for t in custom_input.split(",") if t.strip()] or PREDICTIVE_TICKERS

        progress_bar = st.progress(0, text="Starting predictive scan...")
        status_text  = st.empty()

        def cb(i, total, sym):
            pct = int((i / total) * 100) if total > 0 else 0
            progress_bar.progress(pct, text=f"Scanning {sym} ({i+1}/{total})")
            status_text.text(f"Analyzing: {sym}")

        with st.spinner(f"Running predictive scan on {len(tickers)} stocks..."):
            result = run_predictive_scan(tickers=tickers, progress_cb=cb)

        progress_bar.progress(100, text=f"Scan complete — {result['total_scanned']} stocks analyzed.")
        status_text.empty()
        st.session_state["_pred_result"] = result

    # ── Display Results ───────────────────────────────────────────────────────
    result = st.session_state.get("_pred_result")
    if not result or not result.get("signals"):
        if not run_btn:
            st.info("👆 Select a scan scope above and click **▶ Run Predictive Scan** to find stocks about to move.")
        return

    signals = result["signals"]
    min_score = st.session_state.get("pred_min_score", 0)
    signals = [s for s in signals if s["predictive_score"] >= min_score]

    # ── Market Context ────────────────────────────────────────────────────────
    st.markdown("#### Market Context")
    mc1, mc2, mc3, mc4 = st.columns(4)
    mc1.metric("Stocks Scanned",   result["total_scanned"])
    mc2.metric("SPY 20-day Return", f"{result['spy_20d']:+.1f}%",
               help="S&P 500 ETF 20-day return — the benchmark all stocks are compared against")
    mc3.metric("QQQ 20-day Return", f"{result['qqq_20d']:+.1f}%",
               help="Nasdaq-100 ETF 20-day return — benchmark for tech stocks")
    strong = sum(1 for s in signals if s["predictive_score"] >= 50)
    mc4.metric("Setups Score ≥50", strong,
               help="Stocks with enough signal alignment to be worth researching")

    if result["spy_20d"] > 10:
        st.warning("⚠️ SPY is up more than 10% in 20 days — the market is extended. Fewer fresh breakout setups are normal. Focus on pullback and bounce setups rather than chasing breakouts.")
    elif result["spy_20d"] < -5:
        st.warning("⚠️ SPY is down more than 5% in 20 days — defensive market. Bounce and reversal setups carry higher risk. Reduce position sizes.")

    # ── Filter Controls ───────────────────────────────────────────────────────
    st.markdown("#### Results")
    f1, f2, f3 = st.columns([2, 2, 2])
    with f1:
        setup_options = ["All Setups"] + [f"{SETUP_LAYMAN[k]['emoji']} {SETUP_LAYMAN[k]['label']}" for k in SETUP_LAYMAN]
        sel_setup_label = st.selectbox("Filter by Setup Type", setup_options, key="pred_setup_filter")
        sel_setup = None if sel_setup_label == "All Setups" else list(SETUP_LAYMAN.keys())[setup_options.index(sel_setup_label) - 1]
    with f2:
        strategy_preset = st.selectbox("Strategy Preset", [
            "None", "CAN SLIM (O'Neil)", "SEPA Stage 2 (Minervini)", "High RS Leaders (RS > 75)"
        ], key="pred_strategy_preset")
    with f3:
        min_score_f = st.slider("Min Score", 0, 100, 0, 5, key="pred_min_score_filter")

    # Show setup explanation when filtered
    if sel_setup and sel_setup in SETUP_LAYMAN:
        info = SETUP_LAYMAN[sel_setup]
        st.info(f"**{info['emoji']} {info['label']}** — {info['plain']}\n\n💡 **What to do:** {info['action']}")

    visible = signals if sel_setup is None else [s for s in signals if s["setup_type"] == sel_setup]
    visible = [s for s in visible if s["predictive_score"] >= min_score_f]

    # Strategy preset filters
    if strategy_preset == "CAN SLIM (O'Neil)":
        # EMA cross or volume surge (momentum) + RS leader + near 52w high
        visible = [s for s in visible
                   if s["rs_vs_spy"] > 0
                   and s["volume_ratio"] >= 1.5
                   and any(sig["triggered"] for sig in s["signals"] if sig["name"] in ("EMA Cross", "MACD Cross", "Volume Surge"))]
        st.info("📘 **CAN SLIM filter:** RS Leader (outperforming SPY) + Volume ≥ 1.5× + Momentum signal (EMA/MACD/Volume cross). Based on William O'Neil's growth stock criteria.")
    elif strategy_preset == "SEPA Stage 2 (Minervini)":
        # Near recent high, RS leader, setup is not WATCHLIST
        visible = [s for s in visible
                   if s["rs_vs_spy"] > -5
                   and s["setup_type"] not in ("WATCHLIST", "BOUNCE")
                   and s["predictive_score"] >= 20]
        st.info("📗 **SEPA filter:** Non-WATCHLIST setup + RS ≥ -5% vs SPY (relative strength) + Score ≥ 20. Based on Mark Minervini's Stage 2 advancing criteria.")
    elif strategy_preset == "High RS Leaders (RS > 75)":
        visible = [s for s in visible if s["rs_vs_spy"] > 5]
        st.info("⭐ **RS Leaders filter:** Stocks outperforming SPY by 5%+ over 20 days. Leaders continue to lead in bull markets.")
    st.caption(f"{len(visible)} stocks match · expand any row for entry strategy, stop loss, and full signal breakdown")

    # ── Results Table ─────────────────────────────────────────────────────────
    if not visible:
        st.info("No stocks match this filter. Try 'All Setups' or run with a broader universe.")
        return

    hdr = st.columns([1, 1, 1.6, 1.2, 2, 0.8, 0.8, 1, 0.7])
    for col, label in zip(hdr, ["Symbol", "Price", "Setup Type", "Score", "Active Signals", "RSI", "Vol×", "vs SPY", "ADX"]):
        col.markdown(f"<small style='color:#888;font-weight:600'>{label}</small>", unsafe_allow_html=True)

    for sig in visible:
        setup  = sig["setup_type"]
        color  = SETUP_COLORS.get(setup, "#888888")
        score  = sig["predictive_score"]
        info   = SETUP_LAYMAN.get(setup, {})
        score_color = "#00e676" if score >= 70 else "#40c4ff" if score >= 45 else "#ffab40" if score >= 25 else "#888"

        st.divider()
        row = st.columns([1, 1, 1.6, 1.2, 2, 0.8, 0.8, 1, 0.7])

        row[0].markdown(f"**{sig['symbol']}**")
        chg_c = "#00e676" if sig["change_pct"] >= 0 else "#ff5252"
        row[1].markdown(f"${sig['price']:.2f}<br><small style='color:{chg_c}'>{sig['change_pct']:+.1f}%</small>", unsafe_allow_html=True)
        row[2].markdown(f"<span style='color:{color};font-weight:bold'>{info.get('emoji','')}&nbsp;{info.get('label', setup)}</span>", unsafe_allow_html=True)
        row[3].markdown(
            f"<span style='color:{score_color};font-weight:bold;font-size:16px'>{score}</span>"
            f"<span style='color:#555;font-size:11px'>/100</span>",
            unsafe_allow_html=True
        )
        top3 = [s["name"] for s in sig["signals"] if s["triggered"]][:3]
        row[4].markdown(
            " ".join(f"<span style='background:#1e3a2f;color:#00e676;padding:2px 6px;border-radius:4px;font-size:11px'>{t}</span>" for t in top3) or
            "<span style='color:#555'>No signals triggered</span>",
            unsafe_allow_html=True,
        )
        rsi_c = "#ff5252" if sig["rsi"] > 70 else "#ffab40" if sig["rsi"] < 35 else "#cccccc"
        row[5].markdown(f"<span style='color:{rsi_c};font-weight:bold'>{sig['rsi']:.0f}</span>", unsafe_allow_html=True)
        vr_c  = "#00e676" if sig["volume_ratio"] >= 2.0 else "#40c4ff" if sig["volume_ratio"] >= 1.5 else "#888"
        row[6].markdown(f"<span style='color:{vr_c}'>{sig['volume_ratio']:.1f}×</span>", unsafe_allow_html=True)
        spy_c = "#00e676" if sig["rs_vs_spy"] >= 0 else "#ff5252"
        row[7].markdown(f"<span style='color:{spy_c}'>{sig['rs_vs_spy']:+.1f}%</span>", unsafe_allow_html=True)
        adx_c = "#00e676" if sig["adx"] >= 25 else "#888"
        row[8].markdown(f"<span style='color:{adx_c}'>{sig['adx']:.0f}</span>", unsafe_allow_html=True)

        with st.expander(f"↕ Full analysis: {sig['symbol']} — {info.get('emoji','')} {info.get('label', setup)}", expanded=False):
            # Setup explanation
            if info:
                st.markdown(f"### What is happening with {sig['symbol']}?")
                st.markdown(f"> {info['plain']}")
                st.markdown(f"💡 **What to do:** {info['action']}")
                st.divider()

            # Entry strategy
            st.markdown(f"**📍 Entry Strategy:** {sig['entry_hint']}")

            # Trade levels with plain English
            st.markdown("#### Trade Levels (based on Average True Range)")
            d1, d2, d3 = st.columns(3)
            risk_pct  = ((sig["price"] - sig["stop_loss"]) / sig["price"] * 100)
            gain1_pct = ((sig["target_1r"] - sig["price"]) / sig["price"] * 100)
            gain2_pct = ((sig["target_2r"] - sig["price"]) / sig["price"] * 100)
            d1.metric("🛑 Stop Loss",  f"${sig['stop_loss']:.2f}", f"-{risk_pct:.1f}%",
                      help="Exit here if wrong. Keeps loss small. 1.5× average daily range below entry.")
            d2.metric("🎯 Target 1R",  f"${sig['target_1r']:.2f}", f"+{gain1_pct:.1f}%",
                      help="Take half profit here. Same distance above entry as stop is below.")
            d3.metric("🏆 Target 2R",  f"${sig['target_2r']:.2f}", f"+{gain2_pct:.1f}%",
                      help="Full target. 2× the risk. On $10k with 1% risk, that's $200 profit.")

            # Risk sizing hint
            account_risk = 100  # $10k × 1%
            risk_per_share = sig["price"] - sig["stop_loss"]
            max_shares = int(account_risk / risk_per_share) if risk_per_share > 0 else 0
            st.caption(f"💰 Position sizing: On a $10,000 account risking 1% ($100), you could buy ≈ **{max_shares} shares** with a stop at ${sig['stop_loss']:.2f}.")

            st.divider()

            # Signals breakdown
            active   = [s for s in sig["signals"] if s["triggered"]]
            inactive = [s for s in sig["signals"] if not s["triggered"]]

            if active:
                st.markdown(f"#### ✅ Active Signals ({len(active)} triggered)")
                for s in active:
                    age = ""
                    if s["bars_ago"] == 0: age = " *(fired today)*"
                    elif s["bars_ago"] > 0: age = f" *({s['bars_ago']} trading day{'s' if s['bars_ago']>1 else ''} ago)*"
                    st.markdown(f"**{s['name']}**{age} (+{s['points']} pts)")
                    st.markdown(f"&nbsp;&nbsp;&nbsp;&nbsp;{s['description']}")

            if inactive:
                st.markdown(f"#### ⬜ Not Yet Triggered ({len(inactive)} signals)")
                st.caption("These would raise the score further if they fired:")
                cols = st.columns(3)
                for i, s in enumerate(inactive):
                    cols[i % 3].markdown(f"— **{s['name']}** (+{s['points']} pts)")

            st.divider()
            st.caption(f"ADX {sig['adx']:.0f} · RSI {sig['rsi']:.0f} · Vol {sig['volume_ratio']:.1f}× · vs SPY {sig['rs_vs_spy']:+.1f}% · BB Width {sig['bb_width_pct']:.1f}%")
            if st.button(f"📈 Chart: {sig['symbol']}", key=f"pred_chart_{sig['symbol']}"):
                _render_inline_chart(sig["symbol"])

    # ── Signal Backtest (at bottom of predictive tab) ─────────────────────────
    st.divider()
    with st.expander("📊 Signal Historical Backtest — how accurate were these signals in the past?", expanded=False):
        _predictive_backtest_subtab()


def _analysis_hub_tab():
    """One place to interpret the latest analysis across FinVision tools."""
    st.subheader("Today's Analysis Hub")
    st.caption("Start here to understand what the latest scans mean, then open the relevant tool for the full explanation.")
    st.warning("**Data quality:** prices and option chains come from Yahoo Finance. Stock data may be delayed; option quotes can reflect the prior session. Always verify price, liquidity, corporate actions, and earnings timing with your broker before acting.")

    with st.expander("How to read FinVision scores", expanded=False):
        st.markdown(
            "- **Scanner score** ranks the quality of a market or investment setup.\n"
            "- **Strategy score** measures how well an options strategy fits trend, IV, liquidity, and event timing.\n"
            "- **Entry score** measures how executable the suggested order is: strategy fit (65%), quote quality (25%), and liquidity (10%).\n"
            "- A high score is not a prediction. Check the thesis, risk, event calendar, and price range before making any decision."
        )

    latest = []
    for label, loader, score_col, fields in [
        ("Intraday", load_intraday_latest, "total_score", ["symbol", "total_score", "setup_bucket", "current_price"]),
        ("Swing", load_swing_latest, "total_score", ["symbol", "total_score", "setup_bucket", "current_price"]),
        ("Long-Term", load_longterm_latest, "total_score", ["symbol", "total_score", "investment_bucket", "current_price"]),
        ("Options", load_options_latest, "total_score", ["underlying", "total_score", "strategy_hint", "bid", "ask"]),
    ]:
        try:
            df = loader()
            if df is not None and not df.empty:
                latest.append((label, df, score_col, fields))
        except Exception:
            pass
    try:
        from app.options_workstation.outputs import load_latest_scanner
        ws_df = load_latest_scanner()
        if ws_df is not None and not ws_df.empty:
            latest.append(("Options Workstation", ws_df, "total_options_score", ["ticker", "total_options_score", "top_strategy_1", "top_setup_1_action", "top_setup_1_score"]))
    except Exception:
        pass

    risk_sources = {
        label: df for label, df, _, _ in latest
        if label in ("Intraday", "Swing", "Long-Term", "Options Workstation")
    }
    try:
        from app.market_scanner.outputs import load_latest_scan
        market_latest = load_latest_scan().get("full_scan")
        if market_latest is not None and not market_latest.empty:
            risk_sources["Market"] = market_latest
    except Exception:
        pass

    metrics = {label: df for label, df, _, _ in latest}
    c1, c2, c3, c4 = st.columns(4)
    for column, label in zip([c1, c2, c3, c4], ["Intraday", "Swing", "Long-Term", "Options"]):
        column.metric(label, f"{len(metrics[label])} latest ideas" if label in metrics else "No saved scan")
    if not latest:
        st.info("No saved scan results yet. Run an Intraday, Swing, Long-Term, or Options scan to populate this hub.")
        return
    for label, df, score_col, fields in latest:
        st.divider()
        st.markdown(f"### {label}")
        available = [field for field in fields if field in df.columns]
        view = df.sort_values(score_col, ascending=False)[available].head(5) if score_col in df.columns else df[available].head(5)
        st.dataframe(view, use_container_width=True, hide_index=True)
        if label == "Options Workstation":
            st.caption("Open Options → Opportunity Scanner for contract direction, net debit/credit range, and payoff analysis.")

    diagnostic_sources = {label: (df, score_col) for label, df, score_col, _ in latest}
    if "Market" in risk_sources:
        diagnostic_sources["Market"] = (risk_sources["Market"], "total_score")
    _score_diagnostics_panel(diagnostic_sources)
    _risk_radar_panel(risk_sources)


def _score_diagnostics_panel(sources: dict):
    """Show whether saved scanner scores discriminate and avoid redundant inputs."""
    from app.shared.score_diagnostics import analyze_score_distribution

    st.divider()
    st.markdown("## 🧪 Score Quality Diagnostics")
    st.caption(
        "Audits score dispersion, missingness, resolution, saturation, and highly correlated components. "
        "This checks scoring behavior; it does not establish predictive performance."
    )

    reports = {}
    rows = []
    for label, (df, score_col) in sources.items():
        report = analyze_score_distribution(df, score_col)
        if report["summary"]:
            reports[label] = report
            rows.append({"scanner": label, **report["summary"]})
    if not rows:
        st.info("Run and save a scanner to populate score-quality diagnostics.")
        return

    summary_df = pd.DataFrame(rows)
    show_columns = [
        "scanner", "rows", "mean", "std_dev", "p10", "median", "p90",
        "spread_p90_p10", "missing_pct", "unique_pct", "diagnostic_flags",
    ]
    st.dataframe(summary_df[show_columns], use_container_width=True, hide_index=True)

    selected = st.selectbox("Inspect scanner components", list(reports), key="score_diag_scanner")
    report = reports[selected]
    if not report["components"].empty:
        st.markdown("**Component relationship to final score**")
        st.dataframe(report["components"], use_container_width=True, hide_index=True)
    if report["redundancy_flags"]:
        st.warning("Potential component redundancy detected (absolute correlation ≥ 0.85). Review before changing weights.")
        st.dataframe(pd.DataFrame(report["redundancy_flags"]), use_container_width=True, hide_index=True)
    else:
        st.success("No highly correlated score-component pair detected in this saved result.")


def _risk_radar_panel(sources: dict):
    """Render the cross-scanner Avoid for Now radar, alerts, history, and peers."""
    from app.shared.risk_radar import (
        build_peer_comparison,
        build_risk_alerts,
        build_risk_radar,
        load_risk_history,
        record_risk_snapshot,
    )

    st.divider()
    st.markdown("## 🛡️ Risk Radar — Avoid for Now")
    st.caption(
        "Aggregates concrete caution evidence from the latest saved scans. "
        "This is a temporary research warning—not a sell instruction or permanent blacklist."
    )

    radar_df = build_risk_radar(sources)
    if radar_df.empty:
        st.success("No stocks currently meet the Risk Radar warning threshold in the saved scan results.")
        return

    history_before = load_risk_history()
    alerts_df = build_risk_alerts(radar_df, history_before)
    try:
        history = record_risk_snapshot(radar_df)
    except Exception as exc:
        history = history_before
        st.caption(f"Risk history could not be saved: {exc}")

    high_count = int((radar_df["severity"] == "HIGH").sum())
    elevated_count = int((radar_df["severity"] == "ELEVATED").sum())
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("High Risk", high_count)
    m2.metric("Elevated", elevated_count)
    m3.metric("Watch", int((radar_df["severity"] == "WATCH").sum()))
    m4.metric("New/Worsened", len(alerts_df))

    if not alerts_df.empty:
        st.warning("Risk alerts detected since the previous saved daily snapshot.")
        st.dataframe(alerts_df, use_container_width=True, hide_index=True)
    else:
        st.info("No newly added or materially worsened warnings versus the previous daily snapshot.")

    severity_filter = st.multiselect(
        "Severity",
        ["HIGH", "ELEVATED", "WATCH"],
        default=["HIGH", "ELEVATED"],
        key="risk_radar_severity",
    )
    visible = radar_df[radar_df["severity"].isin(severity_filter)] if severity_filter else radar_df.iloc[0:0]
    st.dataframe(
        visible[["ticker", "company_name", "sector", "risk_score", "severity", "scanner_score", "sources"]],
        use_container_width=True,
        hide_index=True,
    )

    with st.expander("Why each stock is flagged", expanded=False):
        for _, row in visible.head(30).iterrows():
            st.markdown(f"**{row['ticker']} — {row['severity']} ({row['risk_score']}/100)**")
            st.caption(str(row["reasons"]))

    if history is not None and not history.empty and history["snapshot_date"].nunique() > 1:
        daily = history.groupby(["snapshot_date", "severity"]).size().reset_index(name="stocks")
        history_fig = px.line(
            daily,
            x="snapshot_date",
            y="stocks",
            color="severity",
            markers=True,
            title="Risk Radar History",
            color_discrete_map={"HIGH": "#ef4444", "ELEVATED": "#f59e0b", "WATCH": "#60a5fa"},
        )
        st.plotly_chart(history_fig, use_container_width=True, key="risk_radar_history_chart")
    else:
        st.caption("Risk history starts today. Trend charts and change alerts appear after another daily snapshot is available.")

    st.markdown("### Safer Same-Sector Comparison")
    st.caption("Compares a flagged stock with higher-scoring, unflagged peers found in the same saved scanner data.")
    selected = st.selectbox("Flagged stock", radar_df["ticker"].tolist(), key="risk_peer_ticker")
    peer_df = build_peer_comparison(selected, sources, radar_df)
    if peer_df.empty:
        st.info("No unflagged same-sector peer is available in the current saved results.")
    else:
        target = radar_df[radar_df["ticker"] == selected].iloc[0]
        st.warning(f"{selected} Caution Index: {target['risk_score']}/100 — {target['reasons']}")
        st.dataframe(peer_df, use_container_width=True, hide_index=True)


def main():
    for key in ["_lt_run_trigger", "_sw_run_trigger", "_id_run_trigger",
                "_rr_run_trigger", "_rr_result", "_rr_ticker", "_rr_mode",
                "_coach_trigger", "_coach_result", "_coach_ticker",
                "_ms_us_trigger", "_ms_us_result", "_ms_us_max", "_ms_us_refresh",
                "_ms_my_trigger", "_ms_my_result", "_ms_my_max", "_ms_my_refresh",
                "_opt_ws_trigger", "_opt_ws_scan",
                "_opt_sa_trigger", "_opt_sa_result", "_opt_sa_ticker",
                "_pred_result",
                "_breadth_macro", "_breadth_sector", "_breadth_data",
                "_earnings_result", "_portfolio_holdings", "_portfolio_result",
                "_news_result", "_news_errors", "_news_snapshot_id", "_news_fetched_at",
                "_factor_result", "_regime_result", "_wf_result",
                "_pairs_result", "_ml_result", "_pead_result", "_sq_result",
                "_backtest_result",
                # Valuation Lab
                "_val_dcf_result", "_val_quality_result", "_val_comps_result",
                "_val_mf_result", "_val_graham_result", "_val_dv_result",
                "_val_canslim_result",
                # Bursa Pro
                "_bursa_klci_result", "_bursa_sector_result", "_bursa_const_result",
                "_bv_result",
                # Confluence Scanner
                "_conf_trigger", "_conf_result", "_conf_scen_used", "_conf_mkt_used"]:
        if key not in st.session_state:
            st.session_state[key] = False if key.endswith("_trigger") else None

    _build_sidebar()

    st.title("📊 FinVision Pro — Institutional Research Platform")
    st.caption(
        "Intraday · Swing · Long-Term · Options · Market Scanner · Valuation Lab · Bursa Pro | "
        "US & Bursa Malaysia | Research use only — not financial advice"
    )

    from app.intraday.scanner import run_scan as run_intraday
    from app.swing.scanner import run_scan as run_swing
    from app.longterm.scanner import run_scan as run_longterm

    tabs = st.tabs([
        "🧭 Today", "⚡ Intraday", "📈 Swing", "💼 Long-Term", "🎯 Options",
        "🇺🇸 US Scanner", "🇲🇾 MY Scanner", "🇲🇾 Bursa Pro",
        "📊 US Market Depth", "📅 Earnings", "📰 Latest News", "💼 Portfolio",
        "🔬 Stock Analysis", "💰 Valuation Lab",
        "🏆 Confluence", "🔮 Predictive", "🧮 Quant Lab", "⚙️ Settings",
    ])

    with tabs[0]:  _analysis_hub_tab()
    with tabs[1]:  _intraday_scanner_section(run_intraday)
    with tabs[2]:  _swing_scanner_section(run_swing)
    with tabs[3]:  _longterm_scanner_section(run_longterm)
    with tabs[4]:  _options_workstation_tab()
    with tabs[5]:  _market_scanner_tab("US")
    with tabs[6]:  _market_scanner_tab("MY")
    with tabs[7]:  _bursa_pro_tab()
    with tabs[8]:  _market_pulse_tab()
    with tabs[9]:  _earnings_calendar_tab()
    with tabs[10]: _latest_news_tab()
    with tabs[11]: _portfolio_analyzer_tab()
    with tabs[12]: _stock_analysis_tab()
    with tabs[13]: _valuation_lab_tab()
    with tabs[14]: _confluence_scanner_tab()
    with tabs[15]: _predictive_scanner_section()
    with tabs[16]: _quant_lab_tab()
    with tabs[17]: _watchlist_settings_tab()


if __name__ == "__main__":
    main()
