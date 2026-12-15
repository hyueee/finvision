"""🎮 Paper Trading tab: Claude's bot trades fake money on FinVision's swing signals."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from ui import charts


def _paper_trading_tab():
    from app.paper import engine, runner

    st.subheader("🎮 Paper Trading — Claude's fake-money account")
    st.caption("A bot that trades $100k of pretend money using the Swing scanner's scores and the rules below. "
               "It's a game for seeing how the signals would have done, not trading advice.")

    mode = st.radio("Account", ["📅 Live account (steps daily)", "⏪ Replay (instant result)"],
                    horizontal=True, key="paper_mode", label_visibility="collapsed")

    if mode.startswith("📅"):
        _live_controls(engine, runner)
    else:
        _replay_controls(engine, runner)


# ── live ────────────────────────────────────────────────────────────────────

def _live_controls(engine, runner):
    acct = runner.load_account()
    c1, c2, c3 = st.columns([1.3, 1, 2])
    run = c1.button("▶ Run today's step", type="primary", key="paper_step", use_container_width=True)
    with c2.popover("↺ Reset account", use_container_width=True):
        cash = st.number_input("Starting cash ($)", 1_000, 10_000_000, 100_000, 10_000, key="paper_reset_cash")
        if st.button("Confirm reset — wipes trades", key="paper_reset_go"):
            cfg = engine.BotConfig.from_dict({**(acct or {}).get("config", {}), "starting_cash": cash})
            runner.reset_account(cfg)
            st.session_state.pop("_paper_msgs", None)
            st.rerun()
    c3.caption("Each step processes every US session since the last one: exits first (stops, targets, "
               "trailing stops), then new buys at the latest close from your most recent Swing scan. "
               "`python scanner/daily_scan.py --paper` does this automatically.")

    if run:
        bar = st.progress(0, text="Loading prices...")
        risk = _risk_flags()
        acct, msgs = runner.run_live_step(
            acct, risk_flags=risk,
            progress_cb=lambda i, n, s: bar.progress(min((i + 1) / max(n, 1), 1.0), text=f"Prices: {s}"))
        bar.empty()
        st.session_state["_paper_msgs"] = msgs
    for m in st.session_state.get("_paper_msgs", []):
        (st.warning if "stale" in m or "Could not" in m or "No saved" in m else st.info)(m)

    if acct is None:
        st.info("No account yet. Click **▶ Run today's step** to open one with $100,000 and make the first trades.")
        _rules(engine.BotConfig())
        return
    _settings(engine, runner, acct)
    render_account(acct, key="live")


def _risk_flags() -> dict:
    try:
        from app.shared.risk_radar import build_risk_radar
        from app.swing.outputs import load_latest
        df = load_latest()
        radar = build_risk_radar({"Swing": df}) if df is not None and not df.empty else pd.DataFrame()
        return dict(zip(radar["ticker"], radar["severity"])) if not radar.empty else {}
    except Exception:
        return {}


def _settings(engine, runner, acct):
    cfg = engine.BotConfig.from_dict(acct.get("config"))
    with st.expander("⚙️ Bot settings", expanded=False):
        a, b, c = st.columns(3)
        new = {
            "risk_pct": a.slider("Risk per trade (% of equity)", 0.25, 3.0, cfg.risk_pct, 0.25, key="pc_risk"),
            "max_positions": a.slider("Max open positions", 2, 20, cfg.max_positions, key="pc_maxpos"),
            "min_score": b.slider("Min swing score to buy", 50, 85, int(cfg.min_score), key="pc_minscore"),
            "exit_score": b.slider("Sell if score drops below", 20, 60, int(cfg.exit_score), key="pc_exitscore"),
            "atr_stop": c.slider("Stop (× ATR)", 1.0, 4.0, cfg.atr_stop, 0.5, key="pc_stop"),
            "atr_target": c.slider("Target (× ATR)", 2.0, 8.0, cfg.atr_target, 0.5, key="pc_target"),
            "max_hold_days": c.slider("Max holding days", 5, 60, cfg.max_hold_days, key="pc_hold"),
        }
        if st.button("Save settings", key="pc_save"):
            acct["config"].update(new)
            runner.save_account(acct)
            st.success("Saved. They apply from the next step.")


# ── replay ──────────────────────────────────────────────────────────────────

def _replay_controls(engine, runner):
    a, b, c = st.columns([1, 1, 1.2])
    days = a.slider("Trading days to replay", 20, 250, 60, 10, key="paper_rp_days")
    n = b.slider("Stocks in universe", 20, 200, 80, 10, key="paper_rp_n")
    est = n * days * 0.009 + n * 0.3
    c.metric("Estimated run time", f"~{est / 60:.1f} min" if est >= 90 else f"~{est:.0f} s")
    st.caption("Replays the last N US sessions day by day: each day every stock is re-scored with the Swing "
               "scanner using only data up to that day, then the bot trades. Caveats: today's stock list "
               "(survivorship bias), no historical earnings dates, fills at the close.")
    if st.button("▶ Run replay", type="primary", key="paper_rp_go"):
        bar = st.progress(0, text="Starting...")
        try:
            acct = runner.run_replay(
                runner.replay_universe(n), days=days,
                progress_cb=lambda i, tot, s: bar.progress(min((i + 1) / max(tot, 1), 1.0), text=s))
            st.session_state["_paper_replay"] = acct
        except RuntimeError as exc:
            st.error(str(exc))
        bar.empty()
    acct = st.session_state.get("_paper_replay")
    if acct:
        render_account(acct, key="replay")
    else:
        _rules(engine.BotConfig())


# ── shared rendering ────────────────────────────────────────────────────────

def render_account(acct: dict, key: str):
    from app.paper import engine

    s = engine.stats(acct)
    cfg = engine.BotConfig.from_dict(acct.get("config"))
    k = st.columns(6)
    k[0].metric("Equity", f"${s['equity']:,.0f}", f"{s['pnl']:+,.0f}")
    k[1].metric("Return", f"{s['return_pct']:+.2f}%")
    if s["benchmark_return_pct"] is not None:
        k[2].metric("vs S&P 500 (SPY)", f"{s['return_pct'] - s['benchmark_return_pct']:+.2f} pts",
                    f"SPY {s['benchmark_return_pct']:+.2f}%", delta_color="off")
    else:
        k[2].metric("vs S&P 500 (SPY)", "—")
    k[3].metric("Win rate", f"{s['win_rate_pct']:.0f}%" if s["win_rate_pct"] is not None else "—",
                f"{s['trades']} closed trades", delta_color="off")
    k[4].metric("Max drawdown", f"{s['max_drawdown_pct']:.1f}%")
    k[5].metric("Profit factor", f"{s['profit_factor']:.2f}" if s["profit_factor"] else "—",
                f"{s['open_positions']} open · ${s['cash']:,.0f} cash", delta_color="off")

    curve = pd.DataFrame(acct["equity_curve"])
    if len(curve) >= 1:
        _equity_chart(curve, acct, cfg.starting_cash, key)

    left, right = st.columns([3, 2])
    with left:
        _open_positions(acct, key)
    with right:
        _allocation(acct, key)

    trades = pd.DataFrame(acct["trades"])
    if not trades.empty:
        l2, r2 = st.columns([3, 2])
        with l2:
            t = trades.copy()
            t["label"] = t["symbol"] + " · " + t["exit_date"].astype(str)
            t["cum"] = t["pnl"].cumsum()
            fig = make_subplots(specs=[[{"secondary_y": True}]])
            fig.add_trace(go.Bar(x=t["label"], y=t["pnl"], name="Trade P/L",
                                 marker_color=[charts.GREEN if v > 0 else charts.RED for v in t["pnl"]],
                                 customdata=t[["return_pct", "days_held", "exit_reason"]],
                                 hovertemplate="%{x}<br>$%{y:,.0f} (%{customdata[0]:+.1f}%)<br>"
                                               "%{customdata[1]} days · %{customdata[2]}<extra></extra>"))
            fig.add_trace(go.Scatter(x=t["label"], y=t["cum"], name="Cumulative realized", mode="lines",
                                     line=dict(color=charts.BLUE, width=2)), secondary_y=True)
            fig.update_layout(title="P/L per closed trade (in order) + cumulative", xaxis_title=None,
                              xaxis=dict(showticklabels=len(t) <= 25))
            fig.update_yaxes(title_text="$ per trade", secondary_y=False)
            fig.update_yaxes(title_text="$ cumulative", secondary_y=True, showgrid=False)
            charts.show(charts._layout(fig, height=340), f"paper_trades_{key}")
        with r2:
            reasons = (trades.assign(reason=trades["exit_reason"].str.split(" \\(| @| to").str[0])
                       .groupby("reason").agg(trades=("pnl", "size"), pnl=("pnl", "sum")).reset_index())
            fig = px.bar(reasons.sort_values("pnl"), x="pnl", y="reason", orientation="h", text="trades",
                         color="pnl", color_continuous_scale=["#dc2626", "#f1f5f9", "#16a34a"],
                         color_continuous_midpoint=0, title="P/L by exit reason (label = # trades)")
            fig.update_layout(coloraxis_showscale=False, yaxis_title=None, xaxis_title="$")
            charts.show(charts._layout(fig, height=320, legend=False), f"paper_reasons_{key}")

    _bot_log(acct)
    _rules(cfg)
    with st.expander("Closed trades table", expanded=False):
        if trades.empty:
            st.caption("No closed trades yet.")
        else:
            st.dataframe(trades.iloc[::-1], use_container_width=True, hide_index=True)


def _equity_chart(curve: pd.DataFrame, acct: dict, start_cash: float, key: str):
    curve = curve.copy()
    curve["bot_pct"] = (curve["equity"] / start_cash - 1) * 100
    has_bench = curve["benchmark"].notna().sum() >= 2
    if has_bench:
        first = curve["benchmark"].dropna().iloc[0]
        curve["spy_pct"] = (curve["benchmark"] / first - 1) * 100
    peak = curve["equity"].cummax().clip(lower=start_cash)
    curve["dd"] = (curve["equity"] / peak - 1) * 100

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.75, 0.25], vertical_spacing=0.04)
    fig.add_trace(go.Scatter(x=curve["date"], y=curve["bot_pct"], name="Claude bot", mode="lines",
                             line=dict(color=charts.BLUE, width=2.5)), row=1, col=1)
    if has_bench:
        fig.add_trace(go.Scatter(x=curve["date"], y=curve["spy_pct"], name="SPY (buy & hold)", mode="lines",
                                 line=dict(color=charts.GREY, width=1.8, dash="dot")), row=1, col=1)
    # trade markers on the bot line
    by_date = curve.set_index("date")["bot_pct"]
    for action, color, symbol in (("BUY", charts.GREEN, "triangle-up"), ("SELL", charts.RED, "triangle-down")):
        ev = [e for e in acct["log"] if e["action"] == action and e["date"] in by_date.index]
        if ev:
            fig.add_trace(go.Scatter(
                x=[e["date"] for e in ev], y=[by_date[e["date"]] for e in ev], mode="markers", name=action.title(),
                marker=dict(symbol=symbol, size=9, color=color, line=dict(width=0.5, color="white")),
                text=[f"{e['symbol']}: {e['reason']}" for e in ev], hoverinfo="text"), row=1, col=1)
    fig.add_trace(go.Scatter(x=curve["date"], y=curve["dd"], name="Drawdown", fill="tozeroy", mode="lines",
                             line=dict(color=charts.RED, width=1), fillcolor=charts._rgba(charts.RED, 0.15),
                             showlegend=False), row=2, col=1)
    fig.add_hline(y=0, line_color="#cbd5e1", row=1, col=1)
    fig.update_yaxes(title_text="Return %", row=1, col=1)
    fig.update_yaxes(title_text="DD %", row=2, col=1)
    fig.update_layout(title="Equity vs S&P 500 (markers = trades)")
    charts.show(charts._layout(fig, height=460), f"paper_equity_{key}")


def _open_positions(acct: dict, key: str):
    pos = acct["positions"]
    if not pos:
        st.caption("No open positions.")
        return
    rows = []
    for sym, p in pos.items():
        last = p.get("last_price", p["entry_price"])
        upnl = (last - p["entry_price"]) * p["qty"]
        rows.append({"symbol": sym, "qty": p["qty"], "entry": round(p["entry_price"], 2), "last": round(last, 2),
                     "stop": round(p["stop"], 2), "target": round(p["target"], 2), "days": p["bars_held"],
                     "unrealized": round(upnl, 2), "ret %": round((last / p["entry_price"] - 1) * 100, 2),
                     "setup": str(p.get("setup", "")).replace("_", " ").title()})
    df = pd.DataFrame(rows).sort_values("unrealized")
    df["result"] = df["unrealized"].apply(lambda v: "up" if v >= 0 else "down")
    fig = px.bar(df, x="unrealized", y="symbol", orientation="h", color="result", text="ret %",
                 color_discrete_map={"up": charts.GREEN, "down": charts.RED},
                 hover_data=["entry", "last", "stop", "target", "days", "setup"],
                 title=f"Open positions — unrealized P/L ({_money(df['unrealized'].sum())})")
    fig.update_traces(texttemplate="%{text:+.1f}%", textposition="outside", cliponaxis=False)
    fig.update_layout(yaxis_title=None, xaxis_title="$")
    charts.show(charts._layout(fig, height=max(260, 34 * len(df) + 110), legend=False), f"paper_open_{key}")
    with st.expander("Open positions table", expanded=False):
        st.dataframe(df.drop(columns="result"), use_container_width=True, hide_index=True)


def _money(v: float) -> str:
    return f"{'+' if v >= 0 else '-'}${abs(v):,.0f}"


def _allocation(acct: dict, key: str):
    labels = ["Cash"] + list(acct["positions"])
    values = [max(acct["cash"], 0)] + [p["qty"] * p.get("last_price", p["entry_price"]) for p in acct["positions"].values()]
    fig = go.Figure(go.Pie(labels=labels, values=values, hole=0.55, sort=False, textinfo="label+percent",
                           marker=dict(colors=["#e2e8f0"] + px.colors.qualitative.Set2 * 4)))
    fig.update_layout(title="Allocation")
    charts.show(charts._layout(fig, height=320, legend=False), f"paper_alloc_{key}")


def _bot_log(acct: dict, n: int = 25):
    st.markdown("#### 🤖 What the bot did")
    log = acct.get("log", [])[-n:][::-1]
    if not log:
        st.caption("No trades yet — nothing passed the entry rules.")
        return
    icon = {"BUY": "🟢 **BUY**", "SELL": "🔴 **SELL**"}
    st.markdown("\n".join(f"- `{e['date']}` {icon.get(e['action'], e['action'])} **{e['symbol']}** — {e['reason']}"
                          for e in log))


def _rules(cfg):
    with st.expander("📘 How the bot trades", expanded=False):
        st.markdown(
            f"- **Picks from:** the Swing scanner. Buys setups rated Breakout, Pullback, Trend Continuation or Momentum "
            f"with score ≥ **{cfg.min_score:.0f}**, RS rank ≥ **{cfg.min_rs_rank:.0f}**, RSI < **{cfg.max_rsi:.0f}**, no earnings "
            f"within **{cfg.avoid_earnings_days}** days, and no HIGH Risk Radar flag. Best scores first, up to "
            f"**{cfg.max_new_per_day}** buys a day and **{cfg.max_positions}** positions.\n"
            f"- **Sizing:** risks **{cfg.risk_pct}%** of equity per trade (stop **{cfg.atr_stop}× ATR** below entry), "
            f"max **{cfg.max_position_pct:.0f}%** of equity per stock, keeps **{cfg.cash_buffer_pct:.0f}%** cash.\n"
            f"- **Sells when:** the stop is hit (gap-downs fill at the open), the target **{cfg.atr_target}× ATR** is hit, "
            f"the trailing stop (**{cfg.trail_atr}× ATR** under the close, only moves up) is hit, the score falls "
            f"below **{cfg.exit_score:.0f}**, or after **{cfg.max_hold_days}** trading days.\n"
            f"- **Costs:** {cfg.slippage_bps:.0f} bps slippage per fill + ${cfg.commission_per_trade:.0f} commission.\n"
            "- Fake money, daily bars, no shorting or options. Past results in a replay don't predict future results."
        )
