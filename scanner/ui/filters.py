"""Per-scanner filter panels, shown on each scanner's own page (were in the sidebar)."""
import pandas as pd
import streamlit as st


_SORT_NAMES = {"rsi_14": "RSI", "return_20d_pct": "20-day return", "gap_pct": "Gap at open",
               "relative_volume": "Volume vs normal", "volume_ratio": "Volume vs normal",
               "roe": "Return on equity", "debt_to_equity": "Debt ÷ equity"}


def _nice(v) -> str:
    """BREAKOUT -> Breakout, EARNINGS_NEAR -> Earnings near; keeps 'All' and A-D grades."""
    v = str(v)
    if v == "All" or len(v) == 1:
        return v
    return v.replace("_", " ").capitalize()


def _sort_label(v) -> str:
    return _SORT_NAMES.get(v, str(v).replace("_", " ").capitalize())


def _panel(title: str):
    return st.expander(f"🔍 {title}", expanded=False)


def filters_intraday():
    with _panel("Filter & sort results"):
        df_id = st.session_state.get("df_intraday", pd.DataFrame())
        syms    = ["All"] + sorted(df_id["symbol"].dropna().unique().tolist()) if not df_id.empty and "symbol" in df_id else ["All"]
        buckets = ["All"] + sorted(df_id["setup_bucket"].dropna().unique().tolist()) if not df_id.empty and "setup_bucket" in df_id else ["All"]
        regimes = ["All"] + sorted(df_id["signal_regime"].dropna().unique().tolist()) if not df_id.empty and "signal_regime" in df_id else ["All"]
        cols = st.columns(3)
        cols[0].selectbox("Ticker",         syms,                                       key="id_sym")
        cols[1].selectbox("Setup type",   buckets,                                    help='Pattern the scanner found, e.g. breakout, pullback, momentum.', format_func=_nice, key="id_bucket")
        cols[2].selectbox("Signal grade", ["All","A","B","C","D"],                    help='A = strongest, cleanest signal · D = weakest.', format_func=_nice, key="id_quality")
        cols[0].selectbox("Earnings timing",      ["All","EARNINGS_NEAR","EARNINGS_UPCOMING","NO_NEAR_EVENT"], help='Filter out stocks reporting earnings soon, which can gap either way.', format_func=_nice, key="id_event_tag")
        cols[1].selectbox("Market condition",  regimes,                                    help='Trend / range / volatile regime the signal formed in.', format_func=_nice, key="id_regime")
        cols[2].slider("Minimum score",      0, 100, 0,               help="0-100. Higher = more of the scanner's checks passed.", key="id_min_score")
        cols[0].slider("Minimum volume vs normal (×)", 0.0, 10.0, 0.0, step=0.5,help='2 = trading twice its usual volume today.', key="id_min_rv")
        cols[1].slider("RSI range",      0, 100, (0, 100),         help='Momentum gauge: above 70 = overbought, below 30 = oversold.', key="id_rsi")
        cols[2].slider("Gap at open (%)",    -20, 20, (-20, 20),       help="How far it opened above/below yesterday's close.", key="id_gap")
        cols[0].selectbox("Sort by",        ["total_score","momentum_score","volume_score",
                                        "intraday_structure_score","trend_score",
                                        "relative_volume","gap_pct","rsi_14"], format_func=_sort_label, key="id_sort")


def filters_swing():
    with _panel("Filter & sort results"):
        df_sw = st.session_state.get("df_swing", pd.DataFrame())
        syms    = ["All"] + sorted(df_sw["symbol"].dropna().unique().tolist())       if not df_sw.empty and "symbol"       in df_sw else ["All"]
        buckets = ["All"] + sorted(df_sw["setup_bucket"].dropna().unique().tolist()) if not df_sw.empty and "setup_bucket" in df_sw else ["All"]
        regimes = ["All"] + sorted(df_sw["signal_regime"].dropna().unique().tolist())if not df_sw.empty and "signal_regime"in df_sw else ["All"]
        events  = ["All"] + sorted(df_sw["event_tag"].dropna().unique().tolist())    if not df_sw.empty and "event_tag"    in df_sw else ["All"]
        cols = st.columns(3)
        cols[0].selectbox("Ticker",        syms,                             key="sw_sym")
        cols[1].selectbox("Setup type",  buckets,                          help='Pattern the scanner found, e.g. breakout, pullback, momentum.', format_func=_nice, key="sw_bucket")
        cols[2].selectbox("Signal grade",["All","A","B","C","D"],           help='A = strongest, cleanest signal · D = weakest.', format_func=_nice, key="sw_quality")
        cols[0].selectbox("Earnings timing",     events,                            help='Filter out stocks reporting earnings soon, which can gap either way.', format_func=_nice, key="sw_event_tag")
        cols[1].selectbox("Market condition", regimes,                           help='Trend / range / volatile regime the signal formed in.', format_func=_nice, key="sw_regime")
        cols[2].slider("Minimum score",     0, 100, 0,                         help="0-100. Higher = more of the scanner's checks passed.", key="sw_min_score")
        cols[0].slider("Minimum volume vs normal (×)", 0.0, 5.0, 0.0, step=0.1,          help='2 = trading twice its usual volume.', key="sw_min_vr")
        cols[1].slider("RSI range",     0, 100, (0, 100),                  help='Momentum gauge: above 70 = overbought, below 30 = oversold.', key="sw_rsi")
        cols[2].slider("% above 50-day average",    -50, 100, (-50, 100),              help='Negative = trading below its 50-day moving average.', key="sw_sma50")
        cols[0].slider("% above 200-day average",   -50, 150, (-50, 150),              help='Negative = below the long-term trend line.', key="sw_sma200")
        cols[1].selectbox("Sort by",       ["total_score","trend_score","momentum_score",
                                       "volume_score","return_20d_pct","volume_ratio","rsi_14"], format_func=_sort_label, key="sw_sort")


def filters_longterm():
    with _panel("Filter & sort results"):
        df_lt = st.session_state.get("df_longterm", pd.DataFrame())
        syms    = ["All"] + sorted(df_lt["symbol"].dropna().unique().tolist())            if not df_lt.empty and "symbol"            in df_lt else ["All"]
        sectors = ["All"] + sorted(df_lt["sector"].dropna().unique().tolist())            if not df_lt.empty and "sector"            in df_lt else ["All"]
        buckets = ["All"] + sorted(df_lt["investment_bucket"].dropna().unique().tolist()) if not df_lt.empty and "investment_bucket" in df_lt else ["All"]
        regimes = ["All"] + sorted(df_lt["signal_regime"].dropna().unique().tolist())     if not df_lt.empty and "signal_regime"     in df_lt else ["All"]
        events  = ["All"] + sorted(df_lt["event_tag"].dropna().unique().tolist())         if not df_lt.empty and "event_tag"         in df_lt else ["All"]
        cols = st.columns(3)
        cols[0].selectbox("Ticker",              syms,                                key="lt_sym")
        cols[1].selectbox("Sector",              sectors,                             key="lt_sector")
        cols[2].selectbox("Investment style",   buckets,                             help='How the stock is classified, e.g. quality compounder, value, dividend.', format_func=_nice, key="lt_bucket")
        cols[0].selectbox("Signal grade",      ["All","A","B","C","D"],             help='A = strongest, cleanest signal · D = weakest.', format_func=_nice, key="lt_quality")
        cols[1].selectbox("Earnings timing",           events,                              help='Filter out stocks reporting earnings soon, which can gap either way.', format_func=_nice, key="lt_event_tag")
        cols[2].selectbox("Market condition",       regimes,                             help='Trend / range / volatile regime the signal formed in.', format_func=_nice, key="lt_regime")
        cols[0].slider("Minimum score",     0, 100, 0,                           help="0-100. Higher = more of the scanner's checks passed.", key="lt_min_score")
        cols[1].number_input("Minimum company size ($B)",min_value=0.0, value=0.0, step=1.0, help='Market value in billions of dollars.', key="lt_min_mcap")
        cols[2].number_input("Maximum P/E",          min_value=0.0, value=200.0, step=5., help='Price ÷ earnings. Lower = cheaper relative to profits.', key="lt_pe_max")
        cols[0].slider("Minimum dividend yield (%)",     0.0, 10.0, 0.0, step=0.5,           key="lt_min_div")
        cols[1].slider("Minimum revenue growth (%)",-50, 100, -50,                       help='Year-on-year sales growth.', key="lt_min_rev_g")
        cols[2].number_input("Maximum debt ÷ equity (%)",          min_value=0.0, value=500.0, step=10.,help='100 = debt equal to shareholder equity.', key="lt_max_de")
        cols[0].selectbox("Sort by",             ["total_score","valuation_score","quality_score",
                                             "growth_score","dividend_yield","revenue_growth",
                                             "roe","debt_to_equity"], format_func=_sort_label, key="lt_sort")


def filters_options():
    with _panel("Filter & sort results"):
            st.caption("Filters apply to the Opportunity Scanner results.")
            from app.options_workstation.config import ALERT_CATEGORIES as OW_CATS
            cats = ["All"] + OW_CATS
            cols = st.columns(3)
            cols[0].selectbox("Signal type", cats,                                    format_func=_nice, key="opt_ws_cat")
            cols[1].slider("Minimum score",      0, 100, 50,                              help="0-100. Higher = more of the scanner's checks passed.", key="opt_ws_min_score")
            cols[2].number_input("Minimum option volume", min_value=0, value=0, step=50, help='Average contracts traded per day; low volume = hard to trade.', key="opt_ws_min_vol")
            cols[0].slider("Maximum bid-ask spread (%)",   0.0, 15.0, 15.0, step=0.5,              help='Wide spreads cost you on entry and exit.', key="opt_ws_max_spread")
            cols[1].checkbox("Show hard-to-trade (avoid) list", value=False,            key="opt_ws_show_avoid")


def filters_market_us():
    from app.market_scanner.config import ALERT_CATEGORIES
    with _panel("Filter & sort results"):
        cols = st.columns(3)
        cols[0].text_input("Sector contains",placeholder="Technology",              key="ms_us_sector")
        cols[1].selectbox("Signal type",   ["All"] + ALERT_CATEGORIES,            format_func=_nice, key="ms_us_alert_cat")
        cols[2].selectbox("Rating",           ["All","STRONG_WATCH","WATCH","LIGHT_WATCH","IGNORE"], format_func=_nice, key="ms_us_rating")
        cols[0].selectbox("Risk level",       ["All","LOW","MEDIUM","HIGH"],          format_func=_nice, key="ms_us_risk")
        cols[1].slider("Minimum score",  0, 100, 40,                            help="0-100. Higher = more of the scanner's checks passed.", key="ms_us_min_score")
        cols[2].slider("Minimum volume vs normal (×)",    0.0, 5.0, 0.0, step=0.1,              help='2 = trading twice its usual volume.', key="ms_us_min_vr")
        cols[0].number_input("Maximum P/E (0 = any)",min_value=0.0, value=0.0, step=5.,   help='Price ÷ earnings. Lower = cheaper relative to profits.', key="ms_us_max_pe")
        cols[1].slider("Minimum dividend yield (%)",  0.0, 10.0, 0.0, step=0.5,             key="ms_us_min_div")
        cols[2].checkbox("Show every ticker (not just alerts)", value=False,                           key="ms_us_show_all")
        cols[0].number_input("Limit tickers scanned (0 = all)", min_value=0, value=0, step=50, help='Smaller = faster scan.', key="ms_us_max_t")
        cols[1].checkbox("Refresh stock list", value=False,                           help='Re-download the list of tickers before scanning.', key="ms_us_refresh_univ")


def filters_market_my():
    from app.market_scanner.config import ALERT_CATEGORIES
    with _panel("Filter & sort results"):
        st.caption("MY stocks: prices in MYR. The default 0 scans the full available Bursa universe.")
        cols = st.columns(3)
        cols[0].text_input("Sector contains",placeholder="Financial Services",      key="ms_my_sector")
        cols[1].selectbox("Signal type",   ["All"] + ALERT_CATEGORIES,            format_func=_nice, key="ms_my_alert_cat")
        cols[2].selectbox("Rating",           ["All","STRONG_WATCH","WATCH","LIGHT_WATCH","IGNORE"], format_func=_nice, key="ms_my_rating")
        cols[0].selectbox("Risk level",       ["All","LOW","MEDIUM","HIGH"],          format_func=_nice, key="ms_my_risk")
        cols[1].slider("Minimum score",  0, 100, 40,                            help="0-100. Higher = more of the scanner's checks passed.", key="ms_my_min_score")
        cols[2].slider("Minimum volume vs normal (×)",    0.0, 5.0, 0.0, step=0.1,              help='2 = trading twice its usual volume.', key="ms_my_min_vr")
        cols[0].number_input("Maximum P/E (0 = any)",min_value=0.0, value=0.0, step=5.,   help='Price ÷ earnings. Lower = cheaper relative to profits.', key="ms_my_max_pe")
        cols[1].slider("Minimum dividend yield (%)",  0.0, 10.0, 0.0, step=0.5,             key="ms_my_min_div")
        cols[2].checkbox("Show every ticker (not just alerts)", value=False,                           key="ms_my_show_all")
        cols[0].number_input("Limit tickers scanned (0 = all)", min_value=0, value=0, step=10,  help='Smaller = faster scan.', key="ms_my_max_t")
        cols[1].checkbox("Refresh stock list", value=False,                           help='Re-download the list of tickers before scanning.', key="ms_my_refresh_univ")
