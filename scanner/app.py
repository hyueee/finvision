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

from ui.bursa_pro import _bursa_pro_tab
from ui.confluence import _confluence_scanner_tab
from ui.earnings import _earnings_calendar_tab
from ui.intraday import _intraday_scanner_section
from ui.longterm import _longterm_scanner_section
from ui.market_pulse import _market_pulse_tab
from ui.market_scanner import _market_scanner_tab
from ui.news import _latest_news_tab
from ui.options import _options_workstation_tab
from ui.portfolio import _portfolio_analyzer_tab
from ui.predictive import _predictive_scanner_section
from ui.quant_lab import _quant_lab_tab
from ui.research import _stock_analysis_tab
from ui.settings import _watchlist_settings_tab
from ui.sidebar import _build_sidebar
from ui.swing import _swing_scanner_section
from ui.today import _analysis_hub_tab
from ui.valuation_lab import _valuation_lab_tab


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
