"""FinVision UI — confluence (split from app.py)."""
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
from ui.common import load_watchlist, show_scan_report


def _confluence_scanner_tab():
    from app.confluence.engine import (
        SCENARIOS, SCENARIO_DESCRIPTIONS, REGIME_SCENARIO,
        SUB_SCORE_COLS, batch_confluence,
    )
    from app.market_scanner.data_sources import batch_fetch
    from app.market_scanner.universes import get_universe as ms_get_universe
    from app.quant.regime import detect_regime, REGIME_COLORS, REGIME_ADVICE

    st.subheader("🏆 Confluence Scanner — Scenario-Adaptive Stock Ranking")
    st.caption("Combines technical + fundamental + momentum signals into one score. Adjusts automatically to market regime.")
    st.warning("Research use only — not financial advice. Always verify with your own analysis.")

    # ── Regime banner ────────────────────────────────────────────────────────
    regime_data = detect_regime()
    regime      = regime_data.get("regime", "UNKNOWN")
    r_color     = REGIME_COLORS.get(regime, "#888888")
    r_summary   = regime_data.get("summary", "")
    r_advice    = regime_data.get("advice", ("", ""))

    st.markdown(
        f"<div style='background:{r_color}22;border-left:4px solid {r_color};"
        f"padding:10px 16px;border-radius:6px;margin-bottom:12px'>"
        f"<b style='color:{r_color}'>Market Regime: {regime}</b>&nbsp;&nbsp;"
        f"<span style='color:#ccc'>{r_summary}</span><br>"
        f"<small style='color:#aaa'>{r_advice[1] if isinstance(r_advice, tuple) and len(r_advice) > 1 else ''}</small>"
        f"</div>",
        unsafe_allow_html=True,
    )

    auto_scenario = REGIME_SCENARIO.get(regime, "quality_growth")

    # ── Controls ─────────────────────────────────────────────────────────────
    col_a, col_b, col_c, col_d = st.columns([2, 1, 1, 1])

    with col_a:
        scenario_labels = list(SCENARIOS.values())
        scenario_keys   = list(SCENARIOS.keys())
        sel_label = st.selectbox(
            "Scenario",
            scenario_labels,
            index=0,
            key="conf_scenario",
            help="Auto uses regime-detected strategy. Others override manually.",
        )
        sel_scenario = scenario_keys[scenario_labels.index(sel_label)]
        active_scenario = auto_scenario if sel_scenario == "auto" else sel_scenario
        st.caption(f"_{SCENARIO_DESCRIPTIONS.get(sel_scenario, '')}_{' → **' + SCENARIOS.get(active_scenario,'') + '**' if sel_scenario == 'auto' else ''}")

    with col_b:
        market = st.selectbox("Market", ["US", "MY", "Watchlist"], key="conf_market")

    with col_c:
        max_tickers = st.number_input(
            "Max tickers (0 = all)", min_value=0, max_value=10000,
            value=0,
            step=10, key="conf_max_t",
        )

    with col_d:
        st.markdown("<br>", unsafe_allow_html=True)
        run_btn = st.button("▶ Run Scan", type="primary", key="conf_run")

    if run_btn:
        st.session_state["_conf_trigger"]  = True
        st.session_state["_conf_scenario"] = active_scenario
        st.session_state["_conf_market"]   = market
        st.session_state["_conf_max"]      = int(max_tickers)

    if st.session_state.get("_conf_trigger", False):
        st.session_state["_conf_trigger"] = False
        _scenario = st.session_state.get("_conf_scenario", "quality_growth")
        _market   = st.session_state.get("_conf_market", "US")
        _max_t    = st.session_state.get("_conf_max", 100)

        progress = st.progress(0, text="Loading universe...")
        status   = st.empty()

        try:
            if _market == "Watchlist":
                wl = load_watchlist()
                if not wl:
                    st.error("Watchlist is empty. Add symbols in Settings.")
                    progress.empty()
                    return
                tickers = wl[:_max_t] if _max_t else wl
                mkt_code = "US"
            else:
                univ_df  = ms_get_universe(market_mode=_market)
                tickers  = univ_df["ticker"].tolist()
                if _max_t:
                    tickers = tickers[:_max_t]
                mkt_code = _market

            progress.progress(5, text=f"Universe: {len(tickers)} tickers. Fetching data...")

            def _cb(i, total, sym):
                pct = 5 + int((i / total) * 80)
                progress.progress(pct, text=f"Fetching {sym} ({i+1}/{total})")
                status.text(sym)

            raw_df = batch_fetch(tickers, market=mkt_code, progress_cb=_cb, use_cache=True)
            show_scan_report(raw_df if hasattr(raw_df, "attrs") else None, "Confluence data fetch")

            if raw_df.empty:
                st.error("No data returned.")
                progress.empty(); status.empty()
                return

            progress.progress(88, text="Scoring confluence...")
            scored_df = batch_confluence(raw_df, _scenario)
            progress.progress(100, text="Done.")
            status.empty()

            st.session_state["_conf_result"]   = scored_df
            st.session_state["_conf_scen_used"] = _scenario
            st.session_state["_conf_mkt_used"]  = _market

        except Exception as e:
            st.error(f"Scan failed: {e}")
            progress.empty(); status.empty()
            return

    # ── Results ───────────────────────────────────────────────────────────────
    scored_df  = st.session_state.get("_conf_result")
    scen_used  = st.session_state.get("_conf_scen_used", "")
    mkt_used   = st.session_state.get("_conf_mkt_used", "")

    if scored_df is None or (isinstance(scored_df, __import__("pandas").DataFrame) and scored_df.empty):
        st.info("Configure your scenario and market above, then click **Run Scan**.")
        return

    import pandas as pd
    import plotly.graph_objects as go
    import plotly.express as px

    scen_label = SCENARIOS.get(scen_used, scen_used)
    st.markdown(f"**Last scan:** {scen_label} · {mkt_used} · {len(scored_df)} stocks scored")

    # ── Summary metrics ───────────────────────────────────────────────────────
    grade_counts = scored_df["grade"].value_counts()
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Stocks Scanned", len(scored_df))
    m2.metric("Avg Score", f"{scored_df['confluence_score'].mean():.1f}")
    m3.metric("Grade S (≥80)", int(grade_counts.get("S", 0)), delta="Elite setup")
    m4.metric("Grade A (≥70)", int(grade_counts.get("A", 0)))
    m5.metric("Grade B (≥58)", int(grade_counts.get("B", 0)))

    # ── Tabs: Table | Top Cards | Score Breakdown ─────────────────────────────
    rt1, rt2, rt3 = st.tabs(["📋 Ranked Table", "🏆 Top Picks", "📊 Score Breakdown"])

    # Grade → color map
    GRADE_COLORS = {"S": "#00e676", "A": "#40c4ff", "B": "#ffab40", "C": "#ff9800", "D": "#ff5252"}

    with rt1:
        min_score = st.slider("Min confluence score", 0, 100, 40, key="conf_min_score")
        show_cols = [
            "symbol", "company", "sector", "current_price", "daily_return_pct",
            "confluence_score", "grade", "setup_hint",
            "quality_score", "valuation_score", "growth_score",
            "trend_score", "momentum_score", "dividend_score",
            "rsi_14", "volume_ratio", "pct_vs_sma200",
            "confidence_label", "days_to_earnings",
        ]
        disp_df = scored_df[scored_df["confluence_score"] >= min_score][
            [c for c in show_cols if c in scored_df.columns]
        ].reset_index(drop=True)

        st.caption(f"{len(disp_df)} stocks with confluence ≥ {min_score}")

        def _color_grade(val):
            return f"color: {GRADE_COLORS.get(str(val), '#aaa')}; font-weight: bold"

        def _color_score(val):
            try:
                v = float(val)
                if v >= 80: return "background-color: #00e67622"
                if v >= 70: return "background-color: #40c4ff22"
                if v >= 58: return "background-color: #ffab4022"
                return ""
            except Exception:
                return ""

        styled = disp_df.style.applymap(_color_grade, subset=["grade"]) \
            .applymap(_color_score, subset=["confluence_score"])
        st.dataframe(styled, use_container_width=True)

        # Download
        try:
            csv = disp_df.to_csv(index=False).encode("utf-8")
            st.download_button("⬇️ Download CSV", csv, "confluence_scan.csv", "text/csv", key="conf_dl")
        except Exception:
            pass

    with rt2:
        top_n = st.slider("Show top N picks", 5, min(30, len(scored_df)), min(10, len(scored_df)), key="conf_topn")
        top   = scored_df.head(top_n)

        for _, row in top.iterrows():
            grade  = row.get("grade", "D")
            score  = row.get("confluence_score", 0)
            sym    = row.get("symbol", "")
            co     = row.get("company", sym)
            sector = row.get("sector", "")
            hint   = row.get("setup_hint", "")
            price  = row.get("current_price")
            ret1d  = row.get("daily_return_pct")
            conf_l = row.get("confidence_label", "LOW")
            g_color = GRADE_COLORS.get(grade, "#aaa")

            ret_str = f"{ret1d:+.1f}%" if ret1d is not None else "—"
            price_str = f"${price:.2f}" if price else "—"

            st.markdown(
                f"<div style='background:#1e1e2e;border-left:4px solid {g_color};"
                f"padding:10px 14px;border-radius:6px;margin-bottom:8px'>"
                f"<span style='color:{g_color};font-size:1.1em;font-weight:bold'>Grade {grade} &nbsp; {score:.0f}/100</span>"
                f"&nbsp;&nbsp;<b>{sym}</b> — {co}<br>"
                f"<small style='color:#aaa'>{sector} &nbsp;|&nbsp; {price_str} &nbsp; {ret_str} today"
                f" &nbsp;|&nbsp; Data: {conf_l}</small><br>"
                f"<small style='color:#7ec8e3'>{hint}</small>"
                f"</div>",
                unsafe_allow_html=True,
            )

    with rt3:
        pick = st.selectbox(
            "Select stock for score breakdown",
            scored_df["symbol"].tolist(),
            key="conf_pick",
        )
        row = scored_df[scored_df["symbol"] == pick]
        if not row.empty:
            row = row.iloc[0]
            sub_scores = {
                "Quality":   row.get("quality_score", 0),
                "Valuation": row.get("valuation_score", 0),
                "Growth":    row.get("growth_score", 0),
                "Trend":     row.get("trend_score", 0),
                "Momentum":  row.get("momentum_score", 0),
                "Dividend":  row.get("dividend_score", 0),
            }

            # Radar chart
            categories = list(sub_scores.keys())
            values     = list(sub_scores.values())
            fig_radar = go.Figure(go.Scatterpolar(
                r=values + [values[0]],
                theta=categories + [categories[0]],
                fill="toself",
                line_color="#40c4ff",
                fillcolor="rgba(64,196,255,0.15)",
            ))
            fig_radar.update_layout(
                polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
                showlegend=False,
                title=f"{pick} — Sub-Score Radar (Confluence: {row.get('confluence_score',0):.0f}/100)",
                paper_bgcolor="#0e1117",
                font=dict(color="#ccc"),
            )
            st.plotly_chart(fig_radar, use_container_width=True, key=f"conf_radar_{pick}")

            # Key stats row
            s1, s2, s3, s4, s5, s6 = st.columns(6)
            s1.metric("Confluence", f"{row.get('confluence_score',0):.0f}")
            s2.metric("RSI", f"{row.get('rsi_14',0):.0f}" if row.get("rsi_14") else "—")
            s3.metric("vs SMA200", f"{row.get('pct_vs_sma200',0):.1f}%" if row.get("pct_vs_sma200") is not None else "—")
            s4.metric("Vol Ratio", f"{row.get('volume_ratio',0):.1f}x" if row.get("volume_ratio") else "—")
            s5.metric("5D Return", f"{row.get('return_5d_pct',0):.1f}%" if row.get("return_5d_pct") is not None else "—")
            s6.metric("To Earnings", f"{int(row.get('days_to_earnings',0))}d" if row.get("days_to_earnings") is not None else "—")

            st.caption(f"Setup: {row.get('setup_hint','')}")
