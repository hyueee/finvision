"""FinVision UI — sidebar (split from app.py)."""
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
