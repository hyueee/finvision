"""FinVision UI — market_pulse (split from app.py)."""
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
