"""FinVision UI — today (split from app.py)."""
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
from ui import charts
from ui.ai_panel import market_ai_card


def _analysis_hub_tab():
    """Visual start page: market snapshot, best ideas, sector map and risk radar."""
    from app.shared.prefs import in_focus, market_focus

    focus = market_focus()
    _hero()
    st.caption("Yahoo Finance data, may be delayed · research use only, verify with your broker before acting.")
    if focus in ("US", "ALL"):
        charts.market_strip(key="today_strip")

    latest = []
    for label, loader, score_col, fields, bucket_col in [
        ("Intraday", load_intraday_latest, "total_score", ["symbol", "total_score", "setup_bucket", "current_price"], "setup_bucket"),
        ("Swing", load_swing_latest, "total_score", ["symbol", "total_score", "setup_bucket", "current_price"], "setup_bucket"),
        ("Long-Term", load_longterm_latest, "total_score", ["symbol", "total_score", "investment_bucket", "current_price"], "investment_bucket"),
        ("Options", load_options_latest, "total_score", ["underlying", "total_score", "strategy_hint", "bid", "ask"], "strategy_hint"),
    ]:
        try:
            df = loader()
            if df is not None and not df.empty:
                latest.append((label, _focus_filter(df, in_focus), score_col, fields, bucket_col))
        except Exception:
            pass
    try:
        from app.options_workstation.outputs import load_latest_scanner
        ws_df = load_latest_scanner()
        if ws_df is not None and not ws_df.empty:
            latest.append(("Options Workstation", _focus_filter(ws_df, in_focus), "total_options_score",
                           ["ticker", "total_options_score", "top_strategy_1", "top_setup_1_action", "top_setup_1_score"],
                           "category"))
    except Exception:
        pass
    latest = [item for item in latest if not item[1].empty]

    risk_sources = {
        label: df for label, df, _, _, _ in latest
        if label in ("Intraday", "Swing", "Long-Term", "Options Workstation")
    }
    market_latest = None
    try:
        from app.market_scanner.outputs import load_latest_scan
        market_latest = load_latest_scan().get("full_scan")
        if market_latest is not None and not market_latest.empty:
            market_latest = _focus_filter(market_latest, in_focus)
            if not market_latest.empty:
                risk_sources["Market"] = market_latest
    except Exception:
        market_latest = None

    metrics = {label: df for label, df, _, _, _ in latest}
    cols = st.columns(5)
    for column, label in zip(cols, ["Intraday", "Swing", "Long-Term", "Options", "Options Workstation"]):
        short = "Opt. Workstation" if label == "Options Workstation" else label
        column.metric(short, len(metrics[label]) if label in metrics else "—",
                      help=None if label in metrics else "No saved scan for this market focus yet")
    if not latest and market_latest is None:
        _start_here()
        return

    # Best ideas across every scanner, one chart
    combined = []
    for label, df, score_col, fields, bucket_col in latest:
        name_col = next((c for c in ("symbol", "ticker", "underlying") if c in df.columns), None)
        if name_col and score_col in df.columns:
            part = df[[name_col, score_col]].rename(columns={name_col: "ticker", score_col: "score"})
            part["scanner"] = label
            combined.append(part.dropna(subset=["score"]))
    if combined:
        _ai_facts = {
            "market_focus": focus,
            "top_ideas": pd.concat(combined, ignore_index=True).sort_values("score", ascending=False)
                           .drop_duplicates("ticker").head(20).round(1).to_dict("records"),
            "ideas_per_scanner": {label: len(df) for label, df, _, _, _ in latest},
        }
        if market_latest is not None and not market_latest.empty and "sector" in market_latest:
            _ai_facts["avg_score_by_sector"] = (market_latest.groupby("sector")["total_score"].mean()
                                                .round(1).sort_values(ascending=False).head(11).to_dict())
        market_ai_card(_ai_facts)
    left, right = st.columns([3, 2])
    with left:
        if combined:
            allc = pd.concat(combined, ignore_index=True)
            allc["label"] = allc["ticker"].astype(str) + " · " + allc["scanner"]
            charts.top_ideas_bar(allc, "label", "score", "scanner", key="today_top_ideas",
                                 color_map=charts.SCANNER_COLORS, title="Top 15 ideas across scanners")
    with right:
        charts.setup_sunburst({label: (df, b) for label, df, _, _, b in latest}, key="today_mix",
                              title="Setup mix by scanner")

    if market_latest is not None and not market_latest.empty:
        charts.sector_treemap(market_latest, key="today_sector_map",
                              title="Market scan by sector — size = stocks, colour = avg score")

    with st.expander("Top 5 per scanner (tables)", expanded=False):
        for label, df, score_col, fields, _ in latest:
            st.markdown(f"**{label}**")
            available = [field for field in fields if field in df.columns]
            view = df.sort_values(score_col, ascending=False)[available].head(5) if score_col in df.columns else df[available].head(5)
            st.dataframe(view, use_container_width=True, hide_index=True)
        st.caption("Open Options → Opportunity Scanner for contract direction, net debit/credit range, and payoff analysis.")

    with st.expander("How to read FinVision scores", expanded=False):
        st.markdown(
            "- **Scanner score** ranks the quality of a market or investment setup.\n"
            "- **Strategy score** measures how well an options strategy fits trend, IV, liquidity, and event timing.\n"
            "- **Entry score** measures how executable the suggested order is: strategy fit (65%), quote quality (25%), and liquidity (10%).\n"
            "- A high score is not a prediction. Check the thesis, risk, event calendar, and price range before making any decision."
        )

    _risk_radar_panel(risk_sources)
    diagnostic_sources = {label: (df, score_col) for label, df, score_col, _, _ in latest}
    if "Market" in risk_sources:
        diagnostic_sources["Market"] = (risk_sources["Market"], "total_score")
    _score_diagnostics_panel(diagnostic_sources)


def _hero():
    from datetime import datetime
    from app.shared import game

    p = game.load_player()
    info = game.level_info(p["xp"])
    hour = datetime.now().hour
    greet = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
    done = len(p["today"].get("quests_done", [])) if p["today"].get("date") == datetime.now().date().isoformat() else 0
    st.markdown(
        f"<div class='fv-hero'><h2>{greet} 👋</h2>"
        f"<p>Level {info['level']} · {info['title']} · 🔥 {p.get('streak', 0)}-day streak · "
        f"🎯 {done}/3 quests done today</p></div>", unsafe_allow_html=True)


def _start_here():
    from ui import nav

    st.markdown("### 🚀 Start here")
    st.caption("Three quick steps to fill this page. Each one earns XP.")
    steps = [
        ("1", "📈", "Find setups", "Scan ~570 US stocks for swing trade setups. Takes about a minute.", "Run a Swing scan", "Swing"),
        ("2", "🔬", "Research a stock", "Score, chart, valuation and risks for any ticker, in plain English.", "Open Stock Analysis", "Stock Analysis"),
        ("3", "🎮", "Play You vs Claude", "Trade $100k of fake money and try to beat Claude's bot and the S&P 500.", "Start playing", "Paper Trading"),
    ]
    cols = st.columns(3)
    for col, (n, icon, title, desc, btn, target) in zip(cols, steps):
        with col:
            st.markdown(f"<div class='fv-card'><div class='fv-step'>{icon}</div><b>Step {n} · {title}</b>"
                        f"<div class='fv-sub'>{desc}</div></div>", unsafe_allow_html=True)
            if st.button(btn, key=f"start_{n}", type="primary" if n == "1" else "secondary", use_container_width=True):
                nav.go(target)


def _focus_filter(df: pd.DataFrame, in_focus) -> pd.DataFrame:
    """Keep only rows whose ticker matches the current market focus."""
    col = next((c for c in ("symbol", "ticker", "underlying") if c in df.columns), None)
    if col is None:
        return df
    return df[df[col].astype(str).map(in_focus)].reset_index(drop=True)


def _score_diagnostics_panel(sources: dict):
    """Show whether saved scanner scores discriminate and avoid redundant inputs."""
    from app.shared.score_diagnostics import analyze_score_distribution

    st.divider()
    st.markdown("### 🧪 Score Quality Diagnostics")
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
    charts.score_boxes({k: v for k, v in sources.items() if k in reports}, key="score_diag_boxes")
    with st.expander("Diagnostics table", expanded=False):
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
    st.markdown("### 🛡️ Risk Radar — Avoid for Now")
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

    v1, v2 = st.columns([2, 3])
    with v1:
        charts.severity_donut(radar_df, key="risk_donut")
    with v2:
        charts.risk_bars(radar_df, key="risk_bars")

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
    with st.expander(f"Flagged stocks table ({len(visible)})", expanded=False):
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
