"""FinVision UI — earnings (split from app.py)."""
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
from ui import charts


def _earnings_calendar_tab():
    from ui.game_ui import track
    track("earnings")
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
    tl = df.copy()
    tl["date"] = pd.to_datetime(tl["earnings_date"], errors="coerce")
    tl = tl.dropna(subset=["date"])
    if not tl.empty:
        tl["beat rate %"] = tl["beat_rate_pct"].fillna(50)
        tl["record"] = tl["beat_rate_pct"].apply(
            lambda b: "no history" if pd.isna(b) else "beats often (≥75%)" if b >= 75 else "mixed" if b >= 50 else "misses often")
        fig = px.scatter(tl, x="date", y="sector", color="record", text="symbol",
                         hover_data={"symbol": True, "beat rate %": True, "avg_eps_surprise_pct": True, "date": "|%a %d %b"},
                         color_discrete_map={"beats often (≥75%)": charts.GREEN, "mixed": charts.AMBER,
                                             "misses often": charts.RED, "no history": charts.GREY},
                         title="Earnings timeline — who reports when, coloured by beat history")
        fig.update_traces(textposition="top center", marker=dict(size=12))
        fig.add_vrect(x0=pd.Timestamp.now().normalize(), x1=pd.Timestamp.now().normalize() + pd.Timedelta(days=7),
                      fillcolor=charts.RED, opacity=0.07, line_width=0, annotation_text="next 7 days",
                      annotation_position="top left")
        fig.update_layout(yaxis_title=None, xaxis_title=None)
        charts.show(charts._layout(fig, height=max(320, 45 * tl["sector"].nunique() + 140)), "earn_timeline")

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
