"""FinVision UI — portfolio (split from app.py)."""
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


def _portfolio_analyzer_tab():
    from app.portfolio.analyzer import analyze_portfolio

    st.markdown("### 💼 Portfolio Risk Analyzer")
    st.caption("Input your holdings to get sector exposure, correlation, beta, and risk metrics")

    # Load/save holdings from session state
    if "_portfolio_holdings" not in st.session_state or st.session_state["_portfolio_holdings"] is None:
        st.session_state["_portfolio_holdings"] = [
            {"ticker": "", "shares": 0.0, "avg_cost": 0.0}
        ]

    holdings = st.session_state["_portfolio_holdings"]

    st.markdown("#### Enter Your Holdings")
    st.caption("Add one row per position. US and Bursa (.KL) tickers both supported.")

    # Input form as DataFrame editor
    holdings_df = pd.DataFrame(holdings)
    if "ticker" not in holdings_df.columns:
        holdings_df = pd.DataFrame([{"ticker": "", "shares": 0.0, "avg_cost": 0.0}])

    edited = st.data_editor(
        holdings_df,
        num_rows="dynamic",
        column_config={
            "ticker":   st.column_config.TextColumn("Ticker", help="e.g. AAPL or 1155.KL"),
            "shares":   st.column_config.NumberColumn("Shares", min_value=0.0, step=1.0),
            "avg_cost": st.column_config.NumberColumn("Avg Cost ($)", min_value=0.0, step=0.01, format="%.2f"),
        },
        hide_index=True,
        use_container_width=True,
        key="portfolio_editor",
    )

    col_save, col_analyze, _ = st.columns([1, 1, 4])
    with col_save:
        if st.button("💾 Save", key="save_portfolio"):
            st.session_state["_portfolio_holdings"] = edited.to_dict("records")
            st.success("Saved.")
    with col_analyze:
        run_port = st.button("▶ Analyze Portfolio", key="run_portfolio", type="primary")

    if run_port:
        valid = [r for r in edited.to_dict("records") if r.get("ticker") and r.get("shares", 0) > 0]
        if not valid:
            st.warning("Add at least one holding with a ticker and share count.")
        else:
            with st.spinner("Analyzing portfolio..."):
                result = analyze_portfolio(valid)
            st.session_state["_portfolio_result"] = result

    result = st.session_state.get("_portfolio_result")
    if not result:
        st.info("Enter your holdings above and click **▶ Analyze Portfolio**.")
        return

    # ── Summary ──────────────────────────────────────────────────────────────
    st.divider()
    st.markdown("#### Portfolio Summary")
    s1, s2, s3, s4, s5 = st.columns(5)
    s1.metric("Total Value",    f"${result['total_value']:,.2f}")
    s2.metric("Total Cost",     f"${result['total_cost']:,.2f}")
    pnl = result["total_pnl"]
    s3.metric("Total P&L",      f"${pnl:,.2f}", f"{result['total_pnl_pct']:+.1f}%")
    s4.metric("Portfolio Beta", f"{result['port_beta']:.2f}",
              help="Beta > 1 = moves more than the market. Beta < 1 = less volatile.")
    if result.get("daily_var_95"):
        s5.metric("Daily VaR 95%", f"${result['daily_var_95']:,.0f}",
                  help="95% confidence: your portfolio is unlikely to lose more than this in one day.")

    # ── Positions table ───────────────────────────────────────────────────────
    st.markdown("#### Positions")
    pos_df = pd.DataFrame(result["positions"])[
        ["ticker", "shares", "avg_cost", "current_price", "market_value", "pnl", "pnl_pct", "weight", "sector", "beta"]
    ]
    pos_df.columns = ["Ticker", "Shares", "Avg Cost", "Current", "Value", "P&L", "P&L%", "Weight%", "Sector", "Beta"]

    def color_pnl(val):
        if isinstance(val, (int, float)):
            return f"color: {'#22c55e' if val >= 0 else '#ef4444'}"
        return ""

    st.dataframe(pos_df.style.applymap(color_pnl, subset=["P&L", "P&L%"]),
                 use_container_width=True, hide_index=True)

    col_pie, col_corr = st.columns(2)

    # ── Sector Exposure Pie ───────────────────────────────────────────────────
    with col_pie:
        st.markdown("**Sector Exposure**")
        sec_exp = result.get("sector_exposure", {})
        if sec_exp:
            pie_fig = px.pie(
                names=list(sec_exp.keys()),
                values=list(sec_exp.values()),
                hole=0.4,
                color_discrete_sequence=px.colors.qualitative.Set2,
            )
            pie_fig.update_layout(
                template="plotly_dark", height=280, margin=dict(l=10, r=10, t=10, b=10),
                paper_bgcolor="#0f1117", showlegend=True,
                legend=dict(font=dict(size=10), orientation="v"),
            )
            st.plotly_chart(pie_fig, use_container_width=True)

        # Risk warning
        top = sorted(sec_exp.items(), key=lambda x: x[1], reverse=True)
        if top and top[0][1] > 40:
            st.warning(f"⚠️ **Concentration risk:** {top[0][1]:.0f}% in {top[0][0]}. Consider diversifying.")

    # ── Correlation Heatmap ────────────────────────────────────────────────────
    with col_corr:
        st.markdown("**Correlation Matrix**")
        corr = result.get("corr_matrix")
        if corr is not None and not corr.empty:
            corr_fig = go.Figure(go.Heatmap(
                z=corr.values,
                x=corr.columns.tolist(),
                y=corr.index.tolist(),
                colorscale="RdYlGn",
                zmin=-1, zmax=1,
                text=corr.round(2).values,
                texttemplate="%{text}",
                textfont=dict(size=9),
            ))
            corr_fig.update_layout(
                template="plotly_dark", height=280,
                margin=dict(l=20, r=20, t=10, b=10),
                paper_bgcolor="#0f1117",
            )
            st.plotly_chart(corr_fig, use_container_width=True)
            st.caption("High correlation (>0.8) between positions = concentrated risk, not true diversification.")
        else:
            st.info("Need 2+ positions with price history for correlation.")

    st.divider()
    st.markdown("#### Portfolio Stress Test")
    st.caption("A beta-based scenario estimate. It is not a forecast and does not capture gaps, changing correlations, currency moves, or position-specific news.")
    market_move = st.slider("Assumed broad-market move", min_value=-20, max_value=20, value=-5, step=1, format="%d%%", key="portfolio_stress_move")
    portfolio_beta = result.get("port_beta", 1.0) or 1.0
    estimated_pct = portfolio_beta * market_move
    total_value = result.get("total_value", 0) or 0
    estimated_change = total_value * estimated_pct / 100
    st1, st2, st3 = st.columns(3)
    st1.metric("Market scenario", f"{market_move:+d}%")
    st2.metric("Estimated portfolio move", f"{estimated_pct:+.1f}%")
    st3.metric("Estimated value change", f"${estimated_change:+,.0f}")
    st.caption("Interpretation: with beta {:.2f}, a {}% market move would imply an approximate {}% portfolio move under a simple linear model.".format(portfolio_beta, market_move, round(estimated_pct, 1)))
