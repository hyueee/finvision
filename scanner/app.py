import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import json
import os
import sys
from datetime import datetime

SCANNER_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCANNER_DIR)
# Outputs, caches and the validation registry use paths relative to the
# working directory ("data/..."). Pin it so results always land in scanner/data
# whether Streamlit is launched from the repo root or from scanner/.
os.chdir(SCANNER_DIR)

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

st.set_page_config(page_title="FinVision", page_icon="📊", layout="wide")

from ui import theme  # noqa: E402
theme.apply()

from ui.bursa_pro import _bursa_pro_tab
from ui.confluence import _confluence_scanner_tab
from ui.earnings import _earnings_calendar_tab
from ui.intraday import _intraday_scanner_section
from ui.longterm import _longterm_scanner_section
from ui.market_pulse import _market_pulse_tab
from ui.market_scanner import _market_scanner_tab
from ui.news import _latest_news_tab
from ui.options import _options_workstation_tab
from ui.paper import _paper_trading_tab
from ui.portfolio import _portfolio_analyzer_tab
from ui.predictive import _predictive_scanner_section
from ui.quant_lab import _quant_lab_tab
from ui.research import _stock_analysis_tab
from ui.settings import _watchlist_settings_tab
from ui.swing import _swing_scanner_section
from ui.today import _analysis_hub_tab
from ui.valuation_lab import _valuation_lab_tab


def _password_gate() -> bool:
    """Optional login: set APP_PASSWORD in .env (or Streamlit secrets) before exposing the app online."""
    import hmac
    from app.shared.env import load_env

    load_env()
    expected = os.environ.get("APP_PASSWORD", "")
    if not expected or st.session_state.get("_authed"):
        return True
    st.title("📊 FinVision")
    pw = st.text_input("Password", type="password", key="_pw")
    if pw:
        if hmac.compare_digest(pw.encode(), expected.encode()):
            st.session_state["_authed"] = True
            st.rerun()
        st.error("Wrong password.")
    return False


def main():
    if not _password_gate():
        return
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

    from app.shared.prefs import market_focus
    from app.intraday.scanner import run_scan as run_intraday
    from app.swing.scanner import run_scan as run_swing
    from app.longterm.scanner import run_scan as run_longterm
    from ui import game_ui, nav
    from ui.game_ui import achievements_page

    focus = market_focus()

    def titled(fn, heading, blurb):
        def render():
            st.subheader(heading)
            st.caption(blurb)
            fn()
        return render

    def page(fn, title, icon, slug, default=False):
        p = st.Page(fn, title=title, icon=icon, url_path=slug, default=default)
        nav.PAGES[title] = p
        return p

    market = []
    if focus in ("US", "ALL"):
        market += [page(lambda: _market_scanner_tab("US"), "US Scanner", "🇺🇸", "us-scanner"),
                   page(_market_pulse_tab, "US Market Depth", "📊", "market-depth")]
    if focus in ("MY", "ALL"):
        market += [page(lambda: _market_scanner_tab("MY"), "MY Scanner", "🇲🇾", "my-scanner"),
                   page(_bursa_pro_tab, "Bursa Pro", "🏦", "bursa-pro")]
    market += [page(_earnings_calendar_tab, "Earnings", "📅", "earnings"),
               page(_latest_news_tab, "News", "📰", "news")]

    sections = {
        "Start": [page(_analysis_hub_tab, "Today", "🧭", "today", default=True),
                  page(_stock_analysis_tab, "Stock Analysis", "🔬", "stock-analysis")],
        "Play": [page(_paper_trading_tab, "Paper Trading", "🎮", "paper-trading"),
                 page(achievements_page, "Achievements", "🏆", "achievements")],
        "Scanners": [page(titled(lambda: _swing_scanner_section(run_swing), "📈 Swing scanner",
                                  "Trade setups for the next 2-20 days: breakouts, pullbacks and momentum."), "Swing", "📈", "swing"),
                     page(titled(lambda: _intraday_scanner_section(run_intraday), "⚡ Intraday scanner",
                                  "Today's movers: gaps, unusual volume and intraday momentum."), "Intraday", "⚡", "intraday"),
                     page(titled(lambda: _longterm_scanner_section(run_longterm), "💼 Long-term scanner",
                                  "Quality, growth, value and dividend ideas to hold for months or years."), "Long-Term", "💼", "long-term"),
                     page(_options_workstation_tab, "Options", "🎯", "options")],
        "Market": market,
        "Tools": [page(_portfolio_analyzer_tab, "Portfolio", "💼", "portfolio"),
                  page(_valuation_lab_tab, "Valuation Lab", "💰", "valuation-lab"),
                  page(_confluence_scanner_tab, "Confluence", "🏆", "confluence"),
                  page(_predictive_scanner_section, "Predictive", "🔮", "predictive"),
                  page(_quant_lab_tab, "Quant Lab", "🧮", "quant-lab"),
                  page(_watchlist_settings_tab, "Settings", "⚙️", "settings")],
    }
    # Opened inside the game's Armory (iframe with ?fv=game): the game shell is the navigation,
    # so hide Classic's own sidebar, check-in and player card.
    if st.query_params.get("fv") == "game":
        st.session_state["_fv_embedded"] = True
    embedded = st.session_state.get("_fv_embedded", False)
    current = st.navigation(sections, position="hidden" if embedded else "sidebar")
    if embedded:
        current.run()
        return
    game_ui.daily_checkin()

    with st.sidebar:
        game_ui.player_card()
        with st.form("fv_search", clear_on_submit=True, border=False):
            q = st.text_input("🔍 Look up a stock", placeholder="Ticker, e.g. NVDA", label_visibility="collapsed")
            if st.form_submit_button("🔍 Research stock", use_container_width=True) and q.strip():
                nav.open_research(q)
        st.caption({"US": "🇺🇸 US stocks", "MY": "🇲🇾 Bursa Malaysia", "ALL": "🌏 US + Malaysia"}[focus]
                   + " · research only, not financial advice")

    current.run()


if __name__ == "__main__":
    main()
