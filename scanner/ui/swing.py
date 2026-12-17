"""FinVision UI — swing (split from app.py)."""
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
from ui.filters import filters_swing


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
    filters_swing()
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
        show_scan_report(df, "Swing scan")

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
            format_func=lambda m: str(m).replace("_mode", "").replace("_", " ").capitalize(),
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
