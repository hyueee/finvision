"""FinVision UI — valuation_lab (split from app.py)."""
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
from ui.common import _df_to_excel_bytes, load_watchlist


def _valuation_lab_tab():
    from app.valuation.dcf import run_dcf
    from app.valuation.quality_scores import run_full_quality
    from app.valuation.screener import (
        screen_magic_formula, screen_graham, compute_canslim, screen_dividend,
        compute_graham_number, compute_magic_formula,
    )
    from app.valuation.comps import build_comps

    st.markdown("### 💰 Professional Valuation Lab")
    st.caption("DCF Intrinsic Value · Piotroski / Altman Z / Beneish M · Magic Formula · Graham Number · Peer Comps")

    vtabs = st.tabs(["📐 DCF Model", "🏆 Quality Scores", "🎯 Pro Screeners", "📊 Peer Comps"])

    # ── DCF Model ──────────────────────────────────────────────────────────────
    with vtabs[0]:
        st.subheader("📐 Discounted Cash Flow (DCF) Valuation")
        st.caption(
            "Two-stage model: high-growth phase → terminal value. "
            "WACC computed from live 10-year treasury rate + beta + equity risk premium (5.5%)."
        )

        with st.expander("📚 What is DCF? (Professional primer)", expanded=False):
            st.markdown("""
**DCF (Discounted Cash Flow)** is the foundational valuation method used by every investment bank,
private equity firm, and institutional investor.

**Core idea:** A company is worth the sum of all future cash flows it will generate, discounted back
to today's value. A dollar received in 10 years is worth less than a dollar today.

**Formula:**
`Intrinsic Value = Σ(FCF_t / (1+WACC)^t) + Terminal Value / (1+WACC)^n`

**Key inputs:**
| Input | What it is | How we compute it |
|---|---|---|
| **FCF** | Free Cash Flow = Operating CF - Capex | From Yahoo Finance cash flow statement |
| **WACC** | Weighted Average Cost of Capital | Beta × Equity Risk Premium + Risk-Free Rate |
| **Growth rate** | Expected FCF growth | Analyst estimates or historical CAGR |
| **Terminal growth** | Long-run GDP growth (default 2.5%) | Conservative floor |

**Margin of Safety** = Buffer below intrinsic value. Graham recommended 25-50%.
A stock at $100 intrinsic value bought at $75 (25% MoS) gives you room to be wrong.
            """)

        c1, c2, c3 = st.columns([2, 1, 1])
        with c1:
            dcf_ticker = st.text_input("Ticker", placeholder="AAPL, MSFT, 1155.KL", key="dcf_ticker").strip().upper()
        with c2:
            dcf_years  = st.slider("Projection years", 5, 15, 10, key="dcf_years")
        with c3:
            dcf_mos    = st.slider("Margin of Safety %", 0, 50, 25, key="dcf_mos")

        with st.expander("⚙️ Override assumptions (optional)"):
            oc1, oc2, oc3 = st.columns(3)
            dcf_custom_g    = oc1.number_input("Growth rate % (0 = auto)", 0.0, 40.0, 0.0, step=0.5, key="dcf_g")
            dcf_custom_wacc = oc2.number_input("WACC % (0 = auto)",        0.0, 30.0, 0.0, step=0.5, key="dcf_wacc")
            dcf_tg          = oc3.number_input("Terminal growth %", 1.0,  5.0, 2.5, step=0.1, key="dcf_tg")

        run_dcf_btn = st.button("▶ Run DCF Valuation", key="run_dcf", type="primary")
        if run_dcf_btn and dcf_ticker:
            with st.spinner(f"Running DCF for {dcf_ticker}..."):
                res = run_dcf(
                    dcf_ticker,
                    projection_years=dcf_years,
                    terminal_growth=dcf_tg / 100,
                    custom_growth_rate=dcf_custom_g if dcf_custom_g > 0 else None,
                    custom_wacc=dcf_custom_wacc if dcf_custom_wacc > 0 else None,
                    margin_of_safety_pct=dcf_mos,
                )
            st.session_state["_val_dcf_result"] = res

        res = st.session_state.get("_val_dcf_result")
        if not res:
            st.info("Enter a ticker and click **▶ Run DCF Valuation** to begin.")
            return

        if res.get("error"):
            st.error(res["error"])
            return

        # ── Results ────────────────────────────────────────────────────────────
        price = res["current_price"]
        iv    = res["intrinsic_value"]
        up    = res["upside_pct"]
        mos_px = res["margin_of_safety_price"]

        up_color = "#22c55e" if up > 0 else "#ef4444"

        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Current Price",    f"${price:.2f}")
        m2.metric("Intrinsic Value",  f"${iv:.2f}")
        m3.markdown(f"**Upside / Downside**<br>"
                    f"<span style='font-size:1.8em;font-weight:bold;color:{up_color}'>{up:+.1f}%</span>",
                    unsafe_allow_html=True)
        m4.metric("MoS Entry Price",  f"${mos_px:.2f}",
                  help=f"Buy at or below this price to have a {dcf_mos}% margin of safety")
        m5.metric("WACC Used",        f"{res['wacc']:.1%}")

        # Model assumptions
        a1, a2, a3, a4 = st.columns(4)
        a1.metric("Beta",              f"{res['beta']:.2f}")
        a2.metric("Risk-Free Rate",    f"{res['risk_free_rate']:.2%}")
        a3.metric("Growth Rate",       f"{res['growth_rate']:.1%}")
        a4.metric("Terminal Growth",   f"{res['terminal_growth']:.1%}")

        tv_pct = res["tv_pct_of_ev"]
        if tv_pct > 70:
            st.warning(f"⚠️ Terminal value is {tv_pct:.0f}% of enterprise value — model is highly sensitive to terminal growth assumption. Check sensitivity table.")
        else:
            st.info(f"Terminal value = {tv_pct:.0f}% of EV. Growth phase captures {100-tv_pct:.0f}%.")

        st.divider()

        col_proj, col_sens = st.columns(2)
        with col_proj:
            st.markdown("**Projected FCF Cash Flows**")
            proj_df = res["projection_df"]
            st.dataframe(proj_df, use_container_width=True, hide_index=True)

            fig_fcf = go.Figure(go.Bar(
                x=proj_df["Year"], y=proj_df["PV of FCF ($M)"],
                marker_color=["#22c55e" if p == "Growth" else "#f59e0b" for p in proj_df["Phase"]],
                name="PV of FCF",
            ))
            fig_fcf.update_layout(
                title="Present Value of Projected FCFs ($M)",
                template="plotly_dark", height=280,
                paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                margin=dict(l=20, r=20, t=40, b=20),
            )
            st.plotly_chart(fig_fcf, use_container_width=True, key="dcf_fcf_bar")

        with col_sens:
            st.markdown("**Sensitivity Analysis** — Intrinsic Value by WACC × Growth Rate")
            st.caption("Green cells = above current price. Red = below. Current assumptions highlighted.")
            sens_df = res["sensitivity_df"]

            # Color-code the sensitivity table
            def _color_sens(val):
                try:
                    num = float(str(val).replace("$", "").replace("neg.", "-999"))
                    return f"color: {'#22c55e' if num > price else '#ef4444'}"
                except Exception:
                    return ""

            st.dataframe(
                sens_df.style.applymap(_color_sens),
                use_container_width=True,
            )

        # Excel export
        xlsx = _df_to_excel_bytes({
            "DCF Projections": proj_df,
            "Sensitivity": sens_df.reset_index(),
        })
        if xlsx:
            st.download_button(
                "📥 Export to Excel", xlsx,
                f"{dcf_ticker}_DCF_Valuation.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="dcf_xl",
            )

    # ── Quality Scores ─────────────────────────────────────────────────────────
    with vtabs[1]:
        st.subheader("🏆 Accounting Quality & Risk Scores")
        st.caption("Piotroski F-Score · Altman Z-Score · Beneish M-Score (manipulation detector) · DuPont ROE decomposition")

        with st.expander("📚 What these scores measure", expanded=False):
            st.markdown("""
| Model | Created by | What it detects | Range |
|---|---|---|---|
| **Piotroski F-Score** | Joseph Piotroski (2000) | Accounting quality, financial strength | 0-9 (7+ = strong) |
| **Altman Z-Score** | Edward Altman (1968) | Bankruptcy probability | Z>2.99 safe; Z<1.81 distress |
| **Beneish M-Score** | Messod Beneish (1999) | Earnings manipulation | M>-1.78 = risk |
| **DuPont ROE** | E.I. du Pont (1920s) | What drives return on equity | Decomposed to 3 factors |

**Piotroski F-Score** is widely used by institutional investors to identify fundamentally improving companies.
A score of 7-9 historically produced 23% annual returns in Piotroski's original research.

**Altman Z-Score** was 72% accurate in predicting bankruptcies 2 years in advance.
Firms in the "grey zone" (1.81–2.99) are at elevated risk.

**Beneish M-Score** detected Enron's accounting fraud before the SEC did.
Used by forensic accountants and institutional short-sellers.
            """)

        qs_ticker = st.text_input("Ticker", placeholder="e.g. AAPL, NVDA, 1155.KL", key="qs_ticker").strip().upper()
        run_qs = st.button("▶ Analyse Quality", key="run_qs", type="primary")

        if run_qs and qs_ticker:
            with st.spinner(f"Running quality analysis for {qs_ticker}..."):
                qres = run_full_quality(qs_ticker)
            st.session_state["_val_quality_result"] = qres

        qres = st.session_state.get("_val_quality_result")
        if not qres:
            st.info("Enter a ticker above and click **▶ Analyse Quality**.")
        else:
            grade = qres["quality_grade"]
            grade_color = {"A": "#22c55e", "B": "#40c4ff", "C": "#f59e0b", "D": "#ef4444"}.get(grade, "#888")

            g1, g2, g3 = st.columns([1, 2, 3])
            g1.markdown(f"**Overall Quality Grade**<br>"
                        f"<span style='font-size:3em;font-weight:bold;color:{grade_color}'>{grade}</span>",
                        unsafe_allow_html=True)
            with g2:
                st.markdown(f"**{qres['company_name']}**")
                if qres["flags"]:
                    for f in qres["flags"]:
                        st.warning(f)
                else:
                    st.success("No critical quality flags detected.")
            with g3:
                p = qres["piotroski"]
                a = qres["altman"]
                b = qres["beneish"]
                st.metric("Piotroski F-Score", f"{p['f_score']}/9 — {p['grade']}")
                z = a.get("z_score")
                st.metric("Altman Z-Score", f"{z:.2f} — {a['zone']}" if z else f"N/A — {a['zone']}")
                m = b.get("m_score")
                st.metric("Beneish M-Score", f"{m:.2f} — {b['risk']}" if m else f"N/A — {b['risk']}")

            st.divider()

            pcol, zcol, bcol = st.columns(3)

            # Piotroski detail
            with pcol:
                st.markdown(f"#### Piotroski F-Score: **{p['f_score']}/9**")
                st.markdown(f"<span style='color:{p['color']};font-weight:bold'>{p['grade']}</span>",
                            unsafe_allow_html=True)
                for criterion, passed in p["scores"].items():
                    icon = "✅" if passed else "❌"
                    st.markdown(f"{icon} {criterion}")

            # Altman Z detail
            with zcol:
                st.markdown("#### Altman Z-Score")
                if z:
                    fig_z = go.Figure(go.Indicator(
                        mode="gauge+number",
                        value=min(z, 5.0),
                        title={"text": "Z-Score"},
                        gauge={
                            "axis": {"range": [0, 5]},
                            "bar": {"color": a["color"]},
                            "steps": [
                                {"range": [0, 1.81], "color": "#fee2e2"},
                                {"range": [1.81, 2.99], "color": "#fef9c3"},
                                {"range": [2.99, 5], "color": "#dcfce7"},
                            ],
                            "threshold": {"line": {"color": "white", "width": 2}, "value": z}
                        }
                    ))
                    fig_z.update_layout(height=200, template="plotly_dark", paper_bgcolor="#0f1117",
                                        margin=dict(l=10, r=10, t=40, b=10))
                    st.plotly_chart(fig_z, use_container_width=True, key="z_gauge")
                    st.markdown(f"**Zone:** {a['zone']}")
                    st.caption(a["note"])
                    for k, v in a.get("components", {}).items():
                        st.markdown(f"- {k}: `{v}`")
                else:
                    st.info(a["note"])

            # Beneish M detail
            with bcol:
                st.markdown("#### Beneish M-Score")
                if m:
                    st.markdown(f"**M = {m:.2f}**")
                    st.markdown(f"<span style='color:{b['color']};font-weight:bold'>{b['risk']}</span>",
                                unsafe_allow_html=True)
                    st.caption(b["note"])
                    st.markdown("**Component drivers:**")
                    for k, v in b.get("components", {}).items():
                        flag = "⚠️" if abs(v) > 1.2 else ""
                        st.markdown(f"{flag} {k}: `{v}`")
                else:
                    st.info(b["note"])

            # DuPont
            st.divider()
            st.markdown("#### DuPont ROE Decomposition")
            d = qres["dupont"]
            d1, d2, d3, d4, d5 = st.columns(5)
            d1.metric("Reported ROE",        f"{d['roe_reported']:.1f}%")
            d2.metric("Net Profit Margin",   f"{d['net_margin']:.1f}%")
            d3.metric("Asset Turnover",      f"{d['asset_turnover']:.2f}×")
            d4.metric("Equity Multiplier",   f"{d['equity_multiplier']:.2f}×")
            d5.metric("DuPont ROE Check",    f"{d['roe_dupont']:.1f}%")
            st.caption(f"**ROE Driver:** {d['driver']}")

    # ── Screeners ──────────────────────────────────────────────────────────────
    with vtabs[2]:
        st.subheader("🎯 Professional Investment Screeners")
        st.caption("Magic Formula · Graham Number · CANSLIM · Dividend Quality")

        sc_tabs = st.tabs(["🔮 Magic Formula", "📐 Graham Number", "📈 CANSLIM", "💰 Dividend Quality"])

        with sc_tabs[0]:
            st.markdown("#### Greenblatt's Magic Formula Screener")
            st.caption("Rank by Earnings Yield (EBIT/EV) + Return on Invested Capital (ROIC). High both = cheap quality business.")
            with st.expander("📚 What is Magic Formula investing?"):
                st.markdown("""
Joel Greenblatt's *The Little Book That Beats the Market* (2005) showed a simple two-factor model:

1. **Earnings Yield** = EBIT / Enterprise Value → measures **cheapness**
   - High EY = you get a lot of earnings per dollar of enterprise value
   - Opposite of EV/EBIT multiple — high EY means low multiple

2. **Return on Invested Capital (ROIC)** = EBIT / (Net Working Capital + Fixed Assets) → measures **quality**
   - High ROIC = company generates high returns on the capital it deploys
   - Means the business has a **competitive moat**

**The strategy:** Rank all stocks by EY (separately) and ROIC (separately).
Add both ranks. Lowest combined rank = best Magic Formula stock.

Historically produced ~30% annual returns in backtests (1988–2004). Real-world results are lower but still significant.
                """)

            mf_c1, mf_c2 = st.columns([3, 1])
            with mf_c1:
                mf_tickers_input = st.text_input(
                    "Tickers to screen (comma-sep, or leave blank for swing scan universe)",
                    key="mf_tickers",
                    placeholder="AAPL,MSFT,NVDA,GOOG — or leave blank",
                )
            with mf_c2:
                st.markdown("<br>", unsafe_allow_html=True)
                run_mf = st.button("▶ Screen", key="run_mf", type="primary", use_container_width=True)

            if run_mf:
                if mf_tickers_input.strip():
                    mf_syms = [t.strip().upper() for t in mf_tickers_input.split(",") if t.strip()]
                else:
                    wl = load_watchlist()
                    from app.shared.universe import get_universe
                    mf_syms = wl if wl else [s for s in get_universe("swing") if not s.endswith(".KL")]

                mf_prog = st.progress(0)
                def mf_cb(i, n, sym): mf_prog.progress(int(i/n*100))
                with st.spinner(f"Screening {len(mf_syms)} stocks..."):
                    mf_df = screen_magic_formula(mf_syms, progress_cb=mf_cb)
                mf_prog.progress(100)
                st.session_state["_val_mf_result"] = mf_df

            mf_df = st.session_state.get("_val_mf_result")
            if mf_df is not None and not mf_df.empty:
                st.metric("Stocks Ranked", len(mf_df))
                show_cols = [c for c in ["mf_rank","ticker","company_name","sector","current_price",
                                          "earnings_yield","roic","pe","ev_ebitda","ebit_m","ev_m"] if c in mf_df.columns]
                st.dataframe(mf_df[show_cols].reset_index(drop=True), use_container_width=True, hide_index=True)

                # Top 10 visual
                top10 = mf_df.head(10)
                fig_mf = go.Figure()
                fig_mf.add_trace(go.Bar(x=top10["ticker"], y=top10["earnings_yield"], name="Earnings Yield %",
                                        marker_color="#22c55e", yaxis="y"))
                fig_mf.add_trace(go.Scatter(x=top10["ticker"], y=top10["roic"], name="ROIC %",
                                            line=dict(color="#f59e0b", width=2), mode="lines+markers", yaxis="y2"))
                fig_mf.update_layout(
                    title="Top 10 Magic Formula — Earnings Yield vs ROIC",
                    yaxis=dict(title="Earnings Yield %", side="left"),
                    yaxis2=dict(title="ROIC %", overlaying="y", side="right"),
                    template="plotly_dark", height=320,
                    paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                    margin=dict(l=20, r=20, t=40, b=40),
                )
                st.plotly_chart(fig_mf, use_container_width=True, key="mf_chart")

                xlsx = _df_to_excel_bytes({"Magic Formula": mf_df[show_cols]})
                if xlsx:
                    st.download_button("📥 Export Excel", xlsx, "magic_formula_screen.xlsx",
                                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                       key="mf_xl")
            elif mf_df is not None:
                st.info("No stocks passed the Magic Formula screen criteria.")
            else:
                st.info("Click **▶ Screen** to rank stocks by Magic Formula.")

        with sc_tabs[1]:
            st.markdown("#### Benjamin Graham Number Screener")
            st.caption("Graham Number = √(22.5 × EPS × Book Value per Share). Stocks below Graham Number may be undervalued.")

            gn_c1, gn_c2 = st.columns([3, 1])
            with gn_c1:
                gn_input = st.text_input("Tickers (comma-sep, or blank for universe)",
                                         key="gn_tickers", placeholder="JNJ,BAC,INTC — or leave blank")
            with gn_c2:
                st.markdown("<br>", unsafe_allow_html=True)
                run_gn = st.button("▶ Screen", key="run_gn", type="primary", use_container_width=True)

            if run_gn:
                if gn_input.strip():
                    gn_syms = [t.strip().upper() for t in gn_input.split(",") if t.strip()]
                else:
                    wl = load_watchlist()
                    from app.shared.universe import get_universe
                    gn_syms = wl if wl else [s for s in get_universe("longterm") if not s.endswith(".KL")]

                gn_prog = st.progress(0)
                def gn_cb(i, n, sym): gn_prog.progress(int(i/n*100))
                with st.spinner(f"Computing Graham Numbers for {len(gn_syms)} stocks..."):
                    gn_df = screen_graham(gn_syms, progress_cb=gn_cb)
                gn_prog.progress(100)
                st.session_state["_val_graham_result"] = gn_df

            gn_df = st.session_state.get("_val_graham_result")
            if gn_df is not None and not gn_df.empty:
                undervalued = gn_df[gn_df["margin_of_safety_pct"] > 0] if "margin_of_safety_pct" in gn_df.columns else pd.DataFrame()
                st.metric("Undervalued Stocks Found", len(undervalued))
                show_g = [c for c in ["ticker","company_name","sector","current_price",
                                       "graham_number","margin_of_safety_pct","eps","bvps","pe","pb","verdict"] if c in gn_df.columns]
                for _, row in gn_df.head(30).iterrows():
                    mos = row.get("margin_of_safety_pct", 0)
                    color = row.get("verdict_color", "#888")
                    with st.expander(
                        f"**{row['ticker']}** — Graham: ${row.get('graham_number','N/A')} | Current: ${row.get('current_price','N/A')} | MoS: {mos:+.0f}%",
                        expanded=(mos > 20)
                    ):
                        gc1, gc2, gc3, gc4 = st.columns(4)
                        gc1.metric("Current Price",  f"${row.get('current_price',0):.2f}")
                        gc2.metric("Graham Number",  f"${row.get('graham_number',0):.2f}" if row.get("graham_number") else "N/A")
                        gc3.metric("EPS",            f"${row.get('eps',0):.2f}")
                        gc4.metric("Book Value/Sh",  f"${row.get('bvps',0):.2f}")
                        st.markdown(f"<span style='color:{color};font-weight:bold'>{row.get('verdict','')}</span>",
                                    unsafe_allow_html=True)
                        st.caption(f"P/E: {row.get('pe','N/A')} | P/B: {row.get('pb','N/A')} | Sector: {row.get('sector','')}")

                xlsx = _df_to_excel_bytes({"Graham Screen": gn_df[show_g]})
                if xlsx:
                    st.download_button("📥 Export Excel", xlsx, "graham_screen.xlsx",
                                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                       key="gn_xl")
            elif gn_df is not None:
                st.info("No qualifying stocks found.")
            else:
                st.info("Click **▶ Screen** to compute Graham Numbers.")

        with sc_tabs[2]:
            st.markdown("#### CANSLIM Criteria Checker (O'Neil)")
            st.caption("7-criteria growth stock system. 5+ criteria = Strong CANSLIM candidate.")
            with st.expander("📚 CANSLIM explained"):
                st.markdown("""
William O'Neil's CANSLIM system identified the best-performing growth stocks before their big moves:

| Letter | Criteria | What to look for |
|---|---|---|
| **C** | Current quarterly EPS | >25% growth YoY |
| **A** | Annual earnings growth | >25% over 3 years |
| **N** | New product/highs | Within 15% of 52-week high |
| **S** | Supply/demand | Volume surge — institutions buying |
| **L** | Leader in industry | Top RS rank in sector |
| **I** | Institutional support | >30% institutional ownership |
| **M** | Market direction | Stock above 50-day SMA |

CANSLIM works best in bull markets. In bear markets, fewer stocks will score well — that itself is a market signal.
                """)

            cl_ticker = st.text_input("Single ticker for CANSLIM check", placeholder="NVDA, AAPL", key="cl_ticker").strip().upper()
            run_cl = st.button("▶ Check CANSLIM", key="run_cl", type="primary")

            if run_cl and cl_ticker:
                with st.spinner(f"Running CANSLIM check for {cl_ticker}..."):
                    cl_res = compute_canslim(cl_ticker)
                st.session_state["_val_canslim_result"] = cl_res

            cl_res = st.session_state.get("_val_canslim_result")
            if cl_res and not cl_res.get("error"):
                score = cl_res["canslim_score"]
                color = cl_res["color"]
                st.markdown(
                    f"**{cl_res.get('company_name', cl_ticker)}** — "
                    f"<span style='color:{color};font-weight:bold;font-size:1.2em'>{cl_res['grade']}</span> "
                    f"({score}/{cl_res['canslim_max']} criteria met)",
                    unsafe_allow_html=True,
                )
                for c in cl_res["checks"]:
                    icon = "✅" if c["pass"] else "❌"
                    st.markdown(
                        f"{icon} **{c['label']}** — {c['value']} _(target: {c['target']})_"
                    )
            elif cl_res and cl_res.get("error"):
                st.error(cl_res["error"])
            else:
                st.info("Enter a ticker and click **▶ Check CANSLIM**.")

        with sc_tabs[3]:
            st.markdown("#### Dividend Quality Screener")
            st.caption("Score dividend sustainability: yield, payout ratio, FCF coverage, revenue growth.")

            dv_c1, dv_c2, dv_c3 = st.columns([3, 1, 1])
            with dv_c1:
                dv_input = st.text_input("Tickers (blank = universe)", key="dv_tickers",
                                          placeholder="JNJ,KO,PEP,O — or leave blank")
            with dv_c2:
                dv_min_yield = st.number_input("Min yield %", 0.5, 15.0, 2.0, step=0.5, key="dv_yield")
            with dv_c3:
                st.markdown("<br>", unsafe_allow_html=True)
                run_dv = st.button("▶ Screen", key="run_dv", type="primary", use_container_width=True)

            if run_dv:
                if dv_input.strip():
                    dv_syms = [t.strip().upper() for t in dv_input.split(",") if t.strip()]
                else:
                    wl = load_watchlist()
                    from app.shared.universe import get_universe
                    dv_syms = wl if wl else [s for s in get_universe("longterm") if not s.endswith(".KL")]

                dv_prog = st.progress(0)
                def dv_cb(i, n, sym): dv_prog.progress(int(i/n*100))
                with st.spinner(f"Screening {len(dv_syms)} stocks..."):
                    dv_df = screen_dividend(dv_syms, min_yield=dv_min_yield, progress_cb=dv_cb)
                dv_prog.progress(100)
                st.session_state["_val_dv_result"] = dv_df

            dv_df = st.session_state.get("_val_dv_result")
            if dv_df is not None and not dv_df.empty:
                st.metric("Qualifying Dividend Stocks", len(dv_df))
                show_dv = [c for c in ["ticker","company_name","sector","current_price",
                                        "dividend_yield_pct","annual_dps","payout_ratio_pct",
                                        "fcf_coverage","revenue_growth_pct",
                                        "sustainability_score","grade"] if c in dv_df.columns]
                st.dataframe(dv_df[show_dv].reset_index(drop=True), use_container_width=True, hide_index=True)

                if "dividend_yield_pct" in dv_df.columns and "ticker" in dv_df.columns:
                    fig_dv = px.bar(
                        dv_df.head(20),
                        x="ticker", y="dividend_yield_pct",
                        color="grade" if "grade" in dv_df.columns else None,
                        title="Dividend Yield — Top 20",
                        color_discrete_map={"A": "#22c55e", "B": "#40c4ff", "C": "#f59e0b", "D": "#ef4444"},
                    )
                    fig_dv.update_layout(template="plotly_dark", height=280, paper_bgcolor="#0f1117",
                                         plot_bgcolor="#161b27", margin=dict(l=20, r=20, t=40, b=40))
                    st.plotly_chart(fig_dv, use_container_width=True, key="dv_bar")

                xlsx = _df_to_excel_bytes({"Dividend Screen": dv_df[show_dv]})
                if xlsx:
                    st.download_button("📥 Export Excel", xlsx, "dividend_screen.xlsx",
                                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                       key="dv_xl")
            elif dv_df is not None:
                st.info("No stocks met the minimum dividend yield threshold.")
            else:
                st.info("Click **▶ Screen** to run the dividend quality screen.")

    # ── Peer Comps ─────────────────────────────────────────────────────────────
    with vtabs[3]:
        st.subheader("📊 Comparable Company Analysis (Trading Comps)")
        st.caption(
            "Build a peer multiples table and derive implied valuation. "
            "Median peer P/E, EV/EBITDA, P/S, and P/B applied to company metrics → implied price range."
        )
        with st.expander("📚 How comps analysis works"):
            st.markdown("""
Trading comps is how investment banks and hedge funds value companies.

**Steps:**
1. Select a peer group (similar sector, size, business model)
2. Compute trading multiples for every peer: P/E, EV/EBITDA, EV/Revenue, P/B, P/S
3. Take the peer **median** for each multiple
4. Apply median multiple to the target company's own metrics (EPS, EBITDA, Revenue, Book Value)
5. Average implied prices = consensus valuation from the peer group

**Premium/Discount:** If the target trades at a 20% premium to peers on P/E — is it justified by
higher growth? Better margins? A durable moat? This is where professional judgment comes in.

**Limitations:** Comps only work if the peer group is truly comparable. A fast-growing SaaS company
should not be valued against a stagnant legacy software vendor.
            """)

        cp_ticker = st.text_input("Ticker for comps analysis", placeholder="AAPL, MSFT, 1155.KL",
                                   key="cp_ticker").strip().upper()
        run_cp = st.button("▶ Run Comps Analysis", key="run_cp", type="primary")

        if run_cp and cp_ticker:
            with st.spinner(f"Fetching peer data for {cp_ticker}..."):
                cp_res = build_comps(cp_ticker)
            st.session_state["_val_comps_result"] = cp_res

        cp_res = st.session_state.get("_val_comps_result")
        if not cp_res:
            st.info("Enter a ticker above and click **▶ Run Comps Analysis**.")
        elif cp_res.get("error"):
            st.error(cp_res["error"])
        else:
            price = cp_res["current_price"]
            avg_iv = cp_res.get("avg_implied_price")
            avg_up = cp_res.get("avg_upside_pct")

            cm1, cm2, cm3, cm4 = st.columns(4)
            cm1.metric("Current Price",   f"${price:.2f}")
            if avg_iv:
                up_color = "#22c55e" if avg_up and avg_up > 0 else "#ef4444"
                cm2.metric("Avg Implied Price", f"${avg_iv:.2f}")
                cm3.markdown(f"**Implied Upside**<br>"
                             f"<span style='color:{up_color};font-size:1.5em;font-weight:bold'>{avg_up:+.1f}%</span>",
                             unsafe_allow_html=True)
            cm4.metric("Peer Count", cp_res["peer_count"])

            # Implied prices by method
            imp = cp_res.get("implied_prices", {})
            if imp:
                st.markdown("**Implied Price Range by Multiple Method:**")
                imp_cols = st.columns(len(imp))
                for col, (method, iv) in zip(imp_cols, imp.items()):
                    diff = (iv / price - 1) * 100 if price > 0 else 0
                    c = "#22c55e" if diff > 0 else "#ef4444"
                    col.markdown(
                        f"<div style='background:#1e1e2e;border-radius:8px;padding:10px;text-align:center'>"
                        f"<div style='color:#888;font-size:11px'>{method}</div>"
                        f"<div style='font-size:18px;font-weight:bold;color:white'>${iv:.2f}</div>"
                        f"<div style='color:{c};font-size:12px'>{diff:+.0f}%</div>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )

            st.divider()
            # Premium/discount vs peers
            pd_data = cp_res.get("premium_discount", {})
            if pd_data:
                st.markdown("**Premium / Discount to Peer Medians:**")
                pd_cols = st.columns(len(pd_data))
                for col, (metric, pct) in zip(pd_cols, pd_data.items()):
                    c = "#ef4444" if pct > 20 else "#f59e0b" if pct > 0 else "#22c55e"
                    label = f"{pct:+.0f}% {'premium' if pct > 0 else 'discount'}"
                    col.markdown(
                        f"<div style='background:#1e1e2e;border-radius:8px;padding:8px;text-align:center'>"
                        f"<div style='color:#888;font-size:11px'>{metric}</div>"
                        f"<div style='color:{c};font-weight:bold'>{label}</div>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )

            # Full multiples table
            st.divider()
            st.markdown("**Full Peer Multiples Table:**")
            all_df = cp_res.get("all_df", pd.DataFrame())
            if not all_df.empty:
                # Highlight target row
                target_mask = all_df["ticker"] == cp_ticker

                def _hl(row):
                    if row.name in all_df[target_mask].index:
                        return ["background-color: #1e3a5f"] * len(row)
                    return [""] * len(row)

                display_df = all_df.drop(columns=["sector"], errors="ignore")
                st.dataframe(display_df.style.apply(_hl, axis=1),
                             use_container_width=True, hide_index=True)

                # Peer medians row
                peer_med = cp_res.get("peer_medians", {})
                if peer_med:
                    med_str = "  |  ".join(f"**{k}:** {v}" for k, v in peer_med.items())
                    st.caption(f"Peer medians — {med_str}")

                xlsx = _df_to_excel_bytes({"Comps Table": display_df})
                if xlsx:
                    st.download_button("📥 Export Excel", xlsx, f"{cp_ticker}_comps.xlsx",
                                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                       key="cp_xl")
