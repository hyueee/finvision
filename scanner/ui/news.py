"""FinVision UI — news (split from app.py)."""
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
from ui.common import load_watchlist


def _latest_news_tab():
    from ui.game_ui import track
    track("news")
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
