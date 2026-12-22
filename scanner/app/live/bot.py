"""Claude's live paper-trading bot.

Capital: the bot trades its own budget (Params.capital_usd, default $5,000) and keeps its own books —
bot equity = capital + realised P/L of its closed trades + unrealised P/L of its open positions — so it
behaves the same whether the broker's paper balance is $5k (built-in simulator) or $1M (Moomoo/Webull).

Market hours (NY 9:30-16:00): every ~30 s it marks positions and manages exits; each new 5-minute bar it
looks for ORB / FADE entries on a liquid watchlist and, once a day, SWING entries from the latest Swing scan.
Guard rails: per-trade risk, max positions, max % per name, daily loss limit (halts and flattens intraday),
protect mode once the day's target is banked, and the pattern-day-trader limit (3 day trades per 5 sessions)
while capital is under $25k.

Every action is written to the decision log with a headline, the reasons, and the plan.
Off hours: closes the day's books, then studies (study.py).

PAPER ONLY. The brokers in brokers.py cannot reach a real account.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
import traceback

import numpy as np
import pandas as pd

from app.live import clock
from app.live.brokers import LIVE_DIR, LocalBroker, broker_errors, get_broker, yf_bars
from app.live import learning
from app.live.options import enrich, fill_price, hist_vol, pick_single, pick_spread, vol_check
from app.live.strategy import Params, daily_atr, option_budget, orb_signal, session_bars, size_stock, volume_baseline

STATE_PATH = os.path.join(LIVE_DIR, "bot.json")
CORE = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "TSLA", "AMD", "AVGO", "NFLX", "JPM", "XOM", "LLY", "COST"]
TICK_OPEN, TICK_CLOSED = 30, 300
PDT_THRESHOLD = 25_000
SMALL_ACCOUNT = {"capital_usd": 5000.0, "risk_per_trade_pct": 1.0, "max_positions": 4, "max_position_pct": 25.0,
                 "daily_loss_limit_pct": 3.0, "option_risk_pct": 2.0, "swing_risk_pct": 1.0, "pdt_guard": True}


def _now() -> str:
    return clock.now_ny().strftime("%Y-%m-%d %H:%M:%S")


def _m(v: float) -> str:
    return f"${v:,.2f}" if abs(v) < 1000 else f"${v:,.0f}"


class LiveBot:
    def __init__(self, path: str | None = None):
        self.path = path or STATE_PATH
        self.lock = threading.RLock()
        self.state = self._load()
        self.thread: threading.Thread | None = None
        self.stop_evt = threading.Event()
        self._bars: dict[str, tuple[float, pd.DataFrame]] = {}
        self._daily: dict[str, tuple[float, pd.DataFrame]] = {}
        self.status = "idle"
        self.last_tick = None
        self.last_error = None

    # ── persistence ──
    def _load(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as fh:
                st = json.load(fh)
        except (OSError, ValueError):
            st = {}
        st.setdefault("enabled", True)
        raw = st.get("params") or {}
        if raw and "capital_usd" not in raw:  # upgrade from the $1M version: small-account sizing
            raw.update(SMALL_ACCOUNT)
            st["needs_capital_reset"] = True
        if raw and "use_spreads" not in raw and raw.get("capital_usd", 0) < 25_000:  # options v2: 5% budget for small accounts
            raw["option_risk_pct"] = max(5.0, float(raw.get("option_risk_pct", 0)))
        st["params"] = Params.from_dict(raw).to_dict()
        for k, v in (("managed", {}), ("history", []), ("log", []), ("tuning", []), ("day", {}), ("journal", []), ("skips", {}), ("learning", {})):
            st.setdefault(k, v)
        st.setdefault("books", {"capital": st["params"]["capital_usd"], "realized": 0.0, "since": clock.trade_date()})
        return st

    def save(self):
        with self.lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self.state, fh, indent=1, default=str)
            os.replace(tmp, self.path)

    @property
    def params(self) -> Params:
        return Params.from_dict(self.state["params"])

    # ── decision log ──
    def log(self, kind: str, text: str, symbol: str | None = None, why: list[str] | None = None, plan: dict | None = None, **extra):
        with self.lock:
            e = {"time": _now(), "kind": kind, "text": text}
            if symbol:
                e["symbol"] = symbol
            if why:
                e["why"] = [w for w in why if w]
            if plan:
                e["plan"] = plan
            e.update(extra)
            self.state["log"].append(e)
            self.state["log"] = self.state["log"][-500:]

    def skip(self, symbol: str, reason: str, why: list[str] | None = None):
        """Log a signal the bot did NOT take, once per symbol/reason/day."""
        key = f"{clock.trade_date()}|{symbol}|{reason}"
        if key in self.state["skips"]:
            return
        self.state["skips"][key] = 1
        if len(self.state["skips"]) > 400:
            self.state["skips"] = dict(list(self.state["skips"].items())[-200:])
        self.log("skip", f"SKIPPED {symbol}: {reason}", symbol=symbol, why=why)

    # ── bot books ──
    def books(self, positions: dict | None = None) -> dict:
        """Bot equity = capital + realised P/L on its trades + unrealised P/L on its open positions."""
        b = self.state["books"]
        unreal, mv = 0.0, 0.0
        positions = positions or {}
        for key, m in self.state["managed"].items():
            for code in self._legs(key, m):
                pos = positions.get(code)
                if pos:
                    unreal += pos.unrealized
                    mv += pos.market_value
        equity = b["capital"] + b["realized"] + unreal
        return {"capital": b["capital"], "realized": round(b["realized"], 2), "unrealized": round(unreal, 2),
                "equity": round(equity, 2), "invested": round(mv, 2), "cash": round(equity - mv, 2), "since": b.get("since")}

    @staticmethod
    def _legs(key: str, m: dict) -> list[str]:
        if m.get("kind") == "spread":
            return [m["legs"]["long"], m["legs"]["short"]]
        return [key]

    def open_options(self) -> int:
        return sum(1 for m in self.state["managed"].values() if m.get("kind") in ("option", "spread"))

    def set_capital(self, capital: float, reason: str = "you changed it"):
        b = get_broker()
        self.state["books"] = {"capital": float(capital), "realized": 0.0, "since": clock.trade_date()}
        self.state["params"]["capital_usd"] = float(capital)
        self.state["day"] = {}
        local = isinstance(b, LocalBroker)
        if local:
            b.state = {"cash": float(capital), "start": float(capital), "positions": {}, "orders": []}
            b._save()
            self.state["managed"] = {}
        self.log("system", f"Capital set to {_m(capital)} ({reason}). Books restarted.",
                 why=["The bot sizes every trade from this budget and tracks its own P/L against it.",
                      "The built-in simulator account was reset to the same amount." if local
                      else f"The {b.name} paper account keeps its own balance; the bot only uses {_m(capital)} of it."])

    # ── lifecycle ──
    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stop_evt.clear()
        self.thread = threading.Thread(target=self._run, name="finvision-bot", daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_evt.set()

    def _run(self):
        b = get_broker()
        if self.state.pop("needs_capital_reset", False):
            self.set_capital(self.params.capital_usd, "switched to a small-account budget")
        self.log("system", f"Bot online · {b.name} paper broker · budget {_m(self.books()['equity'])}")
        while not self.stop_evt.is_set():
            try:
                self.tick()
                self.last_error = None
            except Exception as e:  # never let one bad tick kill the bot
                self.last_error = f"{type(e).__name__}: {e}"
                self.log("error", self.last_error, trace=traceback.format_exc()[-800:])
            self.save()
            # Wait in short slices against the wall clock: on Windows a long wait does not
            # count time the laptop spent asleep, which stalled the bot after a nap.
            deadline = time.time() + (TICK_OPEN if clock.is_open() else TICK_CLOSED)
            while not self.stop_evt.is_set() and time.time() < deadline:
                self.stop_evt.wait(min(5.0, max(0.0, deadline - time.time())))

    def tick(self):
        self.last_tick = _now()
        if not self.state.get("enabled", True):
            self.status = "paused"
            return
        if clock.is_open():
            self.status = "trading"
            self._trading_tick()
        else:
            self._closed_tick()

    # ── pattern-day-trader count ──
    def day_trades_last5(self) -> int:
        sessions = sorted({h["date"] for h in self.state["history"]} | {clock.trade_date()})[-5:]
        n = 0
        for t in self.state["journal"]:
            if t.get("playbook") == "SWING":
                continue
            opened, closed = str(t.get("opened", ""))[:10], str(t.get("time", ""))[:10]
            if opened and opened == closed and closed in sessions:
                n += 1
        return n

    def pdt_blocked(self, p: Params, equity: float) -> bool:
        return bool(p.pdt_guard and equity < PDT_THRESHOLD and self.day_trades_last5() >= 3)

    def _start_day(self, equity: float):
        d = clock.trade_date()
        if self.state["day"].get("date") == d:
            return
        p = self.params
        self.state["day"] = {"date": d, "start_equity": equity, "halted": False, "protect": False,
                             "swing_done": False, "trades": 0, "wins": 0, "realized": 0.0}
        small = p.pdt_guard and equity < PDT_THRESHOLD
        self.log("system", f"New session {d} · bot equity {_m(equity)} · target {_m(p.daily_target_usd)} "
                           f"({p.daily_target_usd / equity * 100:.1f}% of equity)",
                 why=[f"Max loss today: {_m(equity * p.daily_loss_limit_pct / 100)} ({p.daily_loss_limit_pct:g}%), then the bot stops and closes day trades.",
                      f"Risk per day trade: {_m(equity * p.risk_per_trade_pct / 100)} ({p.risk_per_trade_pct:g}% of equity).",
                      f"Day trades used in the last 5 sessions: {self.day_trades_last5()}/3 (PDT rule under $25k)." if small else "PDT rule not applicable."])

    def _trading_tick(self):
        b = get_broker()
        p = self.params
        positions = {x.symbol: x for x in b.positions()}
        bk = self.books(positions)
        self._start_day(bk["equity"])
        day = self.state["day"]
        day_pl = bk["equity"] - day["start_equity"]
        day["pl"], day["equity"] = round(day_pl, 2), bk["equity"]

        for sym, m in list(self.state["managed"].items()):  # forget orders the broker never filled
            if self._legs(sym, m)[0] not in positions and (time.time() - m.get("ts", 0)) > 180:
                self.state["managed"].pop(sym, None)
                self.log("system", f"{sym}: order not filled within 3 minutes, removed from the plan.", symbol=m.get("underlying"),
                         why=["Limit order didn't fill (price moved away). Not chasing it."])

        if not day["halted"] and day_pl <= -day["start_equity"] * p.daily_loss_limit_pct / 100:
            day["halted"] = True
            self.log("risk", f"Daily loss limit hit ({_m(day_pl)}). Closing day trades; no new entries today.",
                     why=[f"Loss reached {p.daily_loss_limit_pct:g}% of the day's starting equity.",
                          "Stopping after a bad day prevents revenge trading; swing positions keep their own stops."])
            for sym, m in list(self.state["managed"].items()):
                if m["playbook"] != "SWING":
                    self._close(b, sym, m, positions, "daily loss limit", "Risk rule: the day's loss limit was hit, so every day trade is closed.")
        if not day["protect"] and day_pl >= p.daily_target_usd:
            day["protect"] = True
            moved = [s for s, m in self.state["managed"].items() if m["playbook"] != "SWING" and m.get("kind") == "stock"]
            for s in moved:
                m = self.state["managed"][s]
                m["stop"] = max(m["stop"], m["entry"])
            self.log("target", f"Daily target reached (+{_m(day_pl)}). Protect mode on.",
                     why=["Today's goal is banked; the priority now is not giving it back.",
                          "No new day trades for the rest of the session.",
                          f"Stops moved to breakeven on: {', '.join(moved)}." if moved else "No open day trades to protect."])

        self._manage_exits(b, positions, p)
        mins = clock.minutes_since_open()
        if not day["halted"]:
            if not day["protect"] and p.orb_minutes + 5 <= mins <= p.entry_until_min:
                self._scan_intraday(b, bk, positions, p)
            if p.use_swing and not day["swing_done"] and mins >= 30:
                self._swing_entries(b, bk, positions, p)
                day["swing_done"] = True

    # ── exits ──
    EXIT_WHY = {
        "stop": "Price reached the stop: the setup failed. Cutting the loss at the planned size.",
        "target": "Price reached the profit target set at entry. Taking the planned gain.",
        "flat": "Day trade: closed before the bell so nothing is held overnight.",
        "otp": "Option gained enough to hit the take-profit rule. Locking it in before time decay or a reversal eats it.",
        "osl": "Option lost the maximum allowed. Exiting before the premium decays further.",
        "time": "Swing trade held for the maximum number of sessions without reaching target. Freeing the capital.",
        "stp": "Spread reached the take-profit share of its maximum gain. The last part of a spread's profit comes slowly and carries the most risk.",
        "ssl": "Spread lost the maximum allowed share of its cost. The move isn't happening; preserving the rest of the debit.",
        "ustop": "The stock itself broke the level that invalidates the trade idea, so the option position goes too.",
        "dte": "Close to expiry: time decay accelerates in the last week, so swing options are closed before it.",
    }

    def _record(self, key: str, m: dict, pnl: float, reason: str, why: str, entry_px: float, exit_px: float, qty: float, symbol_label: str):
        d = self.state["day"]
        d["trades"] = d.get("trades", 0) + 1
        d["wins"] = d.get("wins", 0) + (1 if pnl > 0 else 0)
        d["realized"] = round(d.get("realized", 0) + pnl, 2)
        self.state["books"]["realized"] = round(self.state["books"].get("realized", 0) + pnl, 2)
        risk = m.get("risk_usd") or 0
        r_mult = pnl / risk if risk else None
        self.state["journal"].append({"time": _now(), "symbol": symbol_label, "underlying": m.get("underlying", key), "kind": m.get("kind", "stock"),
                                      "instrument": learning.instrument(m), "playbook": m.get("playbook", "?"), "qty": qty,
                                      "entry": round(entry_px, 4), "exit": round(exit_px, 4), "pnl": round(pnl, 2),
                                      "r": round(r_mult, 2) if r_mult is not None else None, "reason": reason, "why": why,
                                      "intent": m.get("intent"), "entry_why": m.get("why"), "opened": m.get("opened"), "rvol": m.get("rvol")})
        self.state["journal"] = self.state["journal"][-2000:]
        self.state["managed"].pop(key, None)
        self.log("sell", f"CLOSE {symbol_label} @ {exit_px:.2f} · {reason} · P/L {pnl:+,.2f}" + (f" ({r_mult:+.1f}R)" if r_mult is not None else ""),
                 symbol=m.get("underlying", key), why=[why, f"Opened at {entry_px:.2f}. Plan at entry: {m.get('intent', 'n/a')}"])
        learning.on_close(self, m, r_mult, pnl)

    def _close(self, b, key: str, m: dict, positions: dict, reason: str, why: str):
        """Close a managed position (shares, single option, or both legs of a spread)."""
        if m.get("kind") == "spread":
            lo, sh = m["legs"]["long"], m["legs"]["short"]
            q = b.option_quotes([lo, sh])
            if lo not in q or sh not in q:
                self.log("error", f"No quotes for {m['label']} legs; will retry", symbol=m["underlying"])
                return
            px_lo, px_sh = fill_price(q[lo], "SELL"), fill_price(q[sh], "BUY")
            r1 = b.sell(lo, m["qty"], px_lo, kind="option", reason=reason[:60])
            if not r1.get("ok"):
                self.log("error", f"Close {m['label']} long leg failed: {r1.get('error')}", symbol=m["underlying"])
                return
            if m.get("short_open", True):
                r2 = b.buy(sh, m["qty"], px_sh, kind="option", underlying=m["underlying"], reason=reason[:60])
                if not r2.get("ok"):
                    self.log("error", f"Buy-to-close {sh} failed: {r2.get('error')}. Check the broker.", symbol=m["underlying"])
            net = px_lo - (px_sh if m.get("short_open", True) else 0)
            pnl = (net - m["debit"]) * 100 * m["qty"] - 2 * 0.65 * m["qty"]
            self._record(key, m, pnl, reason, why, m["debit"], net, m["qty"], m["label"])
            return
        pos = positions.get(key)
        if not pos:
            return
        price = pos.price
        if pos.kind == "option":
            q = b.option_quotes([key]).get(key)
            price = fill_price(q, "SELL") if q else pos.price
        r = b.sell(key, pos.qty, price, kind=pos.kind, reason=reason[:60])
        if not r.get("ok"):
            self.log("error", f"Sell {key} failed: {r.get('error')}", symbol=pos.underlying)
            return
        pnl = (price - pos.avg_cost) * pos.qty * pos.multiplier
        self._record(key, m, pnl, reason, why, pos.avg_cost, price, pos.qty, m.get("label", key))

    def _exit(self, b, pos, reason: str, why: str):  # kept for callers that hold a Position
        m = self.state["managed"].get(pos.symbol)
        if m:
            self._close(b, pos.symbol, m, {pos.symbol: pos}, reason, why)

    def _manage_exits(self, b, positions: dict, p: Params):
        mtc = clock.minutes_to_close()
        und_q = None
        for key, m in list(self.state["managed"].items()):
            pb, kind = m["playbook"], m.get("kind", "stock")
            intraday = pb != "SWING"
            if kind in ("option", "spread"):
                if und_q is None:
                    und_q = b.quotes(list({x["underlying"] for x in self.state["managed"].values() if x.get("kind") in ("option", "spread")}))
                spot = (und_q.get(m["underlying"]) or {}).get("price")
                if kind == "spread":
                    q = b.option_quotes([m["legs"]["long"], m["legs"]["short"]])
                    if len(q) < 2:
                        continue
                    value = fill_price(q[m["legs"]["long"]], "SELL") - fill_price(q[m["legs"]["short"]], "BUY")
                    gain = (value - m["debit"]) * 100 * m["qty"]
                    m["mark"], m["unrealized"] = round(value, 2), round(gain, 2)
                    if gain >= m["max_gain"] * m["qty"] * p.spread_take_profit_pct / 100:
                        self._close(b, key, m, positions, f"spread take-profit ({gain:+,.0f})", self.EXIT_WHY["stp"])
                        continue
                    if gain <= -m["debit"] * 100 * m["qty"] * p.spread_stop_pct / 100:
                        self._close(b, key, m, positions, f"spread stop ({gain:+,.0f})", self.EXIT_WHY["ssl"])
                        continue
                else:
                    pos = positions.get(key)
                    if not pos:
                        continue
                    chg = (pos.price / pos.avg_cost - 1) * 100 if pos.avg_cost else 0
                    if chg >= p.option_take_profit_pct:
                        self._close(b, key, m, positions, f"option take-profit {chg:+.0f}%", self.EXIT_WHY["otp"])
                        continue
                    if chg <= -p.option_stop_pct:
                        self._close(b, key, m, positions, f"option stop {chg:+.0f}%", self.EXIT_WHY["osl"])
                        continue
                us = m.get("underlying_stop")
                if spot and us and ((m.get("side", "LONG") == "LONG" and spot <= us) or (m.get("side") == "SHORT" and spot >= us)):
                    self._close(b, key, m, positions, f"{m['underlying']} hit {us:.2f}", self.EXIT_WHY["ustop"])
                elif intraday and mtc <= 10:
                    self._close(b, key, m, positions, "flat before close", self.EXIT_WHY["flat"])
                elif not intraday and m.get("expiry") and (pd.Timestamp(m["expiry"]) - pd.Timestamp(clock.trade_date())).days <= 7:
                    self._close(b, key, m, positions, "7 days to expiry", self.EXIT_WHY["dte"])
                elif not intraday and self._held_sessions(m) >= p.swing_max_days:
                    self._close(b, key, m, positions, f"time stop {p.swing_max_days} sessions", self.EXIT_WHY["time"])
                continue
            pos = positions.get(key)
            if not pos:
                continue
            px = pos.price
            if intraday and mtc <= 10:
                self._close(b, key, m, positions, "flat before close", self.EXIT_WHY["flat"])
            elif px <= m["stop"]:
                self._close(b, key, m, positions, f"stop {m['stop']:.2f}", self.EXIT_WHY["stop"])
            elif px >= m["target"]:
                self._close(b, key, m, positions, f"target {m['target']:.2f}", self.EXIT_WHY["target"])
            elif pb == "SWING":
                if self._held_sessions(m) >= p.swing_max_days:
                    self._close(b, key, m, positions, f"time stop {p.swing_max_days} sessions", self.EXIT_WHY["time"])
                elif px > m["entry"] + m.get("risk", 0) and m["stop"] < m["entry"]:
                    m["stop"] = m["entry"]
                    self.log("adjust", f"{key}: stop raised to breakeven {m['entry']:.2f}", symbol=key,
                             why=["Trade is up more than 1R, so the worst case is now a scratch, not a loss."])

    def _held_sessions(self, m: dict) -> int:
        opened = pd.Timestamp(m.get("opened", _now())).normalize()
        return int(np.busday_count(opened.date(), pd.Timestamp(clock.trade_date()).date()))

    # ── entries ──
    def watchlist(self) -> list[str]:
        syms = list(CORE)
        for kind in ("intraday", "swing"):
            try:
                import importlib
                df = importlib.import_module(f"app.{kind}.outputs").load_latest()
                if df is not None and len(df):
                    df = df.sort_values("total_score", ascending=False)
                    syms += [s for s in df["symbol"].astype(str).head(25) if not s.endswith(".KL")]
            except Exception:
                pass
        return list(dict.fromkeys(syms))[:45]

    def _intraday_bars(self, sym: str) -> pd.DataFrame:
        hit = self._bars.get(sym)
        if hit and time.time() - hit[0] < 60:
            return hit[1]
        df = yf_bars(sym, "5m")
        self._bars[sym] = (time.time(), df)
        return df

    def _daily_bars(self, sym: str) -> pd.DataFrame:
        hit = self._daily.get(sym)
        if hit and time.time() - hit[0] < 6 * 3600:
            return hit[1]
        from app.shared.data_sources import get_daily_history
        df = get_daily_history(sym, period="60d")
        self._daily[sym] = (time.time(), df)
        return df

    def _scan_intraday(self, b, bk: dict, positions: dict, p: Params):
        from concurrent.futures import ThreadPoolExecutor
        syms = [s for s in self.watchlist() if s not in positions and not any(m.get("underlying") == s for m in self.state["managed"].values())]
        with ThreadPoolExecutor(max_workers=12) as pool:
            bars = dict(zip(syms, pool.map(lambda s: _try(self._intraday_bars, s), syms)))
        spy = bars.get("SPY")
        if spy is None or spy.empty:
            spy = _try(self._intraday_bars, "SPY")
        spy_chg = 0.0
        if spy is not None and not spy.empty:
            sd = session_bars(spy, spy.index[-1].tz_convert("America/New_York").date())
            if len(sd):
                spy_chg = (float(sd["Close"].iloc[-1]) / float(sd["Open"].iloc[0]) - 1) * 100
        today = clock.now_ny().date()
        signals = []
        for sym, df in bars.items():
            if df is None or df.empty or sym == "SPY":
                continue
            idx = df.index.tz_convert("America/New_York")
            day = session_bars(df, today)
            if len(day) < 3:
                continue
            last_bar = str(day.index[-1])
            if self.state.setdefault("seen", {}).get(sym) == last_bar:
                continue
            self.state["seen"][sym] = last_bar
            base = volume_baseline(df[idx.date < today])
            atr = daily_atr(_try(self._daily_bars, sym))
            sig = orb_signal(day, base, atr, p, 5, spy_chg)
            if not sig:
                continue
            if float(day["Close"].iloc[-1]) * float(day["Volume"].mean()) * 78 < 20e6:
                self.skip(sym, "too illiquid for a day trade", ["Estimated daily dollar volume under $20M: spreads too wide."])
                continue
            sig["spy_chg"] = spy_chg
            signals.append((sym, sig))
        signals.sort(key=lambda x: -(x[1]["rvol"] or 0))
        for sym, sig in signals:
            what = f"{'Breakout' if sig['side'] == 'LONG' else 'Breakdown'} on {sig['rvol']:.1f}x volume"
            if len(self.state["managed"]) >= p.max_positions:
                self.skip(sym, f"already at max {p.max_positions} positions", [f"{what}, but the position limit keeps risk spread out."])
                continue
            if self.pdt_blocked(p, bk["equity"]):
                self.skip(sym, "pattern-day-trader limit (3 day trades in 5 sessions)",
                          [f"{what}.", "Accounts under $25k may only make 3 same-day round trips per 5 sessions.",
                           "Day trades resume once an older one rolls out of the 5-session window; swing entries continue."])
                continue
            self._enter(b, bk, sym, sig, p, "ORB" if sig["side"] == "LONG" else "FADE")
            bk = self.books({x.symbol: x for x in b.positions()})

    def _signal_why(self, sym: str, sig: dict, p: Params) -> list[str]:
        long = sig["side"] == "LONG"
        t = pd.Timestamp(sig["bar_time"]).strftime("%H:%M")
        return [
            f"{t}: {sym} closed {'above' if long else 'below'} its first-{p.orb_minutes}-minute range "
            f"({sig['or_high']:.2f} high / {sig['or_low']:.2f} low).",
            f"Volume is {sig['rvol']:.1f}x normal for this time of day: real participation, not drift.",
            f"Price {sig['entry']:.2f} is {'above' if long else 'below'} VWAP {sig['vwap']:.2f}: "
            f"{'buyers' if long else 'sellers'} control the session.",
            f"S&P 500 (SPY) {sig.get('spy_chg', 0):+.2f}% today.",
        ]

    def _try_option(self, b, bk: dict, sym: str, side: str, spot: float, target: float, und_stop: float, playbook: str,
                    min_dte: int, max_dte: int, why: list[str], rvol: float | None, intraday: bool) -> str:
        """Open a debit spread (preferred) or a single option. Returns 'opened', or the reason it didn't."""
        p = self.params
        kind = "C" if side == "LONG" else "P"
        inst = ("call" if kind == "C" else "put")
        if self.open_options() >= p.max_open_options:
            return f"already holding {p.max_open_options} option positions"
        w_sp = learning.weight(self, f"{playbook}:{inst}_spread")
        w_single = learning.weight(self, f"{playbook}:{inst}")
        budget = option_budget(bk["equity"], p, bk["cash"])
        chain = _try(b.option_chain, sym, min_dte, max_dte) or []
        if not chain:
            return "no option chain"
        enrich(chain, spot)
        dly = _try(self._daily_bars, sym)
        hv = hist_vol(dly["Close"].to_numpy()) if dly is not None and len(dly) > 21 else None
        ev = _try(_event, sym) or {}
        ok, vol_note = vol_check(chain, spot, hv, p.iv_hv_max, ev.get("days_to_earnings"), max_dte)
        if not ok:
            return vol_note
        greeks = "Moomoo Greeks" if any(o.get("greeks_source") == "moomoo" for o in chain) else "Black-Scholes delta from implied vol"
        if p.use_spreads and w_sp > 0:
            sp = pick_spread(chain, kind, target, min_dte, max_dte, budget * w_sp, p.spread_min_rr)
            if sp:
                qty = int((budget * w_sp) // sp["max_loss"])
                if qty >= 1:
                    return self._open_spread(b, sym, side, sp, qty, und_stop, playbook, why + [vol_note.capitalize() + ".", f"Strike choice uses {greeks}."], rvol, intraday, w_sp)
        if w_single > 0:
            o = pick_single(chain, kind, min_dte, max_dte, budget * w_single)
            if o:
                qty = int((budget * w_single) // (fill_price(o, "BUY") * 100))
                if qty >= 1:
                    return self._open_single(b, sym, side, o, qty, und_stop, playbook, why + [vol_note.capitalize() + ".", f"Delta {o['adelta']:.2f} ({greeks})."], rvol, intraday, w_single)
        return f"no {inst} or {inst} spread fits the {_m(budget)} option budget with a tight bid/ask spread"

    def _open_spread(self, b, sym, side, sp, qty, und_stop, playbook, why, rvol, intraday, w) -> str:
        lo, sh = sp["long"], sp["short"]
        inst = "call" if lo["type"] == "C" else "put"
        px_lo, px_sh = fill_price(lo, "BUY"), fill_price(sh, "SELL")
        r1 = b.buy(lo["code"], qty, px_lo, kind="option", underlying=sym, reason=f"{playbook} {inst} spread long")
        if not r1.get("ok"):
            return f"long leg rejected: {r1.get('error')}"
        r2 = b.sell(sh["code"], qty, px_sh, kind="option", reason=f"{playbook} {inst} spread short")
        label = f"{sym} {sp['expiry']} {lo['strike']:g}/{sh['strike']:g} {inst} spread"
        intent = (f"{'Bullish' if side == 'LONG' else 'Bearish'} {inst} spread: profits if {sym} moves past the breakeven {sp['breakeven']:.2f} "
                  f"toward {sh['strike']:g}. Exit at {self.params.spread_take_profit_pct:g}% of max gain, after losing {self.params.spread_stop_pct:g}% "
                  f"of the cost, if {sym} crosses {und_stop:.2f}, " + ("or before the close." if intraday else "or 7 days before expiry."))
        plan = {"instrument": label, "contracts": qty, "debit": sp["debit"], "cost": round(sp["max_loss"] * qty, 2),
                "max_loss": round(sp["max_loss"] * qty, 2), "max_gain": round(sp["max_gain"] * qty, 2), "reward_risk": sp["reward_risk"],
                "breakeven": sp["breakeven"], "stop": f"{sym} {und_stop:.2f} / -{self.params.spread_stop_pct:g}%",
                "exit": "take-profit, stop, close" if intraday else "take-profit, stop, 7 DTE, time stop", "intent": intent}
        m = {"playbook": playbook, "kind": "spread", "underlying": sym, "side": side, "legs": {"long": lo["code"], "short": sh["code"]},
             "qty": qty, "debit": sp["debit"], "max_gain": sp["max_gain"], "risk_usd": sp["max_loss"] * qty, "expiry": sp["expiry"],
             "underlying_stop": und_stop, "label": label, "opened": _now(), "ts": time.time(), "intent": intent, "plan": plan,
             "why": why, "rvol": rvol, "short_open": bool(r2.get("ok")), "size_weight": w}
        if not r2.get("ok"):  # broker refused the short leg: run it as a single long option
            m.update({"kind": "option", "label": lo["code"], "risk_usd": px_lo * 100 * qty})
            self.state["managed"][lo["code"]] = m
            self.log("buy", f"BUY {qty} {sym} {lo['strike']:g} {inst} ({lo['expiry']}) @ {px_lo:.2f} · {playbook} (short leg refused)", symbol=sym,
                     why=why + [f"The broker rejected selling the {sh['strike']:g} leg ({r2.get('error')}), so this is a plain {inst}."], plan=plan)
            return "opened"
        self.state["managed"][f"SPREAD:{lo['code']}|{sh['code']}"] = m
        self.log("buy", f"OPEN {qty}x {label} @ {sp['debit']:.2f} debit · {playbook} · max loss {_m(sp['max_loss'] * qty)}, max gain {_m(sp['max_gain'] * qty)}",
                 symbol=sym, why=why + [f"A spread costs less than the {inst} alone and caps the loss at the debit; it pays {sp['reward_risk']:.1f}x its cost if {sym} reaches {sh['strike']:g}."]
                 + ([f"Size x{w:g} from recent results of this strategy."] if w != 1 else []), plan=plan)
        return "opened"

    def _open_single(self, b, sym, side, o, qty, und_stop, playbook, why, rvol, intraday, w) -> str:
        inst = "call" if o["type"] == "C" else "put"
        px = fill_price(o, "BUY")
        r = b.buy(o["code"], qty, px, kind="option", underlying=sym, reason=f"{playbook} {inst}")
        if not r.get("ok"):
            return f"order rejected: {r.get('error')}"
        cost = px * 100 * qty
        intent = (f"{'Bullish' if side == 'LONG' else 'Bearish'} {inst}: exit at +{self.params.option_take_profit_pct:g}% / -{self.params.option_stop_pct:g}%, "
                  f"if {sym} crosses {und_stop:.2f}, " + ("or before the close." if intraday else "or 7 days before expiry."))
        plan = {"instrument": f"{sym} {o['expiry']} {o['strike']:g} {inst}", "contracts": qty, "premium": px, "cost": round(cost, 2),
                "max_loss": round(cost * self.params.option_stop_pct / 100, 2), "take_profit": f"+{self.params.option_take_profit_pct:g}%",
                "stop": f"-{self.params.option_stop_pct:g}% / {sym} {und_stop:.2f}", "exit": "take-profit, stop, close" if intraday else "take-profit, stop, 7 DTE",
                "intent": intent}
        self.state["managed"][o["code"]] = {"playbook": playbook, "kind": "option", "underlying": sym, "side": side, "entry": px, "stop": 0, "target": 0,
                                            "expiry": o["expiry"], "underlying_stop": und_stop, "label": o["code"], "opened": _now(), "ts": time.time(),
                                            "risk_usd": cost * self.params.option_stop_pct / 100, "intent": intent, "plan": plan, "why": why, "rvol": rvol,
                                            "size_weight": w}
        self.log("buy", f"BUY {qty} {sym} {o['strike']:g} {inst} ({o['expiry']}) @ {px:.2f} · {playbook}", symbol=sym,
                 why=why + ["No spread fit, so a single option near 0.6 delta; the loss is capped by the stop rule."], plan=plan)
        return "opened"

    def _enter(self, b, bk: dict, sym: str, sig: dict, p: Params, playbook: str):
        why = self._signal_why(sym, sig, p)
        if p.use_options and (sig["side"] == "SHORT" or sig["conviction"]):
            res = self._try_option(b, bk, sym, sig["side"], sig["entry"], sig["target"], sig["stop"], playbook,
                                   p.option_min_dte, p.option_max_dte, why, sig.get("rvol"), True)
            if res == "opened":
                return
            self.skip(sym, f"option not taken: {res}", why[:2])
            if sig["side"] == "SHORT":
                return  # no stock shorting
        w = learning.weight(self, f"{playbook}:stock")
        if w <= 0:
            self.skip(sym, f"{playbook} on shares is paused by the learning rules", ["Recent trades in this strategy lost money; it resumes after the pause."])
            return
        qty = size_stock(bk["equity"], sig["entry"], sig["stop"], p.risk_per_trade_pct * w, p.max_position_pct, bk["cash"])
        if qty <= 0:
            self.skip(sym, "position size rounds to 0 shares",
                      [f"Risk budget {_m(bk['equity'] * p.risk_per_trade_pct * w / 100)} vs {sig['entry'] - sig['stop']:.2f}/share risk,"
                       f" capped at {p.max_position_pct:g}% of equity ({_m(bk['equity'] * p.max_position_pct / 100)})."])
            return
        risk_ps = sig["entry"] - sig["stop"]
        intent = f"Ride the breakout to {p.target_r:g}R ({sig['target']:.2f}); day trade, closed by 15:50 at the latest."
        r = b.buy(sym, qty, sig["entry"], reason=f"{playbook} rvol {sig['rvol']:.1f}")
        if r.get("ok"):
            plan = {"shares": qty, "entry": round(sig["entry"], 2), "stop": round(sig["stop"], 2), "stop_basis": sig.get("stop_basis"),
                    "target": round(sig["target"], 2), "risk_usd": round(qty * risk_ps, 2), "reward_usd": round(qty * risk_ps * p.target_r, 2),
                    "position_usd": round(qty * sig["entry"], 2), "exit": "stop, target, or 15:50 flat", "intent": intent}
            self.state["managed"][sym] = {"playbook": playbook, "kind": "stock", "underlying": sym, "side": "LONG", "entry": sig["entry"],
                                          "stop": sig["stop"], "target": sig["target"], "risk": risk_ps, "risk_usd": qty * risk_ps,
                                          "opened": _now(), "ts": time.time(), "intent": intent, "plan": plan, "why": why, "rvol": sig.get("rvol"),
                                          "size_weight": w}
            self.log("buy", f"BUY {qty} {sym} @ {sig['entry']:.2f} · {playbook} · risk {_m(qty * risk_ps)} to make {_m(qty * risk_ps * p.target_r)}",
                     symbol=sym, why=why + [f"Stop {sig['stop']:.2f} ({sig.get('stop_basis')}): below it the breakout has failed."]
                     + ([f"Size x{w:g} from this strategy's recent results."] if w != 1 else []), plan=plan)
        else:
            self.log("error", f"Buy {sym} failed: {r.get('error')}", symbol=sym)

    def _swing_entries(self, b, bk: dict, positions: dict, p: Params):
        import importlib
        try:
            df = importlib.import_module("app.swing.outputs").load_latest()
        except Exception:
            return
        if df is None or df.empty:
            self.log("info", "No Swing scan on file yet: run Scanners → Swing to feed swing entries.")
            return
        top = df.sort_values("total_score", ascending=False)
        best = float(top["total_score"].iloc[0]) if len(top) else 0
        df = top[top["total_score"] >= p.swing_min_score].head(10)
        if df.empty:
            self.log("info", f"No swing entries today: best Swing-scan score is {best:.0f}, below the {p.swing_min_score:.0f} bar.",
                     why=["Only high-conviction swing setups are held overnight."])
            return
        quotes = b.quotes(list(df["symbol"].astype(str)))
        for _, r in df.iterrows():
            sym = str(r["symbol"])
            if sym.endswith(".KL") or sym in positions or sym in self.state["managed"]:
                continue
            if len(self.state["managed"]) >= p.max_positions:
                self.skip(sym, f"already at max {p.max_positions} positions")
                break
            q = quotes.get(sym)
            if not q or q["price"] <= q["prev_close"]:
                self.skip(sym, "swing candidate is down today", [f"Score {r['total_score']:.0f}, but waiting for the day to confirm the trend before buying."])
                continue
            atr = daily_atr(_try(self._daily_bars, sym))
            if not (atr and math.isfinite(atr)):
                continue
            entry, stop = q["price"], q["price"] - 2 * atr
            setup = str(r.get("setup_bucket", "") or "").replace("_", " ").title()
            base_why = [f"Swing scan score {r['total_score']:.0f}/100{f' ({setup})' if setup else ''}, above the {p.swing_min_score:.0f} bar.",
                        f"Up {q['change_pct']:+.2f}% today: the trend is confirming, not fading.",
                        f"Daily ATR {atr:.2f}: invalidation 2 ATR below ({stop:.2f}), target 4 ATR above ({entry + 4 * atr:.2f})."]
            if p.use_options and p.swing_options:
                res = self._try_option(b, bk, sym, "LONG", entry, entry + 4 * atr, stop, "SWING", p.swing_opt_min_dte, p.swing_opt_max_dte,
                                       base_why + ["Held overnight, so it doesn't use a day trade (PDT)."], None, False)
                if res == "opened":
                    bk = self.books({x.symbol: x for x in b.positions()})
                    continue
                self.skip(sym, f"swing option not taken: {res}", ["Falling back to shares."])
            w = learning.weight(self, "SWING:stock")
            if w <= 0:
                continue
            qty = size_stock(bk["equity"], entry, stop, p.swing_risk_pct * w, p.max_position_pct, bk["cash"])
            if qty <= 0:
                self.skip(sym, "swing size rounds to 0 shares", [f"Price {entry:.2f} too high for a {p.max_position_pct:g}% position of {_m(bk['equity'])}."])
                continue
            intent = f"Hold up to {p.swing_max_days} sessions for 2x the stop distance ({entry + 4 * atr:.2f}); stop moves to breakeven after +1R."
            res = b.buy(sym, qty, entry, reason=f"SWING score {r['total_score']:.0f}")
            if res.get("ok"):
                plan = {"shares": qty, "entry": round(entry, 2), "stop": round(stop, 2), "stop_basis": "2x daily ATR", "target": round(entry + 4 * atr, 2),
                        "risk_usd": round(qty * 2 * atr, 2), "reward_usd": round(qty * 4 * atr, 2), "position_usd": round(qty * entry, 2),
                        "exit": f"stop, target, or {p.swing_max_days} sessions", "intent": intent}
                why = base_why
                self.state["managed"][sym] = {"playbook": "SWING", "kind": "stock", "underlying": sym, "side": "LONG", "entry": entry,
                                              "stop": stop, "target": entry + 4 * atr, "risk": 2 * atr, "risk_usd": qty * 2 * atr,
                                              "opened": _now(), "ts": time.time(), "intent": intent, "plan": plan, "why": why}
                self.log("buy", f"BUY {qty} {sym} @ {entry:.2f} · SWING · risk {_m(qty * 2 * atr)}", symbol=sym, why=why, plan=plan)
                bk = self.books({x.symbol: x for x in b.positions()})

    # ── after hours ──
    def _closed_tick(self):
        day = self.state["day"]
        today = clock.trade_date()
        st = clock.session()
        self.status = "sleeping"
        if day.get("date") and not day.get("closed") and (day["date"] != today or st["state"] == "CLOSED"):
            try:
                eq = self.books({x.symbol: x for x in get_broker().positions()})["equity"]
            except Exception:
                eq = day.get("equity", day.get("start_equity", 0))
            pl = round(eq - day.get("start_equity", eq), 2)
            tgt = self.params.daily_target_usd
            self.state["history"].append({"date": day["date"], "pl": pl, "equity": round(eq, 2), "trades": day.get("trades", 0),
                                          "wins": day.get("wins", 0), "target": tgt, "hit_target": pl >= tgt})
            self.state["history"] = self.state["history"][-750:]
            day["closed"] = True
            self.log("system", f"Session {day['date']} closed · P/L {pl:+,.2f} vs target {_m(tgt)} · {day.get('trades', 0)} trades · equity {_m(eq)}",
                     why=[f"{day.get('wins', 0)} of {day.get('trades', 0)} closed trades were winners." if day.get("trades") else "No trades closed today.",
                          "Next: overnight study of recent sessions to check whether the rules still work."])
        key = day.get("date") or today
        if st["state"] == "CLOSED" and self.state.get("last_study") != key:
            self.status = "studying"
            self.state["last_study"] = key
            self.save()
            from app.live.study import nightly_study
            nightly_study(self)
            self.status = "sleeping"

    # ── snapshot for the UI ──
    def snapshot(self) -> dict:
        b = get_broker()
        try:
            acct = b.account()
            raw = b.positions()
            pmap = {x.symbol: x for x in raw}
            pos = [x.as_dict() for x in raw]
            acct_d = {"cash": round(acct.cash, 2), "equity": round(acct.equity, 2), "buying_power": round(acct.buying_power, 2)}
        except Exception as e:
            acct_d, pos, pmap = {"error": str(e)}, [], {}
        legs_of = {}
        for k, m in self.state["managed"].items():
            if m.get("kind") == "spread":
                for leg in m["legs"].values():
                    legs_of[leg] = m
        for x in pos:
            sm = legs_of.get(x["symbol"])
            if sm:
                x["spread"] = sm["label"]
        for k, m in self.state["managed"].items():
            if m.get("kind") == "spread":
                pos.append({"symbol": m["label"], "qty": m["qty"], "avg_cost": m["debit"], "price": m.get("mark", m["debit"]), "kind": "spread",
                            "underlying": m["underlying"], "multiplier": 100, "market_value": round(m.get("mark", m["debit"]) * 100 * m["qty"], 2),
                            "unrealized": m.get("unrealized", 0.0), "unrealized_pct": round((m.get("mark", m["debit"]) / m["debit"] - 1) * 100, 2) if m["debit"] else 0,
                            "is_combo": True, "legs": m["legs"]})
        pos = [x for x in pos if not x.get("spread")]
        for x in pos:
            m = self.state["managed"].get(x["symbol"]) or next((mm for mm in self.state["managed"].values() if mm.get("label") == x["symbol"]), None)
            x["playbook"] = m["playbook"] if m else "manual"
            x["stop"] = m.get("stop") if m else None
            x["target"] = m.get("target") if m else None
            x["intent"] = m.get("intent") if m else "Not opened by the bot."
            x["plan"] = m.get("plan") if m else None
            x["why"] = m.get("why") if m else None
            x["opened"] = m.get("opened") if m else None
        p = self.params
        bk = self.books(pmap)
        hist = self.state["history"]
        last20 = hist[-20:]
        return {"broker": b.describe(), "broker_errors": broker_errors(), "session": clock.session(), "status": self.status,
                "enabled": self.state.get("enabled", True), "last_tick": self.last_tick, "last_error": self.last_error,
                "account": acct_d, "books": bk, "positions": pos, "orders": _try(b.orders, 30) or [], "day": self.state["day"],
                "params": self.state["params"], "history": hist[-120:], "journal": self.state["journal"][-60:][::-1],
                "log": self.state["log"][-120:][::-1], "tuning": self.state["tuning"][-20:][::-1],
                "pdt": {"applies": bool(p.pdt_guard and bk["equity"] < PDT_THRESHOLD), "used": self.day_trades_last5(), "limit": 3},
                "learning": learning.summary(self), "open_options": self.open_options(),
                "summary": {"days": len(last20), "avg_pl": round(sum(h["pl"] for h in last20) / len(last20), 2) if last20 else 0,
                            "hit_rate": round(sum(1 for h in last20 if h["hit_target"]) / len(last20) * 100, 1) if last20 else 0,
                            "worst": min((h["pl"] for h in last20), default=0), "best": max((h["pl"] for h in last20), default=0)},
                "study": self.state.get("study_report")}


def _event(sym: str) -> dict:
    from app.shared.events import get_event_info
    return get_event_info(sym)


def _try(fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception:
        return None


BOT: LiveBot | None = None


def get_bot() -> LiveBot:
    global BOT
    if BOT is None:
        BOT = LiveBot()
    return BOT
