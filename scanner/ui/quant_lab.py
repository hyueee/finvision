"""FinVision UI — quant_lab (split from app.py)."""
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


def _quant_lab_tab():
    """Quant Lab — eight quantitative research and diagnostic tools."""
    from app.quant.factor_engine  import compute_factor_scores
    from app.quant.regime         import detect_regime, REGIME_COLORS
    from app.quant.kelly          import compute_kelly, dollar_size
    from app.quant.walkforward    import run_walkforward, STRATEGIES
    from app.quant.pairs          import scan_pairs
    from app.quant.ml_classifier  import train_and_predict
    from app.quant.pead           import scan_pead
    from app.quant.squeeze        import scan_squeeze

    st.markdown("### 🧮 Quant Lab")
    st.caption("Quantitative analysis tools used by professional traders and hedge funds — now accessible to you")

    # ── Beginner's Guide ─────────────────────────────────────────────────────
    with st.expander("🎓 New here? Start with this — What is Quant Lab and how do you use it?", expanded=False):
        st.markdown("""
## What is Quantitative Trading?

Most traders pick stocks by gut feeling: *"This chart looks good"* or *"I heard this stock is hot."*
**Quantitative trading** replaces gut feeling with math. Instead of guessing, you ask:

> *"Based on 1,000 historical examples, when signal X fires, did the stock go up within 5 days — and by how much?"*

Quant Lab provides eight systematic research tools. The simplified implementations are educational and diagnostic, not substitutes for institutional data, execution, or risk systems.

---

## The 8 Tools — in plain English

| Tool | Analogy | What question it answers |
|---|---|---|
| 🏆 **Factor Ranking** | School report card | Which stocks score best across 5 important dimensions simultaneously? |
| 🌡️ **Market Regime** | Weather forecast | Is the market currently a bull market, bear market, or choppy? What strategy fits today? |
| 📊 **Rolling Signal Validation** | Test drive before buying | Did a fixed rule add historical return versus unconditional periods? |
| 🔗 **Pairs Trading** | Twin stocks | Two historically connected stocks diverged — can I profit when they reconnect? |
| 🤖 **ML Classifier** | Pattern-ranking model | Which stocks receive the strongest uncalibrated classifier score for a future gain? |
| 🎯 **Kelly Sizing** | Bet size calculator | Given my win rate and average gain, how much of my capital should I risk per trade? |
| 📈 **PEAD Drift** | Earnings momentum | After a company beats earnings estimates, how much does the stock keep rising? |
| 💥 **Squeeze Model** | Short seller trap | Which stocks have too many traders betting against them — setting up a violent move up? |

---

## Recommended Order for Beginners

**Step 1: Check Market Regime first** (🌡️) — always know if you're in a bull or bear market before anything else.

**Step 2: Run Factor Ranking** (🏆) — get a ranked list of the best-looking stocks right now.

**Step 3: Rolling Signal Validation** (📊) — inspect sample size and confidence intervals before relying on a signal.

**Step 4: Kelly Sizing** (🎯) — once you have a strategy, calculate exactly how much to risk per trade.

**Step 5: PEAD + Squeeze** (📈💥) — use these to find specific short-term opportunities.

---

## Key Numbers to Understand

| Number | What it is | Good value | Bad value |
|---|---|---|---|
| **Win Rate** | % of trades that made money | Above 55% | Below 50% |
| **Sharpe Ratio** | Return per unit of risk taken | Above 0.5 | Below 0 |
| **Max Drawdown** | Worst loss from peak | Less than -20% | Below -40% |
| **Factor Score** | Overall stock grade (0-100) | Above 70 | Below 40 |
| **AUC-ROC** | ML model accuracy | Above 0.60 | Below 0.53 |
| **Kelly %** | Optimal bet size | Half-Kelly (÷2) | Never use Full Kelly |

> **Remember:** These tools find opportunities. They don't guarantee profits. Always use a stop loss.
        """)

    # ── Quick stats bar ───────────────────────────────────────────────────────
    q1, q2, q3, q4 = st.columns(4)
    q1.markdown("**🏆 Factor**<br><small style='color:#888'>Multi-dimensional stock ranking</small>", unsafe_allow_html=True)
    q2.markdown("**🌡️ Regime**<br><small style='color:#888'>Market environment check</small>", unsafe_allow_html=True)
    q3.markdown("**📊 Backtest**<br><small style='color:#888'>Signal validation</small>", unsafe_allow_html=True)
    q4.markdown("**🎯 Kelly**<br><small style='color:#888'>Position sizing math</small>", unsafe_allow_html=True)

    st.divider()

    ql = st.tabs([
        "🏆 Factor Ranking",
        "🌡️ Market Regime",
        "📊 Signal Validation",
        "🔗 Pairs Trading",
        "🤖 ML Classifier",
        "🎯 Kelly Sizing",
        "📈 PEAD Drift",
        "💥 Squeeze Model",
    ])

    # ── 1. Factor Ranking ─────────────────────────────────────────────────────
    with ql[0]:
        st.markdown("#### 🏆 Multi-Factor Ranking Engine")
        st.caption("Composite of Momentum (25%) + Quality (20%) + Value (20%) + Technical (20%) + Volume (15%)")

        with st.expander("📚 What is Factor Ranking? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it like a school report card for stocks

Just like a student gets graded in English, Math, Science, History, and Sports — a stock is graded on 5 factors:

| Grade | Factor | What it measures | Analogy |
|---|---|---|---|
| 📈 | **Momentum** | Is the stock already trending up? | The student who's been improving all semester |
| 💎 | **Quality** | Is the company financially strong? | The student with good study habits |
| 💰 | **Value** | Is the stock cheap vs what you get? | Getting a good price for what you buy |
| 📊 | **Technical** | What do the charts and signals say? | Current exam performance |
| 📦 | **Volume** | Are buyers showing up actively? | How many people are paying attention |

**The Factor Score (0-100)** combines all five into one grade:
- **80-100** → Excellent — all dimensions aligned. Strong candidate.
- **60-79** → Good — most dimensions positive. Worth researching.
- **40-59** → Average — some good, some weak. Be selective.
- **Below 40** → Poor — multiple red flags. Avoid for now.

**Why this matters:** Any single signal can be noise. But when a stock scores high across ALL 5 dimensions simultaneously, that's a much more reliable signal than one indicator alone.

**Sector note:** Weights automatically adjust per sector. Utilities are ranked more on value and dividend yield. Tech stocks are ranked more on momentum and technical signals. A utility scoring 75 and a tech stock scoring 75 are both excellent — for their own sector.

**How to use it:**
1. Run the Swing Scanner or Long-Term Scanner first
2. Come back here and click **Compute Factors**
3. Focus on stocks with **Factor Score ≥ 70 AND Sector Factor Rank ≥ 70**
4. The second rank tells you if the stock is strong even within its own sector (not just overall)
            """)

        col_src, col_run = st.columns([3, 1])
        with col_src:
            factor_source = st.selectbox("Data source",
                ["Swing scan results (run Swing scan first)",
                 "Long-Term scan results (run Long-Term scan first)"],
                key="factor_src")
        with col_run:
            st.markdown("<br>", unsafe_allow_html=True)
            run_factor = st.button("▶ Compute Factors", key="run_factor", type="primary", use_container_width=True)

        if run_factor:
            base_df = st.session_state.get("df_swing" if "Swing" in factor_source else "df_longterm", pd.DataFrame())
            if base_df is None or base_df.empty:
                st.warning("Run the scanner first, then come back here.")
            else:
                with st.spinner("Computing factor scores..."):
                    result_df = compute_factor_scores(base_df)
                st.session_state["_factor_result"] = result_df

        factor_df = st.session_state.get("_factor_result")
        if factor_df is not None and not factor_df.empty:
            display_cols = [c for c in ["symbol", "sector_label", "factor_score", "factor_rank", "sector_factor_rank",
                                         "f_momentum", "f_quality", "f_value", "f_technical", "f_volume",
                                         "total_score", "rs_rank", "sector_rs_rank"] if c in factor_df.columns]
            st.markdown(f"**{len(factor_df)} stocks ranked by composite factor score**")

            # Top 10 visual cards
            top10 = factor_df.head(10)
            cols = st.columns(5)
            for idx, (_, row) in enumerate(top10.head(10).iterrows()):
                c = cols[idx % 5]
                score = row.get("factor_score", 0)
                color = "#22c55e" if score >= 70 else "#40c4ff" if score >= 50 else "#f59e0b"
                c.markdown(
                    f"<div style='background:#1e1e2e;border-radius:8px;padding:10px;text-align:center'>"
                    f"<div style='font-weight:bold;color:white'>{row.get('symbol','?')}</div>"
                    f"<div style='font-size:22px;font-weight:bold;color:{color}'>{score:.0f}</div>"
                    f"<div style='color:#888;font-size:11px'>Rank #{row.get('factor_rank','?')}</div>"
                    f"</div>", unsafe_allow_html=True
                )

            st.divider()

            # Factor breakdown chart
            if "f_momentum" in factor_df.columns:
                top20 = factor_df.head(20)
                factor_fig = go.Figure()
                for factor, color in [("f_momentum","#3b82f6"), ("f_quality","#22c55e"),
                                       ("f_value","#f59e0b"), ("f_technical","#a78bfa"), ("f_volume","#ef4444")]:
                    if factor in top20.columns:
                        factor_fig.add_trace(go.Bar(
                            name=factor.replace("f_","").title(),
                            x=top20.get("symbol", top20.index),
                            y=top20[factor],
                            marker_color=color,
                        ))
                factor_fig.update_layout(
                    barmode="stack", template="plotly_dark", height=350,
                    margin=dict(l=20, r=20, t=30, b=60),
                    paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                    font=dict(color="#ccc", size=11),
                    legend=dict(orientation="h", y=1.02),
                    title="Factor Score Breakdown — Top 20",
                )
                factor_fig.update_xaxes(tickangle=-45)
                st.plotly_chart(factor_fig, use_container_width=True)

            st.dataframe(factor_df[display_cols].reset_index(drop=True), use_container_width=True)

            # Export
            csv = factor_df[display_cols].to_csv(index=False).encode("utf-8")
            st.download_button("📥 Download Factor Rankings", csv, "factor_rankings.csv", "text/csv")
        else:
            st.info("Run a scanner (Swing or Long-Term) first, then click **▶ Compute Factors**.")

        with st.expander("ℹ What is Factor Investing?"):
            st.markdown("""
**Factor investing** is the institutional approach to stock selection: instead of picking stocks by gut, you score every stock on multiple independent dimensions simultaneously.

| Factor | Weight | What it measures |
|---|---|---|
| **Momentum** | 25% | RS rank + 20d/60d/1yr returns — is the stock already outperforming? |
| **Quality** | 20% | ROE, profit margin, Piotroski health score, ROIC — is the business excellent? |
| **Value** | 20% | P/E, P/B, P/S inversion — is it cheap relative to what you get? |
| **Technical** | 20% | SMA50/SMA200 position, 20-day return, and balanced RSI — independent price evidence |
| **Volume** | 15% | Volume ratio + OBV trend — is smart money active? |

The **Factor Score** combines all five. The **Factor Rank** shows percentile position (99 = top stock in universe).

**Why this matters:** Academic research (Fama & French 1992, Carhart 1997) shows that stocks scoring well on multiple factors simultaneously outperform over time. No single factor works all the time, but combining them reduces noise.
            """)

    # ── 2. Market Regime ──────────────────────────────────────────────────────
    with ql[1]:
        st.markdown("#### 🌡️ Market Regime Detection")
        st.caption("SPY trend + VIX + breadth → BULL / CHOPPY / BEAR / CRISIS")

        with st.expander("📚 What is Market Regime? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it as the weather forecast for the stock market

You wouldn't go surfing in a storm or wear a raincoat on a sunny day. The same logic applies to trading — different strategies work in different market conditions.

**The 4 Regimes:**

| Regime | Weather analogy | What's happening | What to do |
|---|---|---|---|
| 🐂 **BULL** | Sunny day | Most stocks are rising. Market above key averages. VIX low. | Full speed. Use Breakout and Momentum strategies. Buy dips. |
| 🌤️ **CHOPPY** | Cloudy with patches | Mixed signals. Some sectors up, some down. No clear direction. | Slow down. Reduce position sizes. Use Pairs Trading and Bounce setups. |
| 🐻 **BEAR** | Rainy season | Most stocks falling. Market below moving averages. | Stop buying. Hold only the strongest stocks. Use tight stops. Cash is a valid position. |
| ⛈️ **CRISIS** | Storm | VIX above 35. Panic selling. Everything falling together. | Raise 70-80% cash immediately. Stop all strategies. Wait for storm to pass. |

**The 3 Signals we watch:**
- **SPY trend** — Is the S&P 500 above its 50-day and 200-day averages? If yes, the market is in an uptrend.
- **VIX** — The "fear index." Below 15 = calm. Above 25 = worried. Above 35 = panic.
- **Breadth** — What % of all stocks are above their 50-day average? Above 60% = healthy. Below 40% = dangerous.

**Why check regime FIRST before every session:**
Imagine you have a great swing trade signal (score 85, Stage 2, all MAs aligned). In a BULL market, that's a great entry. In a BEAR market, that same signal fails because the tide is going out — even strong boats go down.

**Check regime every morning. Match your strategy to the weather.**
            """)

        run_regime = st.button("▶ Detect Current Regime", key="run_regime", type="primary")
        if run_regime:
            breadth_data = st.session_state.get("_breadth_data")
            breadth_pct  = breadth_data.get("pct_above_50") if breadth_data else None
            with st.spinner("Fetching market data..."):
                regime = detect_regime(breadth_pct)
            st.session_state["_regime_result"] = regime

        regime = st.session_state.get("_regime_result")
        if not regime:
            st.info("Click **▶ Detect Current Regime** to classify the current market environment.")
        else:
            r = regime["regime"]
            color = regime["color"]
            st.markdown(
                f"<div style='padding:20px;border-radius:12px;border:2px solid {color};background:#1e1e2e;margin:10px 0'>"
                f"<div style='font-size:28px;font-weight:bold;color:{color}'>{r}</div>"
                f"<div style='color:#ccc;margin-top:8px'>{regime['summary']}</div>"
                f"</div>", unsafe_allow_html=True
            )

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("SPY Price",   f"${regime.get('spy_last',0):.2f}")
            c2.metric("VIX",         f"{regime.get('vix',0):.1f}",
                      "High fear" if regime.get("vix",0) > 25 else "Low fear")
            c3.metric("Breadth",     f"{regime.get('breadth_pct',0):.0f}%")
            c4.metric("SPY 20D",     f"{regime.get('spy_20d_pct',0):+.1f}%")

            st.markdown(f"**📋 Action Guide:** {regime['advice']}")
            st.divider()

            # Strategy weight adjustments
            sw = regime.get("strategy_weights", {})
            if sw:
                st.markdown("**Regime-Adjusted Strategy Weights:**")
                for strat, mult in sw.items():
                    bar_color = "#22c55e" if mult >= 1.0 else "#ef4444"
                    st.markdown(
                        f"<div style='display:flex;align-items:center;gap:12px;margin:4px 0'>"
                        f"<span style='width:140px;color:#ccc'>{strat.replace('_',' ').title()}</span>"
                        f"<div style='background:#2a2a2a;border-radius:4px;height:16px;width:200px'>"
                        f"<div style='background:{bar_color};height:100%;width:{min(100,mult*50):.0f}%;border-radius:4px'></div></div>"
                        f"<span style='color:{bar_color}'>{mult}×</span>"
                        f"</div>", unsafe_allow_html=True
                    )

            # History timeline
            history = regime.get("history", [])
            if history:
                st.markdown("**Last 60 days — Regime History (weekly samples):**")
                hist_colors = [REGIME_COLORS.get(h, "#888") for h in history]
                hist_fig = go.Figure(go.Bar(
                    x=list(range(len(history))),
                    y=[1] * len(history),
                    marker_color=hist_colors,
                    text=history,
                    textposition="inside",
                    textfont=dict(color="white", size=9),
                ))
                hist_fig.update_layout(
                    template="plotly_dark", height=100, showlegend=False,
                    margin=dict(l=10, r=10, t=10, b=10),
                    paper_bgcolor="#0f1117", plot_bgcolor="#0f1117",
                    xaxis=dict(showticklabels=False),
                    yaxis=dict(showticklabels=False, showgrid=False),
                )
                st.plotly_chart(hist_fig, use_container_width=True)

    # ── 3. Rolling Signal Validation ──────────────────────────────────────────
    with ql[2]:
        st.markdown("#### 📊 Rolling Signal Validation")
        st.caption("Rolling historical validation of fixed rules using past-only indicator warm-up")

        with st.expander("📚 What is rolling signal validation? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it as a test drive before buying a car

You wouldn't buy a car without driving it first. Similarly, you shouldn't trade a strategy without testing it on real historical data first.

**The problem with regular backtesting:**
If you test a strategy on 10 years of data and it shows 80% win rate, that sounds great. But there's a hidden problem — the strategy may have been *designed* to fit those 10 years. It's like memorising the answers to a test. On the real exam (live trading), it fails.

**Rolling validation improves this by respecting time order:**
1. Take 2 years of historical data
2. Divide it into non-overlapping evaluation windows
3. Warm each indicator only with bars that occurred before that window
4. Skip overlapping positions in the same stock and compare signal returns with unconditional returns

The rules are fixed rather than trained, so this is validation—not model optimization or proof of causality.

---

**Understanding the results:**

| Metric | Plain English | Good | Bad |
|---|---|---|---|
| **Win Rate** | Out of every 100 trades, how many made money? | Above 55% | Below 50% = coin flip |
| **Avg Return** | On average, how much did each trade make/lose? | Positive | Negative |
| **Sharpe Ratio** | Return per unit of risk. Like miles per gallon for a strategy. | Above 0.5 | Below 0 |
| **Max Drawdown** | Worst losing streak from peak. "How much pain before recovery?" | Better than -20% | Worse than -40% |
| **Profit Factor** | For every $1 lost, how much was made? | Above 1.5 | Below 1.0 = losing strategy |

**The key insight: sector breakdown**
After results load, check the **By Sector** table. A strategy with:
- Tech win rate: 65% but Utility win rate: 42%

→ means you should ONLY use this strategy on tech stocks, not utilities.

**How to use:**
1. Pick a strategy (start with "EMA Cross 9/21" — most popular swing signal)
2. Set "5 trading days" as forward window
3. Click Run Backtest
4. Require at least 30 trades and inspect the 95% confidence interval for edge versus baseline
5. Treat an interval crossing zero as inconclusive
            """)

        wl = load_watchlist()
        from app.shared.universe import get_universe
        default_syms = wl if wl else get_universe("swing")
        us_syms = [s for s in default_syms if not s.endswith(".KL")]

        w1, w2, w3, w4 = st.columns([2, 1, 1, 1])
        with w1:
            strategy_choice = st.selectbox("Strategy to test", list(STRATEGIES.keys()), key="wf_strategy")
        with w2:
            forward_days = st.selectbox("Forward return window", [3, 5, 7, 10], index=1, key="wf_fwd")
        with w3:
            n_windows = st.slider("Rolling windows", 3, 12, 6, key="wf_windows")
        with w4:
            st.markdown("<br>", unsafe_allow_html=True)
            run_wf = st.button("▶ Run Backtest", key="run_wf", type="primary", use_container_width=True)

        with st.expander("💸 Execution and capacity assumptions", expanded=False):
            ec1, ec2, ec3, ec4 = st.columns(4)
            with ec1:
                wf_notional = st.number_input(
                    "Order notional ($)", min_value=100.0, value=10_000.0,
                    step=1_000.0, key="wf_notional",
                )
                wf_commission = st.number_input(
                    "Commission (bps/side)", min_value=0.0, value=0.0,
                    step=0.5, key="wf_commission",
                )
            with ec2:
                wf_half_spread = st.number_input(
                    "Half-spread (bps/side)", min_value=0.0, value=5.0,
                    step=0.5, key="wf_half_spread",
                )
                wf_slippage = st.number_input(
                    "Slippage (bps/side)", min_value=0.0, value=5.0,
                    step=0.5, key="wf_slippage",
                )
            with ec3:
                wf_base_impact = st.number_input(
                    "Base impact (bps/side)", min_value=0.0, value=2.0,
                    step=0.5, key="wf_base_impact",
                )
                wf_limit_impact = st.number_input(
                    "Extra impact at ADV limit", min_value=0.0, value=10.0,
                    step=0.5, key="wf_limit_impact",
                )
            with ec4:
                wf_adv_limit_pct = st.number_input(
                    "Maximum ADV participation (%)", min_value=0.01,
                    max_value=100.0, value=5.0, step=0.25, key="wf_adv_limit",
                )
                wf_borrow = st.number_input(
                    "Annual short borrow (bps)", min_value=0.0, value=0.0,
                    step=10.0, key="wf_borrow",
                )
            st.caption(
                "Costs apply on entry and exit. Market impact rises with the square root of ADV "
                "participation; orders beyond the capacity limit are rejected instead of assumed filled."
            )

        st.caption(f"Testing the full set of {len(us_syms)} US symbols from {'watchlist' if wl else 'market universe'}. Full-universe validation can take several minutes.")

        if run_wf:
            from app.validation.costs import CostModel
            from app.validation.point_in_time import PointInTimeStore, fingerprint_files
            cost_model = CostModel(
                commission_bps=wf_commission,
                half_spread_bps=wf_half_spread,
                slippage_bps=wf_slippage,
                base_market_impact_bps=wf_base_impact,
                impact_at_limit_bps=wf_limit_impact,
                annual_borrow_bps=wf_borrow,
                max_adv_participation=wf_adv_limit_pct / 100,
            )
            progress_bar = st.progress(0)
            status = st.empty()
            def wf_cb(i, total, sym):
                progress_bar.progress(int(i/total*100))
                status.text(f"Processing {sym} ({i+1}/{total})")
            with st.spinner(f"Running {strategy_choice} rolling validation on {len(us_syms)} symbols..."):
                wf_result = run_walkforward(us_syms, strategy_choice, forward_bars=forward_days,
                                            n_windows=n_windows, progress_cb=wf_cb,
                                            cost_model=cost_model, order_notional=wf_notional)
            progress_bar.progress(100)
            status.empty()

            # Register exact inputs, outputs, assumptions, and implementation.
            try:
                store = PointInTimeStore()
                snapshots = []
                universe_record = store.capture_dataframe(
                    pd.DataFrame({"symbol": us_syms}), "rolling_validation_universe",
                    source="finvision", point_in_time_grade="CAPTURED_AS_OF",
                    metadata={"strategy": strategy_choice},
                )
                snapshots.append(universe_record["snapshot_id"])
                validation_input = wf_result.pop("validation_input", pd.DataFrame())
                if not validation_input.empty:
                    input_record = store.capture_dataframe(
                        validation_input, "rolling_validation_price_volume_input",
                        source="yfinance", point_in_time_grade="CAPTURED_AS_OF",
                        metadata={
                            "strategy": strategy_choice,
                            "limitation": "Yahoo history captured now; not vendor-certified historical point-in-time data",
                        },
                    )
                    snapshots.append(input_record["snapshot_id"])
                trade_log_for_registry = wf_result.get("trade_log", pd.DataFrame())
                if not trade_log_for_registry.empty:
                    trade_record = store.capture_dataframe(
                        trade_log_for_registry, "rolling_validation_trade_log",
                        source="finvision", point_in_time_grade="DERIVED_REPRODUCIBLE",
                        metadata={"strategy": strategy_choice},
                    )
                    snapshots.append(trade_record["snapshot_id"])
                experiment_id = store.register_experiment(
                    experiment_type="ROLLING_SIGNAL_VALIDATION",
                    strategy_name=strategy_choice,
                    code_fingerprint=fingerprint_files([
                        "scanner/app/quant/walkforward.py",
                        "scanner/app/validation/costs.py",
                    ]),
                    snapshot_ids=snapshots,
                    config={
                        "forward_bars": forward_days, "rolling_windows": n_windows,
                        "symbols_requested": len(us_syms), "order_notional": wf_notional,
                        "cost_model": cost_model.to_dict(),
                    },
                    metrics=wf_result.get("aggregate", {}),
                    notes="Captured Yahoo history is reproducible from this run forward, but is not licensed reconstructed PIT data.",
                )
                wf_result["experiment_id"] = experiment_id
                wf_result["snapshot_ids"] = snapshots
            except Exception as registry_error:
                wf_result.pop("validation_input", None)
                wf_result["registry_error"] = str(registry_error)
            st.session_state["_wf_result"] = wf_result

        wf = st.session_state.get("_wf_result")
        if wf:
            agg = wf.get("aggregate", {})
            if agg.get("error"):
                st.error(agg["error"])
            elif agg:
                st.markdown("#### Aggregate Rolling Historical Performance")
                m1, m2, m3, m4, m5, m6, m7 = st.columns(7)
                wr = agg.get("win_rate", 0)
                sharpe = agg.get("sharpe", 0)
                m1.metric("Win Rate",      f"{wr:.1f}%",
                          f"95% CI {agg.get('win_rate_ci_low',0):.0f}–{agg.get('win_rate_ci_high',0):.0f}%")
                m2.metric("Avg Return",    f"{agg.get('avg_return',0):+.2f}%")
                edge = agg.get("edge_vs_baseline")
                m3.metric("Edge vs Baseline", f"{edge:+.2f}%" if edge is not None else "N/A")
                m4.metric("Trade Sharpe",  f"{sharpe:.2f}")
                m5.metric("Sequence Drawdown", f"{agg.get('max_drawdown',0):.1f}%")
                m6.metric("Profit Factor", f"{agg.get('profit_factor',0):.2f}",
                          ">1 = profitable")
                m7.metric("Non-overlap Trades", str(agg.get("trades", 0)))

                st.caption(
                    f"Gross average: {agg.get('avg_gross_return', 0):+.2f}% · "
                    f"average modeled round-trip cost: {agg.get('avg_cost_pct', 0):.3f}% · "
                    f"capacity-rejected signals: {agg.get('capacity_rejections', 0)}"
                )
                if wf.get("experiment_id"):
                    st.success(
                        f"Reproducible experiment registered: `{wf['experiment_id']}` "
                        f"with {len(wf.get('snapshot_ids', []))} immutable snapshots."
                    )
                elif wf.get("registry_error"):
                    st.warning(f"Validation completed, but registry persistence failed: {wf['registry_error']}")

                edge_lo, edge_hi = agg.get("edge_ci_low"), agg.get("edge_ci_high")
                if edge_lo is not None:
                    st.caption(
                        f"Bootstrap 95% interval for average edge versus unconditional {forward_days}-day returns: "
                        f"{edge_lo:+.2f}% to {edge_hi:+.2f}%. Trade-sequence drawdown is diagnostic, not a portfolio simulation."
                    )

                # Interpretation — plain English
                evidence = agg.get("evidence_status", "INSUFFICIENT_SAMPLE")
                if evidence == "POSITIVE_EVIDENCE":
                    st.success(
                        "✅ **Positive historical evidence:** the 95% bootstrap interval for average edge "
                        "is above zero with at least 30 non-overlapping trades. This supports further research; "
                        "it does not guarantee live performance."
                    )
                elif evidence == "NEGATIVE_EVIDENCE":
                    st.error("❌ **Negative historical evidence:** the confidence interval is below zero versus baseline.")
                elif evidence == "INSUFFICIENT_SAMPLE":
                    st.warning(
                        f"🟡 **Insufficient sample:** only {agg.get('trades',0)} non-overlapping trades. "
                        "At least 30 are required before the engine assigns evidence direction."
                    )
                else:
                    st.warning("🟡 **Inconclusive:** the 95% edge interval crosses zero. Use the signal only as research context.")

                # Trade distribution chart
                all_trades = wf.get("all_trades", [])
                if all_trades:
                    hist_fig = go.Figure(go.Histogram(
                        x=all_trades, nbinsx=30,
                        marker_color=[("#22c55e" if t > 0 else "#ef4444") for t in all_trades],
                        name="Trade Returns",
                    ))
                    hist_fig.add_vline(x=0, line_dash="dash", line_color="#888")
                    hist_fig.update_layout(
                        template="plotly_dark", height=300,
                        margin=dict(l=20, r=20, t=30, b=20),
                        paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                        title=f"Distribution of {forward_days}-Day Returns ({len(all_trades)} trades)",
                        xaxis_title="Return %", yaxis_title="Count",
                    )
                    st.plotly_chart(hist_fig, use_container_width=True)

                # Per-sector results
                sec_df = wf.get("sector_stats", pd.DataFrame())
                if not sec_df.empty:
                    st.markdown("**Results by Sector:**")
                    cols_show = [c for c in ["sector","trades","win_rate","avg_return","sharpe","profit_factor"] if c in sec_df.columns]
                    st.dataframe(sec_df[cols_show].reset_index(drop=True), use_container_width=True)
                    st.caption("Sector breakdown shows whether the strategy works for all sectors or only specific ones. A strategy with 60% win rate in Tech but 40% in Utilities should only be traded in Tech.")

                # Per-symbol results
                sym_df = wf.get("per_symbol", pd.DataFrame())
                if not sym_df.empty:
                    st.markdown("**Per-Symbol Results:**")
                    cols_show = [c for c in ["symbol","sector","trades","win_rate","avg_return","sharpe","max_drawdown","profit_factor"] if c in sym_df.columns]
                    st.dataframe(sym_df[cols_show].sort_values("sharpe", ascending=False).reset_index(drop=True), use_container_width=True)

                trade_log = wf.get("trade_log", pd.DataFrame())
                if not trade_log.empty:
                    st.download_button(
                        "📥 Download Validation Trade Log",
                        trade_log.to_csv(index=False).encode("utf-8"),
                        "rolling_validation_trade_log.csv", "text/csv",
                    )
                rejection_log = wf.get("rejection_log", pd.DataFrame())
                if not rejection_log.empty:
                    st.download_button(
                        "📥 Download Rejected-Fill Log",
                        rejection_log.to_csv(index=False).encode("utf-8"),
                        "rolling_validation_rejected_fills.csv", "text/csv",
                    )
        else:
            st.info("Select a strategy and click **▶ Run Backtest** to validate signal performance on historical data.")

        with st.expander("🗂 Point-in-time experiment registry"):
            try:
                from app.validation.point_in_time import PointInTimeStore
                registry = PointInTimeStore()
                recent_experiments = registry.list_experiments(limit=20)
                recent_snapshots = registry.list_snapshots().head(20)
                st.markdown("**Recent experiments**")
                if recent_experiments.empty:
                    st.info("No registered validation runs yet.")
                else:
                    st.dataframe(
                        recent_experiments[[c for c in [
                            "experiment_id", "created_at_utc", "strategy_name",
                            "code_fingerprint", "status",
                        ] if c in recent_experiments.columns]],
                        use_container_width=True,
                    )
                st.markdown("**Recent immutable snapshots**")
                if not recent_snapshots.empty:
                    st.dataframe(
                        recent_snapshots[[c for c in [
                            "snapshot_id", "dataset_name", "as_of_utc", "available_at_utc",
                            "point_in_time_grade", "row_count", "content_sha256",
                        ] if c in recent_snapshots.columns]],
                        use_container_width=True,
                    )
                st.caption(
                    "Knowledge-time rules prevent loading a snapshot before its recorded availability. "
                    "CAPTURED_AS_OF means FinVision preserves it from now onward; it does not certify "
                    "Yahoo's older fundamentals or constituent history as point-in-time."
                )
            except Exception as registry_error:
                st.warning(f"Registry unavailable: {registry_error}")

        with st.expander("ℹ Why time-ordered validation instead of a simple backtest?"):
            st.markdown("""
Regular backtesting fits a strategy to historical data and reports results. The problem: **overfitting**.

This implementation validates fixed rules rather than fitting parameters:
1. Divide history into non-overlapping chronological windows
2. Warm indicators with past bars only
3. Skip overlapping positions within each symbol
4. Compare signal returns with unconditional returns from the same periods
5. Apply spread, commission, slippage, market-impact, capacity, and borrow assumptions
6. Bootstrap a 95% interval for average net edge

At least 30 trades are required. An interval entirely above zero is positive historical
evidence—not proof that the rule is causal or profitable live.
            """)

    # ── 4. Pairs Trading ─────────────────────────────────────────────────────
    with ql[3]:
        st.markdown("#### 🔗 Statistical Pairs Trading")
        st.caption("Find historically stationary spread candidates for further validation")

        with st.expander("📚 What is Pairs Trading? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it like identical twins who always stay close

Imagine twins who always walk together. If one suddenly runs ahead, you'd expect the other to catch up — or the fast one to slow down — because they always end up at the same place eventually.

**JPM and BAC are financial twins.** Both are large US banks. They move together 90% of the time. If JPM drops 5% on a bad day but BAC doesn't move — that's unusual. The gap will almost certainly close within days.

**Pairs Trading = betting the gap will close.**

---

**The 3 numbers that matter:**

**Z-Score** — How far apart are the twins right now?
- 0 = perfectly together (no trade)
- +2 = twin A is unusually far ahead of twin B → **sell A, buy B**
- -2 = twin B is unusually far ahead of twin A → **buy A, sell B**
- Rule: Trade when |Z| > 2. Exit when Z returns to 0.

**Correlation** — How strongly do they normally move together?
- 0.9+ = very strong relationship (reliable pairs)
- 0.7-0.9 = good (tradeable)
- Below 0.7 = weak (we skip these)

**ADF p-value** — Evidence against a non-stationary spread, under model assumptions
- Below 0.05 = stronger historical stationarity evidence, not proof or safety
- Above 0.10 = weak evidence; avoid relying on mean reversion

---

**Why this strategy is "market-neutral":**
If the entire market crashes 10%, both stocks crash 10%. Your long and short cancel each other out. You make (or lose) money only on the *relationship* — not on market direction. This is why hedge funds love pairs trading during uncertain markets.

**How to use:**
1. Leave the tickers blank to auto-scan (it groups by sector — only tests related pairs)
2. Research pairs where |Z-Score| > 2.0, ADF p < 0.05, and Action = "RESEARCH"
3. Check borrow availability, beta neutrality, costs, corporate events, and stability on another period
4. Treat mean reversion and failure levels as hypotheses to validate—not order instructions
            """)

        p1, p2, p3 = st.columns([3, 1, 1])
        with p1:
            pair_input = st.text_input("Custom pairs (comma-sep: AAPL,MSFT or leave blank for auto-scan)",
                                       key="pair_input", placeholder="JPM,BAC or AAPL,MSFT,GOOGL,META")
        with p2:
            pair_max = st.slider("Max pairs to show", 5, 30, 15, key="pair_max")
        with p3:
            st.markdown("<br>", unsafe_allow_html=True)
            run_pairs = st.button("▶ Scan Pairs", key="run_pairs", type="primary", use_container_width=True)

        if run_pairs:
            if pair_input.strip():
                scan_syms = [t.strip().upper() for t in pair_input.split(",") if t.strip()]
            else:
                wl = load_watchlist()
                from app.shared.universe import get_universe
                scan_syms = wl if wl else [symbol for symbol in get_universe("swing") if not symbol.endswith(".KL")]

            progress_bar = st.progress(0)
            def pair_cb(i, total, sym):
                progress_bar.progress(int(i/total*100))
            with st.spinner(f"Scanning {len(scan_syms)} symbols for cointegrated pairs..."):
                pairs_df = scan_pairs(scan_syms, max_pairs=pair_max, progress_cb=pair_cb)
            progress_bar.progress(100)
            st.session_state["_pairs_result"] = pairs_df

        pairs_df = st.session_state.get("_pairs_result")
        if pairs_df is not None and not pairs_df.empty:
            st.markdown(f"**{len(pairs_df)} historically stationary pair candidates shown**")

            for _, row in pairs_df.iterrows():
                z = row.get("Z-Score", 0)
                action = row.get("Action", "WATCH")
                z_color = "#22c55e" if z < -2 else "#ef4444" if z > 2 else "#f59e0b"
                border = "#22c55e" if action == "RESEARCH" else "#f59e0b"

                with st.expander(
                    f"{'🟢' if action=='RESEARCH' else '🟡'} {row.get('Pair','?')} | Z={z:+.2f} | Corr={row.get('Correlation',0):.2f}",
                    expanded=(action == "RESEARCH")
                ):
                    dc1, dc2, dc3, dc4 = st.columns(4)
                    dc1.metric("Z-Score",     f"{z:+.2f}",  "|Z| > 2 = unusual historical divergence")
                    dc2.metric("Correlation", f"{row.get('Correlation',0):.2f}", "Higher = more reliable")
                    dc3.metric("ADF p-value", f"{row.get('ADF p-value',1):.3f}", "<0.05 = cointegrated")
                    dc4.metric("Hedge Ratio β", f"{row.get('Hedge Ratio β',1):.3f}")

                    st.markdown(f"<span style='color:{z_color};font-weight:bold;font-size:15px'>📍 {row.get('Signal','')}</span>", unsafe_allow_html=True)
                    st.caption("Research prompt: test whether the divergence and hedge ratio remain stable in a separate period and after estimated costs.")

            st.divider()
            st.dataframe(pairs_df.drop(columns=["Signal"], errors="ignore").reset_index(drop=True), use_container_width=True)

            csv = pairs_df.to_csv(index=False).encode("utf-8")
            st.download_button("📥 Download Pairs", csv, "pairs_trading.csv", "text/csv")
        elif run_pairs:
            st.info("No cointegrated pairs found with current Z-score threshold. Try a broader symbol list.")
        else:
            st.info("Click **▶ Scan Pairs** to find historically stationary pair candidates.")

        with st.expander("ℹ How pairs trading works"):
            st.markdown("""
**Pairs trading** is market-neutral: you're not betting on direction, you're betting on the **relationship between two stocks** reverting.

**Example: JPM and BAC**
- Both are US banks — they move together 90% of the time
- If JPM drops 5% but BAC doesn't move → JPM is temporarily cheap relative to BAC
- Trade: BUY JPM / SELL BAC → profit when the spread reverts

**Z-score measures divergence:**
- Z = (current spread - mean spread) / std of spread
- Z > +2: first stock expensive → sell first, buy second
- Z < -2: first stock cheap → buy first, sell second
- Z → 0: close both legs → profit

**Why this is market-neutral:**
If the whole market crashes, both legs crash together. Your long and short offset each other.
The profit comes purely from the relationship reverting — not from market direction.

**Risk:** The correlation breaks (sector rotation, company-specific event). Always use a stop at |Z| > 3.5.
            """)

    # ── 5. ML Classifier ─────────────────────────────────────────────────────
    with ql[4]:
        st.markdown("#### 🤖 ML Signal Classifier")
        st.caption("Classifier trained on two years of full-universe data with a purged chronological holdout; output is an uncalibrated model score")

        with st.expander("📚 What is the ML Classifier? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it like a doctor reviewing thousands of cases to make a diagnosis

A doctor who has seen 10,000 patients with certain symptoms can say: *"Based on everything I know, there's a 70% chance this patient has condition X."* They can't be certain, but their training makes them much better than guessing.

This is exactly what the ML (Machine Learning) classifier does:

1. It studies **hundreds of thousands of historical daily bars** from 40 stocks over 2 years
2. For each bar, it reads 11 technical signals (RSI, MACD, volume, trend, etc.) + which sector the stock is in
3. It learns: "When these conditions existed before, did the stock gain more than 2% in 5 days?"
4. Now it applies that knowledge to **today's conditions** for each stock

---

**Understanding the key metrics:**

**Accuracy** — What % of its predictions were right on the test data?
- 60%+ = useful (much better than random guessing)
- 55% = mild edge (combine with other signals)
- 50% = coin flip = useless

**AUC-ROC** — A more precise accuracy measure (0 to 1)
- 0.65+ = stronger historical ranking discrimination; still requires stability checks
- 0.60 = some edge — use as one of several filters
- 0.50 = random = throw away

**Baseline accuracy** — Accuracy from always choosing the majority class in the chronological test period
- If baseline is 48% and model accuracy is 63%, the model adds 15% above random. That's meaningful.
- **Lift = Accuracy - Baseline.** Higher lift = better model.

**Feature Importance** — What signals the model found most useful
- If "Volume Ratio" has 25% importance, the model learned that volume surges are very predictive
- If "RSI" has 5% importance, RSI alone is not very useful for this prediction

---

**How to use the ML score:**
- Treat it as a ranking feature, not a calibrated chance of profit
- Confirm stability across time, sector, transaction costs, and different market regimes
- Never convert a score threshold directly into an entry instruction

**Important:** The classifier does not know today's news, future earnings gaps, transaction costs, or structural regime changes.

**Sector note:** The model was trained with sector information included. It knows that RSI=75 in utilities means something different than RSI=75 in biotech.
            """)

        ml1, ml2, ml3 = st.columns([2, 1, 1])
        with ml1:
            ml_fwd = st.selectbox("Forward return target", [3, 5, 7, 10], index=1, key="ml_fwd",
                                  format_func=lambda x: f"{x} trading days")
        with ml2:
            wl = load_watchlist()
            from app.shared.universe import get_universe
            all_syms = wl if wl else get_universe("swing")
            us_syms_all = [s for s in all_syms if not s.endswith(".KL")]
            st.metric("Training tickers", len(us_syms_all))
        with ml3:
            st.markdown("<br>", unsafe_allow_html=True)
            run_ml = st.button("▶ Train & Predict", key="run_ml", type="primary", use_container_width=True)

        st.caption("Trains on the full selected US universe using two years of daily bars, then predicts that same full universe. This can take several minutes.")

        if run_ml:
            train_syms = us_syms_all
            pred_syms  = us_syms_all
            progress_bar = st.progress(0)
            status = st.empty()
            def ml_cb(i, total, sym):
                progress_bar.progress(int(i/total*100))
                status.text(sym)
            with st.spinner("Training ML model..."):
                ml_result = train_and_predict(train_syms, pred_syms, forward_bars=ml_fwd, progress_cb=ml_cb)
            progress_bar.progress(100)
            status.empty()
            st.session_state["_ml_result"] = ml_result

        ml = st.session_state.get("_ml_result")
        if ml:
            if ml.get("error"):
                st.error(ml["error"])
            else:
                st.markdown("#### Purged Chronological Holdout Performance")
                mm1, mm2, mm3, mm4, mm5 = st.columns(5)
                mm1.metric("Accuracy",    f"{ml.get('accuracy_pct',0):.1f}%",
                           f"{ml.get('lift',0):+.1f}% vs majority baseline",
                           delta_color="normal" if ml.get("lift",0) > 2 else "inverse")
                mm2.metric("AUC-ROC",     f"{ml.get('auc_roc',0):.3f}",
                           "0.5=random, 1.0=perfect")
                mm3.metric("Baseline",    f"{ml.get('baseline_pct',0):.1f}%",
                           "Always-predict-majority accuracy")
                mm4.metric("Train Size",  f"{ml.get('train_samples',0):,} bars")
                mm5.metric("Brier Score", f"{ml.get('brier_score',0):.3f}", "Lower is better; raw model is uncalibrated")
                st.caption(f"Train ends {ml.get('train_end_date','?')} · Test begins {ml.get('test_start_date','?')} · Forecast-horizon purge applied")

                auc = ml.get("auc_roc", 0)
                lift = ml.get("lift", 0)
                if auc >= 0.60:
                    st.success(
                        f"✅ **Stronger historical ranking discrimination (AUC {auc:.3f}).**\n\n"
                        f"Holdout accuracy is {lift:+.1f}% versus the majority-class baseline. "
                        "The raw classifier score is not a calibrated probability and should remain a research-ranking input."
                    )
                elif auc >= 0.53:
                    st.warning(
                        f"🟡 **Weak predictive edge (AUC {auc:.3f}, lift {lift:+.1f}%).**\n\n"
                        f"The model is slightly better than random, but not enough to rely on alone. "
                        f"Think of it as a tiebreaker: if two stocks both score 75 in the scanner, "
                        f"prefer the one with the higher model score only as a secondary research input."
                    )
                else:
                    st.error(
                        f"❌ **Model is not better than random guessing (AUC {auc:.3f}).**\n\n"
                        f"This happens when: (a) not enough training data, (b) the market is highly efficient "
                        f"for this timeframe, or (c) the selected stocks are too diverse. "
                        f"Try training on a specific sector only (e.g., only tech stocks) for better results."
                    )

                st.markdown(f"**Backend:** {ml.get('model_backend', 'unknown')}")

                # Feature importance
                importance = ml.get("feature_importance", {})
                if importance:
                    st.markdown("**Feature Importance:**")
                    feat_fig = go.Figure(go.Bar(
                        x=list(importance.values()),
                        y=list(importance.keys()),
                        orientation="h",
                        marker_color="#3b82f6",
                    ))
                    feat_fig.update_layout(
                        template="plotly_dark", height=300,
                        margin=dict(l=20, r=20, t=20, b=20),
                        paper_bgcolor="#0f1117", plot_bgcolor="#161b27",
                        xaxis_title="Importance %",
                    )
                    st.plotly_chart(feat_fig, use_container_width=True)

                # Predictions
                pred_df = ml.get("predictions", pd.DataFrame())
                if not pred_df.empty:
                    st.markdown("#### ML Predictions — Current Scan")
                    high_prob = pred_df[pred_df["Signal"] == "HIGH_MODEL_SCORE"]
                    st.metric("High Model Scores", len(high_prob))

                    for _, row in high_prob.head(10).iterrows():
                        prob = row.get("ML Score %", 0)
                        p_color = "#22c55e" if prob >= 65 else "#40c4ff"
                        st.markdown(
                            f"**{row['Symbol']}** — "
                            f"<span style='color:{p_color};font-weight:bold'>{prob:.0f}/100 model score</span>"
                            f" | RSI {row.get('RSI',0):.0f} | Vol {row.get('Vol Ratio',0):.1f}×"
                            f" | 20D: {row.get('Return 20D %',0):+.1f}%",
                            unsafe_allow_html=True
                        )
                    st.dataframe(pred_df.reset_index(drop=True), use_container_width=True)
        else:
            st.info("Click **▶ Train & Predict** to train the model and generate uncalibrated classifier scores.")

    # ── 6. Kelly Sizing ───────────────────────────────────────────────────────
    with ql[5]:
        st.markdown("#### 🎯 Kelly Criterion Position Sizing")
        st.caption("Mathematically optimal bet size based on your actual win rate and reward/risk ratio")

        with st.expander("📚 What is Kelly Criterion? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it as the "right amount to bet" calculator

Imagine you're flipping a biased coin. It lands heads 60% of the time. You win RM3 on heads, lose RM1 on tails. How much of your money should you bet each flip to grow your bankroll the fastest?

**Too little (bet 1%):** You're leaving money on the table. Growth is slow.
**Too much (bet 80%):** Even though you have an edge, one bad run wipes you out.
**The Kelly formula finds the exact sweet spot.**

---

**The Formula (don't worry, the calculator does the math):**

Kelly % = (Win Rate × Reward ÷ Risk) - (Loss Rate ÷ Reward ÷ Risk)

In plain English: *How strong is my edge, divided by how much I risk per trade.*

**Example:** You win 60% of trades. Average win = 3.5%. Average loss = 1.8%.
- Full Kelly = 39.4% — Never use this. Too risky.
- **Half-Kelly = 19.7%** — Recommended. Safer and still grows well.
- Quarter-Kelly = 9.9% — Very conservative. Good for new strategies.

---

**Why you should NEVER use the Full Kelly:**

Full Kelly maximizes long-term growth mathematically, but in practice:
- A 5-trade losing streak (which happens!) at 40% Kelly = you've lost 91% of your account
- At Half-Kelly, the same 5-trade losing streak = you've lost 67%
- At Quarter-Kelly = you've lost 41%

Professionals use **Half-Kelly** or less. Always.

---

**How to use the Position Size Calculator:**

After positive rolling-validation evidence, the historical win rate and avg win/loss can prefill this calculator.

1. Enter your account size (e.g., RM 10,000 or $10,000)
2. Enter the entry price of the stock
3. Enter your stop loss price (from the scanner's trade setup)
4. The calculator shows: how many shares to buy, total position size, dollar risk

**Rule of thumb:** Risk no more than 1-2% of your total account on any single trade. Kelly tells you the theoretically optimal amount — always round down to the nearest 0.5%.

---

**The Expected Value number:**

Expected Value (EV) = Win Rate × Avg Win − Loss Rate × Avg Loss

- **Positive EV** = the strategy makes money over time (even if individual trades lose)
- **Zero or Negative EV** = don't trade this strategy, no matter how confident you feel
- **EV of 0.5% per trade** = on a $10,000 account with 1 trade/day = $50/day expected profit
            """)

        wf_data = st.session_state.get("_wf_result", {})
        agg = wf_data.get("aggregate", {}) if wf_data else {}

        col_auto, col_manual = st.columns(2)
        with col_auto:
            st.markdown("**From Rolling Validation Results**")
            if agg and agg.get("evidence_status") == "POSITIVE_EVIDENCE":
                st.info(f"Prefilled from positive historical evidence: {agg.get('win_rate',0):.1f}% win rate")
                default_wr   = agg.get("win_rate", 55.0)
                default_win  = abs(agg.get("avg_win",  3.0))
                default_loss = abs(agg.get("avg_loss", 1.8))
            else:
                default_wr   = 55.0
                default_win  = 3.0
                default_loss = 1.8
                st.caption("Manual defaults are used unless rolling validation has positive evidence with at least 30 trades.")

        with col_manual:
            st.markdown("**Manual Input**")
            win_rate  = st.number_input("Win Rate %", 0.0, 100.0, default_wr,  0.5, key="kelly_wr",  format="%.1f")
            avg_win   = st.number_input("Avg Win %",  0.0, 50.0,  default_win,  0.1, key="kelly_win", format="%.1f")
            avg_loss  = st.number_input("Avg Loss %", 0.0, 50.0,  default_loss, 0.1, key="kelly_loss", format="%.1f")

        k = compute_kelly(win_rate/100, avg_win, avg_loss)

        st.divider()
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Full Kelly",    f"{k['full_kelly_pct']:.1f}%", "Maximum — never use")
        k2.metric("Half-Kelly",    f"{k['half_kelly_pct']:.1f}%", "Theoretical ceiling; reduce for live use")
        k3.metric("Quarter-Kelly", f"{k['quarter_kelly_pct']:.1f}%", "Conservative")
        k4.metric("Expected Value", f"{k['expected_value_pct']:+.3f}% per trade",
                  "Positive = tradeable")

        if k["has_edge"]:
            st.success(f"✅ **{k['recommendation']}**")
            st.markdown(f"""
**What this means for you:**
- Every trade you take with this strategy has an **expected profit of {k['expected_value_pct']:+.2f}%**
- Using Half-Kelly ({k['half_kelly_pct']:.1f}% of capital per trade), on a $10,000 account you'd risk ${10000 * k['half_kelly_pct'] / 100:.0f} per trade
- Your edge per $1 risked is **{k['edge']:.3f}** — meaning for every $1 you risk, you expect to make ${k['edge']:.3f} back over time
- Reward/Risk Ratio: For every $1 you lose on bad trades, you make **${k['reward_risk_ratio']:.2f}** on good trades
            """)
        else:
            st.error(f"❌ **{k['recommendation']}**")
            st.markdown("""
**What this means:** Your current win rate and average gain/loss don't produce positive expected value.
This could be because:
- Win rate is below 50% (losing more often than winning)
- Average loss is too large relative to average gain
- First run **Rolling Signal Validation** and require adequate positive evidence before using historical estimates

**Without positive expected value, even good position sizing cannot save you long-term.**
            """)

        st.divider()
        st.markdown("#### Position Size Calculator")
        s1, s2, s3, s4 = st.columns(4)
        account  = s1.number_input("Account Size ($)", 1000.0, 1e8, 10000.0, 1000.0, key="acct_size", format="%.0f")
        entry    = s2.number_input("Entry Price ($)",  0.01, 1e6, 100.0, 1.0, key="entry_price")
        stop     = s3.number_input("Stop Price ($)",   0.01, 1e6,  95.0, 1.0, key="stop_price")
        kelly_use = s4.selectbox("Kelly fraction", ["Half-Kelly", "Quarter-Kelly", "Full Kelly (risky)"], key="kelly_choice")

        kelly_pct = {
            "Half-Kelly":           k["half_kelly_pct"],
            "Quarter-Kelly":        k["quarter_kelly_pct"],
            "Full Kelly (risky)":   k["full_kelly_pct"],
        }[kelly_use]

        if entry > stop and kelly_pct > 0:
            sizing = dollar_size(kelly_pct, account, entry, stop)
            ps1, ps2, ps3, ps4, ps5 = st.columns(5)
            ps1.metric("Shares to Buy",     str(sizing.get("shares", 0)),
                       help="Buy exactly this many shares. Not more, not less.")
            ps2.metric("Position Size",     f"${sizing.get('position_size', 0):,.0f}",
                       help="Total dollars committed to this trade.")
            ps3.metric("Dollar Risk",       f"${sizing.get('dollar_risk', 0):,.2f}",
                       help="Maximum loss if stock hits your stop. This should be ≤1% of account.")
            ps4.metric("% of Account",      f"{sizing.get('pct_of_account', 0):.1f}%",
                       help="What % of your total account this trade represents. Kelly optimized value.")
            ps5.metric("Target 2R",         f"${sizing.get('target_2r', 0):.2f}",
                       help="If the trade works, this is your 2:1 reward target. For every $1 risked, you make $2.")

            # Plain-English summary
            dr = sizing.get("dollar_risk", 0)
            sh = sizing.get("shares", 0)
            ps = sizing.get("position_size", 0)
            t2 = sizing.get("target_2r", 0)
            if sh > 0 and dr > 0:
                st.info(
                    f"**In plain English:** Buy **{sh} shares** at ${entry:.2f}. "
                    f"Set stop loss at ${stop:.2f}. "
                    f"If you're wrong and the stop hits, you lose **${dr:.2f}** — that's the planned maximum loss. "
                    f"If you're right and it reaches ${t2:.2f}, you make **${(t2-entry)*sh:.2f}** (2× what you risked). "
                    f"This is how professional traders think: risk a small amount, target twice that in reward."
                )

    # ── 7. PEAD Drift ────────────────────────────────────────────────────────
    with ql[6]:
        st.markdown("#### 📈 Post-Earnings Announcement Drift (PEAD)")
        st.caption("One of the most persistent market anomalies — stocks continue drifting after a strong earnings beat")

        with st.expander("📚 What is PEAD? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it like a party that keeps going after the announcement

A company announces better-than-expected profits. The stock jumps 8% on earnings day. Most people think: *"The move already happened. Too late to buy."*

But research going back to 1989 shows: **the stock keeps going up for another 30-60 days after the announcement.** This is called PEAD — Post-Earnings Announcement Drift.

---

**Why does PEAD happen? (the boring explanation that makes you money)**

1. **Institutional investors are slow.** A big fund can't buy 5 million shares in one day — it would move the price. They spread their buying over 4-8 weeks.
2. **Analysts are slow to upgrade.** After a beat, analysts update their price targets over the next few weeks. Each upgrade = more institutional buying.
3. **Retail investors are late.** Most people don't read earnings reports on the day. They hear about it 2-3 weeks later and buy in.

All three forces push the stock higher for weeks after the initial jump.

---

**What makes a PEAD trade?**

| Ingredient | Why it matters |
|---|---|
| **EPS beat > sector threshold** | Not all beats are equal. Biotech needs >8% surprise; utilities only need >2% to be significant. Sector-calibrated thresholds are used automatically. |
| **Revenue beat too (preferred)** | Revenue is harder to manipulate than EPS. If revenue also beat, the business is genuinely growing. |
| **Stock holds the gap** | If the stock opened up 8% on earnings day and didn't close that gap by end of day → institutional buyers are supporting the price. |
| **Positive drift already showing** | Drift 5D > 2% after earnings = momentum is real, not a dead-cat bounce |

---

**The sector matters here:**

Tech companies typically drift **8%+ on average** after a big beat.
Utility companies typically drift only **2-3%** — they're just not that exciting.

This scanner automatically uses your stock's sector to decide what's a "notable" EPS surprise and what drift to expect.

---

**How to use PEAD:**

1. Leave tickers blank to scan the full universe (or enter specific stocks)
2. Look for **Direction = BEAT** + **Drift 5D% > 0** (momentum already confirmed)
3. Enter 1-3 days after the earnings date (not on earnings day — wait for the dust to settle)
4. Stop loss: below the earnings-day low (if the stock broke below that level, the thesis is wrong)
5. Target: 15-25% gain over 20-30 days, or use the scanner's Target 2R
6. Check "Beat History" — stocks that have beaten 3 of the last 4 quarters are more reliable
            """)

        pa1, pa2, pa3 = st.columns([2, 1, 1])
        with pa1:
            pead_syms_input = st.text_input("Tickers to scan (comma-sep, or blank for universe)",
                                            key="pead_syms", placeholder="AAPL,MSFT,NVDA,GOOGL")
        with pa2:
            pead_min_surp = st.slider("Min EPS surprise %", 2.0, 20.0, 5.0, 0.5, key="pead_surp")
        with pa3:
            st.markdown("<br>", unsafe_allow_html=True)
            run_pead = st.button("▶ Scan PEAD", key="run_pead", type="primary", use_container_width=True)

        if run_pead:
            if pead_syms_input.strip():
                pead_syms = [t.strip().upper() for t in pead_syms_input.split(",") if t.strip()]
            else:
                wl = load_watchlist()
                from app.shared.universe import get_universe
                pead_syms = wl if wl else get_universe("swing")
                pead_syms = [s for s in pead_syms if not s.endswith(".KL")]

            progress_bar = st.progress(0)
            def pead_cb(i, total, sym):
                progress_bar.progress(int(i/total*100))
            with st.spinner(f"Scanning {len(pead_syms)} stocks for PEAD opportunities..."):
                pead_df = scan_pead(pead_syms, min_surprise_pct=pead_min_surp, progress_cb=pead_cb)
            progress_bar.progress(100)
            st.session_state["_pead_result"] = pead_df

        pead_df = st.session_state.get("_pead_result")
        if pead_df is not None:
            if pead_df.empty:
                st.info("No significant earnings surprises found in the scan universe. Try a broader list or lower the minimum surprise threshold.")
            else:
                st.metric("PEAD Candidates Found", len(pead_df))
                for _, row in pead_df.iterrows():
                    direction = row.get("Direction", "")
                    surp = row.get("Surprise %", 0)
                    surp_color = "#22c55e" if direction == "BEAT" else "#ef4444"

                    with st.expander(
                        f"{'✅' if direction=='BEAT' else '❌'} {row['Symbol']} | {direction} {surp:+.1f}% | {row.get('Signal','')}",
                        expanded=(direction == "BEAT" and abs(surp) > 10)
                    ):
                        dc1, dc2, dc3, dc4 = st.columns(4)
                        dc1.metric("EPS Surprise", f"{surp:+.1f}%", direction)
                        dc2.metric("EPS Est",  f"${row.get('EPS Est',0):.2f}")
                        dc3.metric("EPS Act",  f"${row.get('EPS Actual',0):.2f}")
                        dc4.metric("Price",    f"${row.get('Current Price',0):.2f}")

                        d1, d2, d3 = st.columns(3)
                        d1.metric("Drift 5D",   f"{row.get('Drift 5D %',0):+.1f}%")
                        d2.metric("Drift 10D",  f"{row.get('Drift 10D %',0):+.1f}%")
                        d3.metric("Drift 20D+", f"{row.get('Drift 20D+ %',0):+.1f}%")

                        st.caption(f"Historical: {row.get('Beat History','')}")
                        if direction == "BEAT":
                            st.success("📈 **PEAD Long:** Enter long position. Drift typically continues 20-60 days post-beat. Use ATR stop.")
                        else:
                            st.error("📉 **Negative drift expected:** Avoid new longs. Stock likely to continue lower.")

                st.dataframe(pead_df.drop(columns=["Signal"], errors="ignore").reset_index(drop=True), use_container_width=True)
        else:
            st.info("Click **▶ Scan PEAD** to find stocks with recent earnings surprises and ongoing drift opportunities.")

        with st.expander("ℹ What is PEAD and why does it work?"):
            st.markdown("""
**Post-Earnings Announcement Drift (PEAD)** was documented by Bernard & Thomas in 1989 and remains one of the most robust stock market anomalies.

**The pattern:** After a strong earnings beat, stocks continue to drift **upward for 30-60 days**.
After a miss, they continue **downward**.

**Why does it persist (why doesn't it get arbitraged away)?**
1. **Institutional underreaction**: Large funds can't reposition immediately after earnings — too much AUM to move quickly
2. **Analyst revision lag**: Analysts upgrade/raise targets slowly over weeks, each revision adds buying pressure
3. **Investor anchoring**: Retail investors anchor to the old price and buy dips, but institutions keep accumulating
4. **Options hedging**: Market makers buying delta-hedge through expiration adds mechanical buying

**Edge for retail traders:**
- No minimum lot size limitation (unlike institutions)
- Can enter same day as earnings
- Clear catalyst = clear stop level (below earnings-day low)

**The setup:**
- EPS beat > 5% surprise
- Revenue beat preferred (top-line confirms)
- Stock gaps up on earnings
- Holds above the opening price on earnings day (no gap fill = institutional support)
- Enter: day 1-3 post-earnings
- Stop: below earnings-day low
- Target: 15-25% gain over 30-45 days
            """)

    # ── 8. Squeeze Model ─────────────────────────────────────────────────────
    with ql[7]:
        st.markdown("#### 💥 Short Squeeze Setup Evidence Model")
        st.caption("An uncalibrated 0-100 evidence index based on short float, days-to-cover, RS rank, volume, stage, and float size")

        with st.expander("📚 What is a Short Squeeze? (beginner explanation)", expanded=False):
            st.markdown("""
### Think of it like a crowded exit in a fire drill

**What is short selling?**
When traders *short* a stock, they borrow shares and sell them, hoping the price drops. If the stock falls to $80 from $100, they buy back at $80 and pocket $20 profit. But if the stock rises instead — they *lose* money and must eventually buy back the shares to close their position.

**What is a squeeze?**
When a stock starts rising against short sellers, they panic and rush to buy back their borrowed shares — all at once. But there's only so many shares available. This desperate buying pushes the price even higher, which forces even more short sellers to panic-buy. It snowballs.

The result: a stock can jump 30%, 100%, or even 1000% (GameStop) in days or weeks during a squeeze.

---

**The 6 ingredients we measure:**

| Ingredient | What it means | Good sign |
|---|---|---|
| **Short Float %** | % of the company's shares that are currently borrowed and sold short | Higher = more potential fuel for a squeeze |
| **Days to Cover** | At the average daily volume, how many days would it take all short sellers to buy back? | 5+ days = shorts are trapped |
| **RS Rank** | Is the stock already moving UP against short sellers? | Higher RS = momentum already working against shorts |
| **Volume Ratio** | Is trading volume unusually high? (a catalyst may be happening) | 2×+ = something is triggering the move |
| **Stage** | Is the stock in a confirmed uptrend (Stage 2)? | Stage 2 = trend is working against shorts |
| **Float Size** | How many shares are available to trade? | Smaller float = fewer shares = bigger price impact per buyer |

---

**Sector matters for short interest:**
- Biotech stocks typically have 15-25% short interest (normal for that sector, drug trial risk)
- Utility stocks with 15% short interest are extremely unusual — that's a much stronger signal
- The scanner automatically calibrates what "high" means for each sector

---

**Squeeze Score 0-100:**
- **75-100** → High setup evidence. Monitor for an independent volume/news catalyst.
- **55-74** → Moderate. Conditions exist. Watch for a news/volume trigger.
- **35-54** → Low. Some conditions, not enough for conviction.
- **Below 35** → Unlikely. Not worth watching for squeeze specifically.

---

**How to trade a squeeze:**
1. **Find:** Score ≥ 60, Short Float > sector elevated bar, stock in Stage 2
2. **Wait for catalyst:** Volume surge (2×+), news event, or sector move
3. **Enter:** On the day of the volume catalyst, after price breaks above a key resistance level
4. **Exit:** When RSI exceeds 80 (overbought) OR short interest drops significantly (squeeze over)
5. **Stop loss:** Below the catalyst day's low — if that breaks, the squeeze failed

**⚠️ Warning:** Squeezes are high-reward but also high-risk. A stock can drop just as fast as it rises. Always use a stop loss and trade with reduced position size.
            """)

        sq1, sq2, sq3 = st.columns([3, 1, 1])
        with sq1:
            sq_syms_input = st.text_input("Tickers (comma-sep, or blank for watchlist/universe)",
                                          key="sq_syms", placeholder="GME,AMC,BBBY or leave blank")
        with sq2:
            sq_min = st.slider("Min squeeze score", 0, 80, 35, 5, key="sq_min")
        with sq3:
            st.markdown("<br>", unsafe_allow_html=True)
            run_sq = st.button("▶ Scan Squeeze", key="run_sq", type="primary", use_container_width=True)

        if run_sq:
            if sq_syms_input.strip():
                sq_syms = [t.strip().upper() for t in sq_syms_input.split(",") if t.strip()]
            else:
                wl = load_watchlist()
                from app.shared.universe import get_universe
                sq_syms = wl if wl else get_universe("swing")
                sq_syms = [s for s in sq_syms if not s.endswith(".KL")]

            progress_bar = st.progress(0)
            def sq_cb(i, total, sym):
                progress_bar.progress(int(i/total*100))

            # Check if swing results available for faster scoring
            sw_df = st.session_state.get("df_swing", pd.DataFrame())
            sw_lookup = {}
            if sw_df is not None and not sw_df.empty and "symbol" in sw_df.columns:
                for _, r in sw_df.iterrows():
                    sw_lookup[r["symbol"]] = r.to_dict()

            with st.spinner(f"Scoring {len(sq_syms)} stocks for short squeeze setup evidence..."):
                sq_df = scan_squeeze(sq_syms, min_score=sq_min, progress_cb=sq_cb)
            progress_bar.progress(100)
            st.session_state["_sq_result"] = sq_df

        sq_df = st.session_state.get("_sq_result")
        if sq_df is not None:
            if sq_df.empty:
                st.info(f"No stocks scored above {sq_min} on squeeze setup evidence. Lower the threshold or try stocks with known high short interest.")
            else:
                st.metric("Squeeze Candidates", len(sq_df))
                for _, row in sq_df.head(15).iterrows():
                    score = row.get("squeeze_score", 0)
                    color = row.get("squeeze_color", "#888")
                    label = row.get("squeeze_label", "")

                    with st.expander(
                        f"{'🔥' if score >= 70 else '⚡' if score >= 50 else '👀'} {row['symbol']} | Score {score:.0f}/100 | {label}",
                        expanded=(score >= 70)
                    ):
                        r1, r2, r3, r4, r5 = st.columns(5)
                        r1.metric("Squeeze Score",   f"{score:.0f}/100")
                        r2.metric("Short Float %",   f"{row.get('short_pct_float',0):.1f}%",
                                  help=">15% = high. >25% = very high. >40% = extreme.")
                        r3.metric("Days to Cover",   f"{row.get('days_to_cover',0):.1f}",
                                  help="Days it would take all shorts to cover at avg volume. >5 = dangerous for shorts.")
                        r4.metric("Volume Ratio",    f"{row.get('volume_ratio',0):.1f}×")
                        r5.metric("RS Rank",         str(row.get("rs_rank", "—")))

                        # Component breakdown bar
                        st.markdown("**Score Breakdown:**")
                        components = {
                            "Short Float (30%)": row.get("c_short", 0),
                            "Days to Cover (20%)": row.get("c_dtc", 0),
                            "RS Rank (20%)": row.get("c_rs", 0),
                            "Volume (15%)": row.get("c_volume", 0),
                            "Stage (10%)": row.get("c_stage", 0),
                            "Float Size (5%)": row.get("c_float", 0),
                        }
                        for comp, val in components.items():
                            bar_color = "#22c55e" if val >= 60 else "#f59e0b" if val >= 35 else "#ef4444"
                            st.markdown(
                                f"<div style='display:flex;align-items:center;gap:8px;margin:2px 0'>"
                                f"<span style='width:180px;font-size:12px;color:#aaa'>{comp}</span>"
                                f"<div style='background:#2a2a2a;border-radius:3px;height:12px;width:160px'>"
                                f"<div style='background:{bar_color};height:100%;width:{val:.0f}%;border-radius:3px'></div></div>"
                                f"<span style='font-size:12px;color:{bar_color}'>{val:.0f}</span>"
                                f"</div>", unsafe_allow_html=True
                            )

                        float_m = row.get("float_m")
                        float_text = f"{float(float_m):.0f}M shares" if pd.notna(float_m) else "unavailable"
                        st.caption(f"Stage: {row.get('stage','?')} | Float: {float_text}")
                        if score >= 60:
                            st.info("💡 Elevated squeeze setup evidence. Confirm with an independent catalyst and volume; the score is not a probability or entry instruction.")

                st.divider()
                st.dataframe(sq_df[["symbol","squeeze_score","squeeze_label","short_pct_float",
                                     "days_to_cover","volume_ratio","rs_rank","stage"]].reset_index(drop=True),
                             use_container_width=True)
        else:
            st.info("Click **▶ Scan Squeeze** to score short squeeze setup evidence.")
