"""FinVision UI — bursa_pro (split from app.py)."""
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
from ui.common import _df_to_excel_bytes


def _bursa_pro_tab():
    from app.malaysia.klci import (
        fetch_klci_data, fetch_constituent_snapshot,
        compute_sector_heatmap, KLCI_30, BURSA_SECTORS,
    )

    st.markdown("### 🇲🇾 Bursa Malaysia Professional Analytics")
    st.caption("FBM KLCI benchmark · Sector heatmap · Constituent performance vs index · Professional ratios")

    bp_tabs = st.tabs(["📊 KLCI Dashboard", "🌡️ Sector Heatmap", "🏆 Constituent Analysis", "📐 Bursa Valuation"])

    # ── KLCI Dashboard ─────────────────────────────────────────────────────────
    with bp_tabs[0]:
        st.subheader("FBM KLCI Index Dashboard")
        col_run, _ = st.columns([2, 5])
        with col_run:
            run_klci = st.button("▶ Refresh KLCI Data", key="run_klci", type="primary", use_container_width=True)

        if run_klci:
            with st.spinner("Fetching KLCI data..."):
                klci = fetch_klci_data(period="1y")
            st.session_state["_bursa_klci_result"] = klci

        klci = st.session_state.get("_bursa_klci_result")
        if not klci:
            st.info("Click **▶ Refresh KLCI Data** to load the index.")
        else:
            k1, k2, k3, k4, k5 = st.columns(5)
            k1.metric("KLCI Level",   f"{klci['level']:,.2f}")
            k2.metric("YTD Return",   f"{klci['return_ytd']:+.2f}%")
            k3.metric("1-Month",      f"{klci['return_1m']:+.2f}%")
            k4.metric("5-Day",        f"{klci['return_5d']:+.2f}%")
            k5.metric("RSI (14)",     f"{klci['rsi']:.0f}")

            sma50  = klci.get("sma50")
            sma200 = klci.get("sma200")
            level  = klci["level"]
            trend  = klci["trend"]

            t1, t2, t3 = st.columns(3)
            t1.metric("SMA50",  f"{sma50:,.2f}" if sma50 else "N/A",
                      f"{'Above ✓' if sma50 and level > sma50 else 'Below ✗'}")
            t2.metric("SMA200", f"{sma200:,.2f}" if sma200 else "N/A",
                      f"{'Above ✓' if sma200 and level > sma200 else 'Below ✗'}")
            t3.metric("Trend", trend)

            hist = klci.get("history")
            if hist is not None and not hist.empty:
                c = hist["Close"]
                fig_klci = go.Figure()
                fig_klci.add_trace(go.Scatter(x=hist.index, y=c, name="KLCI",
                                              line=dict(color="#40c4ff", width=2)))
                if sma50:
                    fig_klci.add_trace(go.Scatter(x=hist.index, y=c.rolling(50).mean(),
                                                  name="SMA50", line=dict(color="#f59e0b", width=1.5)))
                if sma200:
                    fig_klci.add_trace(go.Scatter(x=hist.index, y=c.rolling(200).mean(),
                                                  name="SMA200", line=dict(color="#ef4444", width=1.5)))
                fig_klci.update_layout(
                    title="FBM KLCI — 1 Year",
                    template="plotly_dark", height=350,
                    paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                    margin=dict(l=20, r=20, t=40, b=20),
                    xaxis_rangeslider_visible=False,
                )
                st.plotly_chart(fig_klci, use_container_width=True, key="klci_chart")

    # ── Sector Heatmap ─────────────────────────────────────────────────────────
    with bp_tabs[1]:
        st.subheader("Bursa Malaysia Sector Performance Heatmap")

        sh_c1, sh_c2 = st.columns([2, 1])
        with sh_c1:
            sh_period = st.selectbox("Performance window", ["5d", "1m", "3m"], index=1, key="sh_period")
            period_days = {"5d": 5, "1m": 20, "3m": 60}
        with sh_c2:
            st.markdown("<br>", unsafe_allow_html=True)
            run_sh = st.button("▶ Compute Sector Heatmap", key="run_sh", type="primary", use_container_width=True)

        if run_sh:
            sh_prog = st.progress(0)
            total_t = sum(len(v) for v in BURSA_SECTORS.values())
            def sh_cb(i, n, sym): sh_prog.progress(int(i/n*100))
            with st.spinner("Fetching sector data..."):
                sh_df = compute_sector_heatmap(
                    days=period_days.get(sh_period, 20),
                    progress_cb=sh_cb,
                )
            sh_prog.progress(100)
            st.session_state["_bursa_sector_result"] = sh_df

        sh_df = st.session_state.get("_bursa_sector_result")
        if sh_df is not None and not sh_df.empty:
            # Heatmap-style bar chart
            colors = ["#22c55e" if s == "LEADING" else "#ef4444" if s == "LAGGING" else "#f59e0b"
                      for s in sh_df.get("status", [])]
            fig_sh = go.Figure(go.Bar(
                x=sh_df["avg_return"],
                y=sh_df["sector"],
                orientation="h",
                marker_color=colors,
                text=[f"{v:+.1f}%" for v in sh_df["avg_return"]],
                textposition="outside",
            ))
            fig_sh.update_layout(
                title=f"Bursa Sector Performance ({sh_period})",
                xaxis_title="Average Return %",
                template="plotly_dark", height=400,
                paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                margin=dict(l=160, r=60, t=40, b=40),
            )
            st.plotly_chart(fig_sh, use_container_width=True, key="sh_bar")

            # Sector cards
            for _, row in sh_df.iterrows():
                status = row.get("status", "NEUTRAL")
                color  = "#22c55e" if status == "LEADING" else "#ef4444" if status == "LAGGING" else "#f59e0b"
                st.markdown(
                    f"<span style='color:{color};font-weight:bold'>{row['sector']}</span> — "
                    f"Avg {row['avg_return']:+.2f}% | Best: {row.get('best',0):+.2f}% | "
                    f"Worst: {row.get('worst',0):+.2f}% ({row.get('n',0)} stocks)",
                    unsafe_allow_html=True,
                )
        elif sh_df is not None:
            st.info("No sector data returned. Check internet connection.")
        else:
            st.info("Click **▶ Compute Sector Heatmap** to load sector performance.")

    # ── Constituent Analysis ───────────────────────────────────────────────────
    with bp_tabs[2]:
        st.subheader("FBM KLCI Constituent vs Benchmark Analysis")
        st.caption("Each constituent's return vs the KLCI index, RSI, P/E, and dividend yield.")

        ca_c1, ca_c2 = st.columns([3, 1])
        with ca_c1:
            ca_tickers_input = st.text_input(
                "Custom Bursa tickers (or leave blank for KLCI 30)",
                key="ca_tickers",
                placeholder="1155.KL, 1023.KL, 0166.KL — or leave blank for KLCI 30",
            )
        with ca_c2:
            st.markdown("<br>", unsafe_allow_html=True)
            run_ca = st.button("▶ Analyse Constituents", key="run_ca", type="primary", use_container_width=True)

        if run_ca:
            if ca_tickers_input.strip():
                ca_syms = [t.strip() for t in ca_tickers_input.split(",") if t.strip()]
            else:
                ca_syms = KLCI_30

            ca_prog = st.progress(0)
            def ca_cb(i, n, sym): ca_prog.progress(int(i/n*100))
            with st.spinner(f"Fetching data for {len(ca_syms)} constituents..."):
                ca_df = fetch_constituent_snapshot(ca_syms, progress_cb=ca_cb)
            ca_prog.progress(100)
            st.session_state["_bursa_const_result"] = ca_df

        ca_df = st.session_state.get("_bursa_const_result")
        if ca_df is not None and not ca_df.empty:
            st.metric("Constituents Loaded", len(ca_df))

            # Summary stats
            above = ca_df["above_sma50"].sum() if "above_sma50" in ca_df.columns else 0
            total_c = len(ca_df)
            pct_above = above / total_c * 100 if total_c > 0 else 0
            health = "🟢 Healthy" if pct_above > 60 else "🟡 Mixed" if pct_above > 40 else "🔴 Weak"

            s1, s2, s3 = st.columns(3)
            s1.metric("Above SMA50", f"{above}/{total_c}", f"{pct_above:.0f}% — {health}")
            s2.metric("Avg 20D Return", f"{ca_df['return_20d'].mean():+.2f}%" if "return_20d" in ca_df.columns else "N/A")
            s3.metric("vs KLCI (avg)", f"{ca_df['vs_klci'].mean():+.2f}%" if "vs_klci" in ca_df.columns else "N/A")

            # Leaders and laggards
            if "vs_klci" in ca_df.columns:
                leaders  = ca_df.nlargest(5, "vs_klci")
                laggards = ca_df.nsmallest(5, "vs_klci")

                lc, ll = st.columns(2)
                with lc:
                    st.markdown("**🟢 Leaders vs KLCI (20D)**")
                    for _, r in leaders.iterrows():
                        st.markdown(f"- **{r['ticker']}** ({r.get('name','')}) — {r['vs_klci']:+.2f}%")
                with ll:
                    st.markdown("**🔴 Laggards vs KLCI (20D)**")
                    for _, r in laggards.iterrows():
                        st.markdown(f"- **{r['ticker']}** ({r.get('name','')}) — {r['vs_klci']:+.2f}%")

            # Full table
            st.markdown("**Full Constituent Table:**")
            show_ca = [c for c in ["ticker","name","sector","price","return_5d","return_20d","return_60d",
                                    "vs_klci","rsi","above_sma50","pe","pb","div_yield","mktcap_b","roe"]
                       if c in ca_df.columns]
            st.dataframe(ca_df[show_ca].sort_values("vs_klci", ascending=False).reset_index(drop=True),
                         use_container_width=True, hide_index=True)

            # Scatter: Return vs RSI
            if "rsi" in ca_df.columns and "return_20d" in ca_df.columns:
                fig_ca = px.scatter(
                    ca_df, x="rsi", y="return_20d",
                    color="vs_klci" if "vs_klci" in ca_df.columns else None,
                    hover_data=["ticker","name","sector"],
                    title="RSI vs 20-Day Return (bubble = vs KLCI)",
                    color_continuous_scale="RdYlGn",
                    labels={"rsi": "RSI (14)", "return_20d": "20D Return %"},
                )
                fig_ca.add_vline(x=50, line_dash="dot", line_color="#888", opacity=0.5)
                fig_ca.add_hline(y=0,  line_dash="dot", line_color="#888", opacity=0.5)
                fig_ca.update_layout(template="plotly_dark", height=350,
                                     paper_bgcolor="#0f1117", plot_bgcolor="#161b27")
                st.plotly_chart(fig_ca, use_container_width=True, key="ca_scatter")

            xlsx = _df_to_excel_bytes({"KLCI Constituents": ca_df[show_ca]})
            if xlsx:
                st.download_button("📥 Export Excel", xlsx, "klci_constituents.xlsx",
                                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                   key="ca_xl")
        elif ca_df is not None:
            st.warning("No constituent data returned.")
        else:
            st.info("Click **▶ Analyse Constituents** to load KLCI constituent data.")

    # ── Bursa Valuation ───────────────────────────────────────────────────────
    with bp_tabs[3]:
        st.subheader("Bursa Malaysia Valuation — Individual Stock Deep Dive")
        st.caption("Bursa-specific analysis: NTA for property stocks, DY for REITs, loan growth for banks.")

        bv_ticker = st.text_input("Bursa ticker", placeholder="1155.KL, 5225.KL, 5109.KL",
                                   key="bv_ticker").strip().upper()
        run_bv = st.button("▶ Analyse", key="run_bv", type="primary")

        if run_bv and bv_ticker:
            with st.spinner(f"Fetching data for {bv_ticker}..."):
                try:
                    import yfinance as yf
                    from app.shared.utils import safe_float
                    t    = yf.Ticker(bv_ticker)
                    info = t.info or {}

                    price  = safe_float(info.get("currentPrice") or info.get("regularMarketPrice", 0))
                    pe     = safe_float(info.get("trailingPE", 0))
                    pb     = safe_float(info.get("priceToBook", 0))
                    bvps   = safe_float(info.get("bookValue", 0))
                    dy     = safe_float(info.get("dividendYield", 0)) * 100
                    roe    = safe_float(info.get("returnOnEquity", 0)) * 100
                    pm     = safe_float(info.get("profitMargins", 0)) * 100
                    rev_g  = safe_float(info.get("revenueGrowth", 0))
                    if abs(rev_g) < 0.5: rev_g *= 100
                    mcap   = safe_float(info.get("marketCap", 0))
                    sector = info.get("sector", "")
                    name   = info.get("longName", bv_ticker)

                    bv_result = {
                        "ticker": bv_ticker, "name": name, "sector": sector,
                        "price": price, "pe": pe, "pb": pb, "bvps": bvps,
                        "div_yield": dy, "roe": roe, "profit_margin": pm,
                        "revenue_growth": rev_g, "market_cap_b": mcap / 1e9,
                        "info": info,
                    }
                    st.session_state["_bv_result"] = bv_result
                except Exception as e:
                    st.error(f"Error fetching {bv_ticker}: {e}")

        bv_res = st.session_state.get("_bv_result")
        if bv_res:
            info   = bv_res["info"]
            name   = bv_res["name"]
            sector = bv_res["sector"]
            from app.shared.universe import MY_SECTOR_MAP, MY_INDUSTRY_MAP
            my_sector = MY_SECTOR_MAP.get(bv_res["ticker"], sector)

            st.markdown(f"**{name}** | {my_sector} | MCap: MYR {bv_res['market_cap_b']:.2f}B")
            st.divider()

            r1, r2, r3, r4 = st.columns(4)
            r1.metric("Price (MYR)", f"{bv_res['price']:.3f}")
            r2.metric("P/E", f"{bv_res['pe']:.1f}×" if bv_res['pe'] else "N/A")
            r3.metric("P/B", f"{bv_res['pb']:.2f}×" if bv_res['pb'] else "N/A")
            r4.metric("NTA/Share", f"MYR {bv_res['bvps']:.3f}" if bv_res['bvps'] else "N/A")

            r5, r6, r7, r8 = st.columns(4)
            r5.metric("Dividend Yield", f"{bv_res['div_yield']:.2f}%")
            r6.metric("ROE", f"{bv_res['roe']:.1f}%")
            r7.metric("Net Margin", f"{bv_res['profit_margin']:.1f}%")
            r8.metric("Revenue Growth", f"{bv_res['revenue_growth']:+.1f}%")

            # Sector-specific commentary
            st.divider()
            if "Financial" in my_sector or "Bank" in my_sector:
                st.markdown("**Banking Sector Focus:**")
                nim  = "NIM (Net Interest Margin) — key profitability metric for banks."
                st.info(f"ROE {bv_res['roe']:.1f}% — " + ("Excellent (>12% target for ASEAN banks)" if bv_res['roe'] >= 12 else "Below target for Malaysian banks"))
                st.caption("Key metrics to watch: NIM, Loan Growth %, NPL Ratio, CET1 Capital Ratio, Cost-to-Income Ratio")

            elif "Real Estate" in my_sector or "REIT" in my_sector:
                st.markdown("**REIT / Property Focus:**")
                nta_discount = (bv_res['price'] / bv_res['bvps'] - 1) * 100 if bv_res['bvps'] > 0 else 0
                if nta_discount < -10:
                    st.success(f"Trading at {abs(nta_discount):.0f}% **discount** to NTA — potentially undervalued for REIT")
                elif nta_discount > 20:
                    st.warning(f"Trading at {nta_discount:.0f}% **premium** to NTA — requires strong DPU growth justification")
                st.info(f"Dividend Yield {bv_res['div_yield']:.2f}% — " + ("Attractive for REIT" if bv_res['div_yield'] >= 5 else "Below average REIT yield of 5%"))
                st.caption("Key REIT metrics: DPU (Distribution Per Unit), Occupancy Rate, WALE, Gearing Ratio, NTA premium/discount")

            elif "Technology" in my_sector:
                st.markdown("**Technology / Semiconductor Focus:**")
                st.caption("Key metrics: Revenue growth, EBIT margin, order book, capex intensity, USD/MYR exposure")

            elif "Plantation" in my_sector:
                st.markdown("**Plantation Focus:**")
                st.caption("Key metrics: CPO price realisation, FFB yield (tonnes/ha), planted area, cost of production, Indonesia CPO export levy impact")

            else:
                st.markdown(f"**{my_sector} sector.**")

            # Historical price chart
            try:
                hist = yf.Ticker(bv_res["ticker"]).history(period="1y", interval="1d", auto_adjust=True)
                if not hist.empty:
                    fig_bv = go.Figure()
                    fig_bv.add_trace(go.Scatter(x=hist.index, y=hist["Close"],
                                                name=bv_res["ticker"], line=dict(color="#40c4ff", width=2)))
                    c = hist["Close"]
                    if len(c) >= 50:
                        fig_bv.add_trace(go.Scatter(x=hist.index, y=c.rolling(50).mean(),
                                                    name="SMA50", line=dict(color="#f59e0b", width=1.2)))
                    if len(c) >= 200:
                        fig_bv.add_trace(go.Scatter(x=hist.index, y=c.rolling(200).mean(),
                                                    name="SMA200", line=dict(color="#ef4444", width=1.2)))
                    fig_bv.update_layout(
                        title=f"{bv_res['name']} — 1Y Price (MYR)",
                        template="plotly_dark", height=320,
                        paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                        xaxis_rangeslider_visible=False,
                        margin=dict(l=20, r=20, t=40, b=20),
                    )
                    st.plotly_chart(fig_bv, use_container_width=True, key="bv_chart")
            except Exception:
                pass
