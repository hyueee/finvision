"""FinVision UI — predictive (split from app.py)."""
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
from ui.common import _render_inline_chart
from ui import charts


def _predictive_backtest_subtab():
    from app.shared.backtest import backtest_universe
    from app.predictive.scanner import PREDICTIVE_TICKERS

    st.markdown("#### 📊 Signal Historical Backtest")
    st.caption("Exploratory historical outcomes for each signal across the full built-in predictive universe; not a calibrated probability.")

    c1, c2 = st.columns([2, 1])
    with c1:
        bt_days = st.slider("Forward return window (days)", 3, 15, 5, key="bt_days")
    with c2:
        run_bt = st.button("▶ Run Backtest", key="run_backtest", type="primary", use_container_width=True)

    if run_bt:
        with st.spinner("Running historical signal backtest (1 year of data per ticker)..."):
            bt_df = backtest_universe(PREDICTIVE_TICKERS, forward_days=bt_days)
        st.session_state["_backtest_result"] = bt_df

    bt_df = st.session_state.get("_backtest_result")
    if bt_df is None:
        st.info("Click **▶ Run Backtest** to test how each signal performed historically.")
        return

    if bt_df.empty:
        st.warning("Not enough historical data to run backtest.")
        return

    st.markdown(f"**Results: {bt_days}-day forward return after each signal fires**")

    for _, row in bt_df.iterrows():
        wr = row.get("Win Rate %", 0)
        ar = row.get("Avg 5D Return", 0)
        wr_color = "#22c55e" if wr >= 60 else "#f59e0b" if wr >= 50 else "#ef4444"
        ar_color = "#22c55e" if ar > 0 else "#ef4444"

        r1, r2, r3, r4, r5, r6 = st.columns([2.5, 1.2, 1.2, 1.2, 1.2, 1.2])
        r1.markdown(f"**{row['Signal']}**")
        r2.markdown(f"<span style='color:{wr_color};font-weight:bold'>{wr:.0f}% win</span>", unsafe_allow_html=True)
        r3.markdown(f"<span style='color:{ar_color}'>{ar:+.2f}% avg</span>", unsafe_allow_html=True)
        r4.markdown(f"<small style='color:#888'>{row.get('Tickers Tested',0)} tickers</small>", unsafe_allow_html=True)
        r5.markdown(f"<small style='color:#22c55e'>Best: {row.get('Best',0):+.1f}%</small>", unsafe_allow_html=True)
        r6.markdown(f"<small style='color:#ef4444'>Worst: {row.get('Worst',0):+.1f}%</small>", unsafe_allow_html=True)

    st.divider()
    st.caption("""
**How to interpret:** Win Rate = % of times the signal was followed by a positive return within N days.
Avg Return = average return across all occurrences (wins + losses).
Higher win rate + positive average = signal has edge. Below 50% win rate = signal alone is not enough.
Always combine multiple signals for higher conviction trades.
    """)
    st.warning("⚠️ Past performance does not guarantee future results. Backtest results can be affected by market conditions that differ from the test period.")


def _predictive_scanner_section():
    from app.predictive.scanner import (
        run_predictive_scan, PREDICTIVE_TICKERS,
        FULL_US_UNIVERSE, SECTOR_UNIVERSES,
    )

    st.markdown("### 🔮 Predictive Scanner")
    st.caption("Forward-looking technical signals · identifies stocks likely to move in the next 2–5 days · live Yahoo Finance data")

    SETUP_COLORS = {
        "BREAKING_OUT":  "#00e676",
        "PRE_BREAKOUT":  "#40c4ff",
        "MOMENTUM":      "#82b1ff",
        "BOUNCE":        "#ffab40",
        "ACCUMULATION":  "#ce93d8",
        "WATCHLIST":     "#888888",
    }
    SETUP_LAYMAN = {
        "BREAKING_OUT": {
            "emoji": "🚀", "label": "Breaking Out",
            "plain": "The stock is moving above a price ceiling it couldn't break before, with unusually high trading volume. Think of it like a dam bursting — the price has been blocked and is now rushing through.",
            "action": "Can enter now if volume stays high. Risk is it could be a false breakout — set a stop just below the breakout level.",
        },
        "PRE_BREAKOUT": {
            "emoji": "🎯", "label": "Pre-Breakout",
            "plain": "The stock has been trading in a very tight range (like a coiled spring), and momentum indicators are turning bullish. It hasn't moved yet, but the conditions for a breakout are building.",
            "action": "Wait for the actual breakout with volume confirmation before entering. Good risk/reward if you catch the early move.",
        },
        "MOMENTUM": {
            "emoji": "📈", "label": "Momentum",
            "plain": "The stock's short-term moving averages just crossed bullish and it's outperforming the market. Think of it like a runner who just accelerated — the trend is your friend here.",
            "action": "Best to enter on a small 1-2 day pullback back to the 9-day moving average, rather than chasing the peak.",
        },
        "BOUNCE": {
            "emoji": "🔄", "label": "Bounce Setup",
            "plain": "The stock got oversold (sold too much, too fast) and is showing early signs of recovery. Like a rubber ball that's been pushed underwater — it wants to come back up.",
            "action": "Wait for the next green (up) day to confirm the bounce before entering. High risk if the overall market is still falling.",
        },
        "ACCUMULATION": {
            "emoji": "🤫", "label": "Accumulation",
            "plain": "The trading volume (money flowing in) is increasing while the price is barely moving. This often means professional investors are quietly buying without pushing the price up yet.",
            "action": "Be patient — wait for a breakout trigger signal (EMA cross or volume surge) before acting. Don't chase it early.",
        },
        "WATCHLIST": {
            "emoji": "👁️", "label": "Watchlist",
            "plain": "Not enough signals are aligned yet to suggest an imminent move. The stock is worth monitoring but doesn't have a clear setup today.",
            "action": "Add to your watchlist and check back tomorrow. Don't force a trade.",
        },
    }

    # ── How It Works Panel ────────────────────────────────────────────────────
    with st.expander("📖 How does the Predictive Scanner work? (click to learn)", expanded=False):
        st.markdown("""
### What is this scanner doing?

Every day, the market generates signals that often appear **before** a stock makes a big move.
This scanner checks **11 different signals** for each stock and gives it a score from 0 to 100.
The higher the score, the more signals agree that the stock may move upward in the next **2–5 trading days**.

**Important:** This is an uncalibrated **setup-evidence index**, not a probability or forecast.
Higher score means more grouped evidence, not a guaranteed direction or return.

---

### The 11 Signals Explained (Plain English)

| # | Signal | Points | What it actually means |
|---|---|---|---|
| 1 | **EMA Cross** | 20 | The 9-day average price crossed above the 21-day average. Like a faster boat overtaking a slower one — short-term buyers are now stronger than medium-term sellers. This is the earliest warning of a new uptrend. |
| 2 | **MACD Cross** | 15 | A momentum indicator (MACD) just crossed its own signal line upward. Think of it as a car's speedometer going from slowing down to speeding up — buying pressure is building. |
| 3 | **Volume Surge** | 15 | Today's trading volume is 2× or more than the 20-day average, AND the price is near its recent high. Unusual volume near a high means large buyers are stepping in with conviction. |
| 4 | **BB Squeeze Breakout** | 12 | The price had been trading in a very tight range (Bollinger Bands narrow = low volatility), and now that range is expanding upward. Like a compressed spring releasing — the longer it coils, the bigger the move. |
| 5 | **ADX DI Cross** | 10 | The "buyers" line (+DI) just crossed above the "sellers" line (-DI) while the overall trend strength (ADX) is meaningful. The balance of power is shifting to buyers. |
| 6 | **RS Leader** | 10 | The stock gained more than SPY (the S&P 500 ETF) by at least 3% over the past 20 days. Stocks that lead the market when it rises tend to keep leading. |
| 7 | **OBV Accumulation** | 10 | The "On-Balance Volume" is rising while the price is flat or slightly down. This means more shares are being bought than sold, even though the price hasn't moved yet — a sign of stealth buying. |
| 8 | **RSI Recovery** | 8 | The RSI (speed of price change) recently dropped below 35 (oversold = too much selling) and is now climbing back above it. Like a spring bouncing back from being pushed too far down. |
| 9 | **Support Bounce** | 8 | The price touched the 20-day or 50-day moving average (a floor that buyers historically defend) and bounced off it. Floor is holding = buyers are protecting this level. |
| 10 | **Stoch Cross Up** | 5 | The Stochastic indicator crossed upward from the oversold zone. Similar to RSI Recovery — another way to measure when selling exhaustion is turning to buying. |
| 11 | **BB Squeeze Setup** | 3 | Bands are still tight but haven't broken yet. A warning that a big move is coming soon — direction not yet confirmed. |

---

### How to read the results table

| Column | What it means |
|---|---|
| **Setup Evidence** | 0-100. Above 50 = more grouped evidence; it is not calibrated conviction or probability. |
| **Setup** | The category of setup (see colored badges above results). |
| **Top Signals** | The highest-scoring signals currently active on this stock. |
| **RSI** | Speed of buying/selling. Red >70 (overbought), orange <35 (oversold), white = healthy. |
| **Vol×** | How much higher today's volume is vs the 20-day average. 2× = unusual. Green = significant. |
| **vs SPY** | How this stock performed vs the S&P 500 over 20 days. Green = outperforming the market. |
| **ADX** | Trend strength. Below 20 = choppy/no trend. Above 25 = real trend. Above 40 = strong trend. |

### Stop Loss and Targets
- **Stop Loss** = 1.5× ATR below your entry price. ATR is the average daily price range — this gives the stock room to breathe without being stopped out by normal noise.
- **Target 1R** = Same distance above entry as stop is below. 1:1 risk/reward.
- **Target 2R** = Double the distance above entry. 2:1 risk/reward (recommended minimum for swing trades).

> ⚠️ **This is research, not financial advice. Always verify with your own analysis before trading.**
        """)

    st.divider()

    # ── Universe Selection ────────────────────────────────────────────────────
    st.markdown("#### Scan Scope")
    scope_col, sector_col, custom_col = st.columns([2, 2, 3])

    with scope_col:
        scope = st.selectbox(
            "Universe",
            ["Full US Market (~570 stocks — ~20-30 min)", "By Sector (20-65 stocks — ~1 min)", "Curated (30 stocks — ~15s)", "Custom"],
            key="pred_scope",
        )

    sector_choice = None
    with sector_col:
        if "By Sector" in scope:
            sector_choice = st.selectbox("Pick Sector", list(SECTOR_UNIVERSES.keys()), key="pred_sector")
            st.caption(f"{len(SECTOR_UNIVERSES[sector_choice])} stocks · ~1-2 min")
        elif "Full US" in scope:
            st.metric("Tickers to scan", len(FULL_US_UNIVERSE))
            st.caption("S&P 500 constituents + high-liquidity growth names · ~20-30 min")
        elif "Curated" in scope:
            st.metric("Tickers to scan", len(PREDICTIVE_TICKERS))
            st.caption("Top US large-caps + sector ETFs · ~15 seconds")

    custom_input = ""
    with custom_col:
        if "Custom" in scope:
            custom_input = st.text_input(
                "Enter tickers (comma-separated)",
                key="pred_custom_tickers",
                placeholder="AAPL, MSFT, NVDA, TSLA, 1155.KL ...",
            )
            st.caption("US and Bursa Malaysia (.KL) tickers supported")
        else:
            min_score_filter = st.slider("Min score to display", 0, 100, 0, 5, key="pred_min_score",
                                         help="Filter results by minimum predictive score")

    run_col, _ = st.columns([2, 5])
    with run_col:
        run_btn = st.button("▶ Run Predictive Scan", key="run_pred", type="primary", use_container_width=True)

    # ── Execute Scan ──────────────────────────────────────────────────────────
    if run_btn:
        if "Curated" in scope:
            tickers = PREDICTIVE_TICKERS
        elif "By Sector" in scope:
            tickers = SECTOR_UNIVERSES.get(sector_choice, PREDICTIVE_TICKERS)
        elif "Full US" in scope:
            tickers = FULL_US_UNIVERSE
        else:
            tickers = [t.strip().upper() for t in custom_input.split(",") if t.strip()] or PREDICTIVE_TICKERS

        progress_bar = st.progress(0, text="Starting predictive scan...")
        status_text  = st.empty()

        def cb(i, total, sym):
            pct = int((i / total) * 100) if total > 0 else 0
            progress_bar.progress(pct, text=f"Scanning {sym} ({i+1}/{total})")
            status_text.text(f"Analyzing: {sym}")

        with st.spinner(f"Running predictive scan on {len(tickers)} stocks..."):
            result = run_predictive_scan(tickers=tickers, progress_cb=cb)

        progress_bar.progress(100, text=f"Scan complete — {result['total_scanned']} stocks analyzed.")
        status_text.empty()
        st.session_state["_pred_result"] = result

    # ── Display Results ───────────────────────────────────────────────────────
    result = st.session_state.get("_pred_result")
    if not result or not result.get("signals"):
        if not run_btn:
            st.info("👆 Select a scan scope above and click **▶ Run Predictive Scan** to find stocks about to move.")
        return

    signals = result["signals"]
    min_score = st.session_state.get("pred_min_score", 0)
    signals = [s for s in signals if s["predictive_score"] >= min_score]

    # ── Market Context ────────────────────────────────────────────────────────
    st.markdown("#### Market Context")
    mc1, mc2, mc3, mc4 = st.columns(4)
    mc1.metric("Stocks Scanned",   result["total_scanned"])
    mc2.metric("SPY 20-day Return", f"{result['spy_20d']:+.1f}%",
               help="S&P 500 ETF 20-day return — the benchmark all stocks are compared against")
    mc3.metric("QQQ 20-day Return", f"{result['qqq_20d']:+.1f}%",
               help="Nasdaq-100 ETF 20-day return — benchmark for tech stocks")
    strong = sum(1 for s in signals if s["predictive_score"] >= 50)
    mc4.metric("Setups Score ≥50", strong,
               help="Stocks with enough signal alignment to be worth researching")

    if result["spy_20d"] > 10:
        st.warning("⚠️ SPY is up more than 10% in 20 days — the market is extended. Fewer fresh breakout setups are normal. Focus on pullback and bounce setups rather than chasing breakouts.")
    elif result["spy_20d"] < -5:
        st.warning("⚠️ SPY is down more than 5% in 20 days — defensive market. Bounce and reversal setups carry higher risk. Reduce position sizes.")

    # ── Filter Controls ───────────────────────────────────────────────────────
    st.markdown("#### Results")
    f1, f2, f3 = st.columns([2, 2, 2])
    with f1:
        setup_options = ["All Setups"] + [f"{SETUP_LAYMAN[k]['emoji']} {SETUP_LAYMAN[k]['label']}" for k in SETUP_LAYMAN]
        sel_setup_label = st.selectbox("Filter by Setup Type", setup_options, key="pred_setup_filter")
        sel_setup = None if sel_setup_label == "All Setups" else list(SETUP_LAYMAN.keys())[setup_options.index(sel_setup_label) - 1]
    with f2:
        strategy_preset = st.selectbox("Strategy Preset", [
            "None", "CAN SLIM (O'Neil)", "SEPA Stage 2 (Minervini)", "High RS Leaders (RS > 75)"
        ], key="pred_strategy_preset")
    with f3:
        min_score_f = st.slider("Min Score", 0, 100, 0, 5, key="pred_min_score_filter")

    # Show setup explanation when filtered
    if sel_setup and sel_setup in SETUP_LAYMAN:
        info = SETUP_LAYMAN[sel_setup]
        st.info(f"**{info['emoji']} {info['label']}** — {info['plain']}\n\n💡 **What to do:** {info['action']}")

    visible = signals if sel_setup is None else [s for s in signals if s["setup_type"] == sel_setup]
    visible = [s for s in visible if s["predictive_score"] >= min_score_f]

    # Strategy preset filters
    if strategy_preset == "CAN SLIM (O'Neil)":
        # EMA cross or volume surge (momentum) + RS leader + near 52w high
        visible = [s for s in visible
                   if s["rs_vs_spy"] > 0
                   and s["volume_ratio"] >= 1.5
                   and any(sig["triggered"] for sig in s["signals"] if sig["name"] in ("EMA Cross", "MACD Cross", "Volume Surge"))]
        st.info("📘 **CAN SLIM filter:** RS Leader (outperforming SPY) + Volume ≥ 1.5× + Momentum signal (EMA/MACD/Volume cross). Based on William O'Neil's growth stock criteria.")
    elif strategy_preset == "SEPA Stage 2 (Minervini)":
        # Near recent high, RS leader, setup is not WATCHLIST
        visible = [s for s in visible
                   if s["rs_vs_spy"] > -5
                   and s["setup_type"] not in ("WATCHLIST", "BOUNCE")
                   and s["predictive_score"] >= 20]
        st.info("📗 **SEPA filter:** Non-WATCHLIST setup + RS ≥ -5% vs SPY (relative strength) + Score ≥ 20. Based on Mark Minervini's Stage 2 advancing criteria.")
    elif strategy_preset == "High RS Leaders (RS > 75)":
        visible = [s for s in visible if s["rs_vs_spy"] > 5]
        st.info("⭐ **RS Leaders filter:** Stocks outperforming SPY by 5%+ over 20 days. Leaders continue to lead in bull markets.")
    st.caption(f"{len(visible)} stocks match · expand any row for entry strategy, stop loss, and full signal breakdown")

    # ── Results Table ─────────────────────────────────────────────────────────
    if not visible:
        st.info("No stocks match this filter. Try 'All Setups' or run with a broader universe.")
        return

    # ── Visual overview ───────────────────────────────────────────────────
    vdf = pd.DataFrame([{
        "symbol": s_["symbol"], "score": s_["predictive_score"],
        "setup": SETUP_LAYMAN.get(s_["setup_type"], {}).get("label", s_["setup_type"]),
        "rsi": s_["rsi"], "rs_vs_spy": s_["rs_vs_spy"], "volume_ratio": max(float(s_["volume_ratio"]), 0.1),
    } for s_ in visible])
    pv1, pv2 = st.columns(2)
    with pv1:
        charts.top_ideas_bar(vdf, "symbol", "score", "setup", key="pred_top_bar", n=20,
                             title="Top 20 by predictive score")
    with pv2:
        fig = px.scatter(vdf, x="rs_vs_spy", y="rsi", size="volume_ratio", color="setup",
                         hover_name="symbol", hover_data={"score": True},
                         title="Strength vs SPY (x) and RSI (y) — bubble = volume ×",
                         labels={"rs_vs_spy": "20d return vs SPY %", "rsi": "RSI 14"})
        fig.add_hline(y=70, line_dash="dot", line_color=charts.RED, opacity=0.5)
        fig.add_hline(y=30, line_dash="dot", line_color=charts.GREEN, opacity=0.5)
        fig.add_vline(x=0, line_dash="dot", line_color=charts.GREY)
        charts.show(charts._layout(fig, height=max(300, 28 * min(len(vdf), 20) + 110)), "pred_scatter")

    hdr = st.columns([1, 1, 1.6, 1.2, 2, 0.8, 0.8, 1, 0.7])
    for col, label in zip(hdr, ["Symbol", "Price", "Setup Type", "Score", "Active Signals", "RSI", "Vol×", "vs SPY", "ADX"]):
        col.markdown(f"<small style='color:#888;font-weight:600'>{label}</small>", unsafe_allow_html=True)

    for sig in visible:
        setup  = sig["setup_type"]
        color  = SETUP_COLORS.get(setup, "#888888")
        score  = sig["predictive_score"]
        info   = SETUP_LAYMAN.get(setup, {})
        score_color = "#00e676" if score >= 70 else "#40c4ff" if score >= 45 else "#ffab40" if score >= 25 else "#888"

        st.divider()
        row = st.columns([1, 1, 1.6, 1.2, 2, 0.8, 0.8, 1, 0.7])

        row[0].markdown(f"**{sig['symbol']}**")
        chg_c = "#00e676" if sig["change_pct"] >= 0 else "#ff5252"
        row[1].markdown(f"${sig['price']:.2f}<br><small style='color:{chg_c}'>{sig['change_pct']:+.1f}%</small>", unsafe_allow_html=True)
        row[2].markdown(f"<span style='color:{color};font-weight:bold'>{info.get('emoji','')}&nbsp;{info.get('label', setup)}</span>", unsafe_allow_html=True)
        row[3].markdown(
            f"<span style='color:{score_color};font-weight:bold;font-size:16px'>{score}</span>"
            f"<span style='color:#555;font-size:11px'>/100</span>",
            unsafe_allow_html=True
        )
        top3 = [s["name"] for s in sig["signals"] if s["triggered"]][:3]
        row[4].markdown(
            " ".join(f"<span style='background:#1e3a2f;color:#00e676;padding:2px 6px;border-radius:4px;font-size:11px'>{t}</span>" for t in top3) or
            "<span style='color:#555'>No signals triggered</span>",
            unsafe_allow_html=True,
        )
        rsi_c = "#ff5252" if sig["rsi"] > 70 else "#ffab40" if sig["rsi"] < 35 else "#cccccc"
        row[5].markdown(f"<span style='color:{rsi_c};font-weight:bold'>{sig['rsi']:.0f}</span>", unsafe_allow_html=True)
        vr_c  = "#00e676" if sig["volume_ratio"] >= 2.0 else "#40c4ff" if sig["volume_ratio"] >= 1.5 else "#888"
        row[6].markdown(f"<span style='color:{vr_c}'>{sig['volume_ratio']:.1f}×</span>", unsafe_allow_html=True)
        spy_c = "#00e676" if sig["rs_vs_spy"] >= 0 else "#ff5252"
        row[7].markdown(f"<span style='color:{spy_c}'>{sig['rs_vs_spy']:+.1f}%</span>", unsafe_allow_html=True)
        adx_c = "#00e676" if sig["adx"] >= 25 else "#888"
        row[8].markdown(f"<span style='color:{adx_c}'>{sig['adx']:.0f}</span>", unsafe_allow_html=True)

        with st.expander(f"↕ Full analysis: {sig['symbol']} — {info.get('emoji','')} {info.get('label', setup)}", expanded=False):
            # Setup explanation
            if info:
                st.markdown(f"### What is happening with {sig['symbol']}?")
                st.markdown(f"> {info['plain']}")
                st.markdown(f"💡 **What to do:** {info['action']}")
                st.divider()

            # Entry strategy
            st.markdown(f"**📍 Entry Strategy:** {sig['entry_hint']}")

            # Trade levels with plain English
            st.markdown("#### Trade Levels (based on Average True Range)")
            d1, d2, d3 = st.columns(3)
            risk_pct  = ((sig["price"] - sig["stop_loss"]) / sig["price"] * 100)
            gain1_pct = ((sig["target_1r"] - sig["price"]) / sig["price"] * 100)
            gain2_pct = ((sig["target_2r"] - sig["price"]) / sig["price"] * 100)
            d1.metric("🛑 Stop Loss",  f"${sig['stop_loss']:.2f}", f"-{risk_pct:.1f}%",
                      help="Exit here if wrong. Keeps loss small. 1.5× average daily range below entry.")
            d2.metric("🎯 Target 1R",  f"${sig['target_1r']:.2f}", f"+{gain1_pct:.1f}%",
                      help="Take half profit here. Same distance above entry as stop is below.")
            d3.metric("🏆 Target 2R",  f"${sig['target_2r']:.2f}", f"+{gain2_pct:.1f}%",
                      help="Full target. 2× the risk. On $10k with 1% risk, that's $200 profit.")

            # Risk sizing hint
            account_risk = 100  # $10k × 1%
            risk_per_share = sig["price"] - sig["stop_loss"]
            max_shares = int(account_risk / risk_per_share) if risk_per_share > 0 else 0
            st.caption(f"💰 Position sizing: On a $10,000 account risking 1% ($100), you could buy ≈ **{max_shares} shares** with a stop at ${sig['stop_loss']:.2f}.")

            st.divider()

            # Signals breakdown
            active   = [s for s in sig["signals"] if s["triggered"]]
            inactive = [s for s in sig["signals"] if not s["triggered"]]

            if active:
                st.markdown(f"#### ✅ Active Signals ({len(active)} triggered)")
                for s in active:
                    age = ""
                    if s["bars_ago"] == 0: age = " *(fired today)*"
                    elif s["bars_ago"] > 0: age = f" *({s['bars_ago']} trading day{'s' if s['bars_ago']>1 else ''} ago)*"
                    st.markdown(f"**{s['name']}**{age} (+{s['points']} pts)")
                    st.markdown(f"&nbsp;&nbsp;&nbsp;&nbsp;{s['description']}")

            if inactive:
                st.markdown(f"#### ⬜ Not Yet Triggered ({len(inactive)} signals)")
                st.caption("These would raise the score further if they fired:")
                cols = st.columns(3)
                for i, s in enumerate(inactive):
                    cols[i % 3].markdown(f"— **{s['name']}** (+{s['points']} pts)")

            st.divider()
            st.caption(f"ADX {sig['adx']:.0f} · RSI {sig['rsi']:.0f} · Vol {sig['volume_ratio']:.1f}× · vs SPY {sig['rs_vs_spy']:+.1f}% · BB Width {sig['bb_width_pct']:.1f}%")
            if st.button(f"📈 Chart: {sig['symbol']}", key=f"pred_chart_{sig['symbol']}"):
                _render_inline_chart(sig["symbol"])

    # ── Signal Backtest (at bottom of predictive tab) ─────────────────────────
    st.divider()
    with st.expander("📊 Signal Historical Backtest — how accurate were these signals in the past?", expanded=False):
        _predictive_backtest_subtab()
