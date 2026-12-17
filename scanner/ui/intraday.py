"""FinVision UI — intraday (split from app.py)."""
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
from ui.common import get_scan_list, show_scan_report
from ui.filters import filters_intraday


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
    filters_intraday()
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
        show_scan_report(df, "Intraday scan")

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
            format_func=lambda m: str(m).replace("_mode", "").replace("_", " ").capitalize(),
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
