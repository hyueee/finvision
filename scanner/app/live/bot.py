"""Claude's live paper-trading bot.

Market hours (NY 9:30-16:00): every ~30 s it marks positions and manages exits; every 5-minute bar it looks
for ORB / FADE entries on a liquid watchlist and, once a day, SWING entries from the latest Swing scan.
Guard rails: per-trade risk, max positions, max % per name, daily loss limit (halts and flattens intraday),
and "protect mode" once the day's P/L reaches the target (no new intraday trades, stops to breakeven).
Off hours: once per evening it closes the day's books, then studies — replays recent sessions with
nearby parameter sets and adopts a change only if it beats the current rules out of sample (see study.py).

PAPER ONLY. The brokers in brokers.py cannot reach a real account.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
import traceback
from datetime import datetime

import pandas as pd

from app.live import clock
from app.live.brokers import LIVE_DIR, get_broker, broker_errors, yf_bars
from app.live.strategy import Params, daily_atr, orb_signal, pick_option, session_bars, size_option, size_stock, volume_baseline, vwap

STATE_PATH = os.path.join(LIVE_DIR, "bot.json")
CORE = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "TSLA", "AMD", "AVGO", "NFLX", "JPM", "XOM", "LLY", "COST"]
TICK_OPEN, TICK_CLOSED = 30, 300


def _now() -> str:
    return clock.now_ny().strftime("%Y-%m-%d %H:%M:%S")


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
        st["params"] = Params.from_dict(st.get("params")).to_dict()
        for k, v in (("managed", {}), ("history", []), ("log", []), ("tuning", []), ("day", {}), ("journal", [])):
            st.setdefault(k, v)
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

    def log(self, kind: str, text: str, **extra):
        with self.lock:
            self.state["log"].append({"time": _now(), "kind": kind, "text": text, **extra})
            self.state["log"] = self.state["log"][-400:]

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
        self.log("system", f"Bot online · broker {get_broker().name} (paper)")
        while not self.stop_evt.is_set():
            try:
                self.tick()
                self.last_error = None
            except Exception as e:  # never let one bad tick kill the bot
                self.last_error = f"{type(e).__name__}: {e}"
                self.log("error", self.last_error, trace=traceback.format_exc()[-800:])
            self.save()
            self.stop_evt.wait(TICK_OPEN if clock.is_open() else TICK_CLOSED)

    # ── one heartbeat ──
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

    def _start_day(self, equity: float):
        d = clock.trade_date()
        day = self.state["day"]
        if day.get("date") != d:
            self.state["day"] = {"date": d, "start_equity": equity, "halted": False, "protect": False,
                                 "swing_done": False, "trades": 0, "wins": 0, "realized": 0.0}
            self.log("system", f"New session {d} · starting equity ${equity:,.0f} · target ${self.params.daily_target_usd:,.0f}")

    def _trading_tick(self):
        b = get_broker()
        p = self.params
        acct = b.account()
        self._start_day(acct.equity)
        day = self.state["day"]
        positions = {x.symbol: x for x in b.positions()}
        day_pl = acct.equity - day["start_equity"]
        day["pl"] = round(day_pl, 2)
        day["equity"] = round(acct.equity, 2)

        # reconcile: forget managed entries the broker never filled
        for sym, m in list(self.state["managed"].items()):
            if sym not in positions and (time.time() - m.get("ts", 0)) > 180:
                self.state["managed"].pop(sym, None)

        # risk switches
        if not day["halted"] and day_pl <= -acct.equity * p.daily_loss_limit_pct / 100:
            day["halted"] = True
            self.log("risk", f"Daily loss limit hit ({day_pl:,.0f}). Flattening intraday trades, no new entries today.")
            for sym, m in list(self.state["managed"].items()):
                if m["playbook"] != "SWING" and sym in positions:
                    self._exit(b, positions[sym], "daily loss limit")
        if not day["protect"] and day_pl >= p.daily_target_usd:
            day["protect"] = True
            self.log("target", f"Daily target reached (+${day_pl:,.0f}). Protect mode: stops to breakeven, no new intraday trades.")
            for m in self.state["managed"].values():
                if m["playbook"] != "SWING" and m.get("kind") == "stock":
                    m["stop"] = max(m["stop"], m["entry"]) if m.get("side", "LONG") == "LONG" else m["stop"]

        self._manage_exits(b, positions, p)
        mins = clock.minutes_since_open()
        if not day["halted"]:
            if not day["protect"] and mins >= p.orb_minutes + 5 and mins <= p.entry_until_min:
                self._scan_intraday(b, acct, positions, p)
            if p.use_swing and not day["swing_done"] and mins >= 30:
                self._swing_entries(b, acct, positions, p)
                day["swing_done"] = True

    # ── exits ──
    def _exit(self, b, pos, reason: str):
        m = self.state["managed"].get(pos.symbol, {})
        r = b.sell(pos.symbol, pos.qty, pos.price, kind=pos.kind, reason=reason[:60])
        if r.get("ok"):
            pnl = (pos.price - pos.avg_cost) * pos.qty * pos.multiplier
            d = self.state["day"]
            d["trades"] = d.get("trades", 0) + 1
            d["wins"] = d.get("wins", 0) + (1 if pnl > 0 else 0)
            d["realized"] = round(d.get("realized", 0) + pnl, 2)
            self.state["journal"].append({"time": _now(), "symbol": pos.symbol, "underlying": pos.underlying, "kind": pos.kind,
                                          "playbook": m.get("playbook", "?"), "qty": pos.qty, "entry": round(pos.avg_cost, 4),
                                          "exit": round(pos.price, 4), "pnl": round(pnl, 2), "reason": reason,
                                          "opened": m.get("opened")})
            self.state["journal"] = self.state["journal"][-2000:]
            self.state["managed"].pop(pos.symbol, None)
            self.log("sell", f"SELL {pos.qty:g} {pos.symbol} @ {pos.price:.2f} · {reason} · P/L {pnl:+,.0f}", symbol=pos.underlying)
        else:
            self.log("error", f"Sell {pos.symbol} failed: {r.get('error')}")

    def _manage_exits(self, b, positions: dict, p: Params):
        mtc = clock.minutes_to_close()
        for sym, pos in positions.items():
            m = self.state["managed"].get(sym)
            if not m:
                continue  # not ours (e.g. a manual trade in the Moomoo app)
            pb = m["playbook"]
            if pos.kind == "option":
                chg = (pos.price / pos.avg_cost - 1) * 100 if pos.avg_cost else 0
                if chg >= p.option_take_profit_pct:
                    self._exit(b, pos, f"option take-profit {chg:+.0f}%")
                elif chg <= -p.option_stop_pct:
                    self._exit(b, pos, f"option stop {chg:+.0f}%")
                elif pb != "SWING" and mtc <= 10:
                    self._exit(b, pos, "flat before close")
                continue
            px = pos.price
            if pb != "SWING" and mtc <= 10:
                self._exit(b, pos, "flat before close")
            elif px <= m["stop"]:
                self._exit(b, pos, f"stop {m['stop']:.2f}")
            elif px >= m["target"]:
                self._exit(b, pos, f"target {m['target']:.2f}")
            elif pb == "SWING":
                opened = pd.Timestamp(m.get("opened", _now()))
                held = (pd.Timestamp(clock.trade_date()) - opened.normalize()).days
                if held >= p.swing_max_days * 7 / 5:
                    self._exit(b, pos, f"time stop {p.swing_max_days} sessions")
                elif px > m["entry"] + 1.0 * m.get("risk", 0):  # trail to breakeven after +1R
                    m["stop"] = max(m["stop"], m["entry"])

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

    def _scan_intraday(self, b, acct, positions: dict, p: Params):
        if len(self.state["managed"]) >= p.max_positions:
            return
        from concurrent.futures import ThreadPoolExecutor
        syms = [s for s in self.watchlist() if s not in positions and not any(m.get("underlying") == s for m in self.state["managed"].values())]
        with ThreadPoolExecutor(max_workers=12) as pool:
            bars = dict(zip(syms, pool.map(lambda s: _try(self._intraday_bars, s), syms)))
        spy = bars.get("SPY")
        if spy is None or spy is not None and spy.empty:
            spy = _try(self._intraday_bars, "SPY")
        spy_chg = 0.0
        if spy is not None and not spy.empty:
            sd = session_bars(spy, spy.index[-1].tz_convert("America/New_York").date())
            if len(sd):
                spy_chg = (float(sd["Close"].iloc[-1]) / float(sd["Open"].iloc[0]) - 1) * 100
        signals = []
        for sym, df in bars.items():
            if df is None or df.empty or sym in ("SPY",):
                continue
            idx = df.index.tz_convert("America/New_York")
            today = clock.now_ny().date()
            day = session_bars(df, today)
            if len(day) < 3:
                continue
            last_bar = day.index[-1]
            if self.state.setdefault("seen", {}).get(sym) == str(last_bar):
                continue
            self.state["seen"][sym] = str(last_bar)
            base = volume_baseline(df[idx.date < today])
            atr = daily_atr(_try(self._daily_bars, sym))
            sig = orb_signal(day, base, atr, p, 5, spy_chg)
            if sig and float(day["Close"].iloc[-1]) * float(day["Volume"].mean()) * 78 > 20e6:
                signals.append((sym, sig))
        signals.sort(key=lambda x: -(x[1]["rvol"] or 0))
        for sym, sig in signals:
            if len(self.state["managed"]) >= p.max_positions:
                break
            self._enter(b, acct, sym, sig, p, "ORB" if sig["side"] == "LONG" else "FADE")

    def _enter(self, b, acct, sym: str, sig: dict, p: Params, playbook: str):
        use_opt = p.use_options and (sig["side"] == "SHORT" or sig["conviction"])
        if use_opt:
            chain = _try(b.option_chain, sym, p.option_min_dte, p.option_max_dte) or []
            o = pick_option(chain, sig["entry"], sig["side"], p)
            if o:
                qty = size_option(acct.equity, o["mid"], p, acct.cash)
                if qty > 0:
                    r = b.buy(o["code"], qty, o["mid"], kind="option", underlying=sym,
                              reason=f"{playbook} {'call' if o['type'] == 'C' else 'put'} rvol {sig['rvol']:.1f}")
                    if r.get("ok"):
                        self.state["managed"][o["code"]] = {"playbook": playbook, "kind": "option", "underlying": sym, "side": sig["side"],
                                                            "entry": o["mid"], "stop": 0, "target": 0, "opened": _now(), "ts": time.time(),
                                                            "signal": {k: sig[k] for k in ("entry", "stop", "target", "rvol")}}
                        self.log("buy", f"BUY {qty} {o['code']} ({'call' if o['type'] == 'C' else 'put'} {o['strike']:g} {o['expiry']}) @ {o['mid']:.2f} · "
                                        f"{playbook}: {sym} {'broke above' if sig['side'] == 'LONG' else 'broke below'} opening range on {sig['rvol']:.1f}x volume",
                                 symbol=sym)
                        return
                    self.log("error", f"Option buy {o['code']} failed: {r.get('error')}")
            if sig["side"] == "SHORT":
                return  # no stock shorting
        qty = size_stock(acct.equity, sig["entry"], sig["stop"], p.risk_per_trade_pct, p.max_position_pct, acct.cash)
        if qty <= 0:
            return
        r = b.buy(sym, qty, sig["entry"], reason=f"{playbook} rvol {sig['rvol']:.1f}")
        if r.get("ok"):
            risk = sig["entry"] - sig["stop"]
            self.state["managed"][sym] = {"playbook": playbook, "kind": "stock", "underlying": sym, "side": "LONG", "entry": sig["entry"],
                                          "stop": sig["stop"], "target": sig["target"], "risk": risk, "opened": _now(), "ts": time.time()}
            self.log("buy", f"BUY {qty} {sym} @ {sig['entry']:.2f} · {playbook}: broke opening-range high {sig['or_high']:.2f} on "
                            f"{sig['rvol']:.1f}x volume · stop {sig['stop']:.2f} · target {sig['target']:.2f}", symbol=sym)
        else:
            self.log("error", f"Buy {sym} failed: {r.get('error')}")

    def _swing_entries(self, b, acct, positions: dict, p: Params):
        import importlib
        try:
            df = importlib.import_module("app.swing.outputs").load_latest()
        except Exception:
            return
        if df is None or df.empty:
            self.log("info", "No Swing scan on file yet: run Scanners → Swing to feed swing entries.")
            return
        df = df[df["total_score"] >= p.swing_min_score].sort_values("total_score", ascending=False).head(10)
        quotes = b.quotes(list(df["symbol"].astype(str)))
        for _, r in df.iterrows():
            sym = str(r["symbol"])
            if sym.endswith(".KL") or sym in positions or sym in self.state["managed"]:
                continue
            if len(self.state["managed"]) >= p.max_positions:
                break
            q = quotes.get(sym)
            if not q or q["price"] <= q["prev_close"]:
                continue  # wait for the day to confirm the trend
            atr = daily_atr(_try(self._daily_bars, sym))
            if not (atr and math.isfinite(atr)):
                continue
            entry, stop = q["price"], q["price"] - 2 * atr
            qty = size_stock(acct.equity, entry, stop, p.swing_risk_pct, p.max_position_pct, acct.cash)
            if qty <= 0:
                continue
            res = b.buy(sym, qty, entry, reason=f"SWING score {r['total_score']:.0f}")
            if res.get("ok"):
                self.state["managed"][sym] = {"playbook": "SWING", "kind": "stock", "underlying": sym, "side": "LONG", "entry": entry,
                                              "stop": stop, "target": entry + 4 * atr, "risk": 2 * atr, "opened": _now(), "ts": time.time()}
                self.log("buy", f"BUY {qty} {sym} @ {entry:.2f} · SWING: scan score {r['total_score']:.0f}, up on the day · "
                                f"stop {stop:.2f} (2 ATR) · target {entry + 4 * atr:.2f}", symbol=sym)

    # ── after hours ──
    def _closed_tick(self):
        day = self.state["day"]
        today = clock.trade_date()
        st = clock.session()
        self.status = "studying" if day.get("date") == today and not day.get("closed") else "sleeping"
        if day.get("date") and not day.get("closed") and (day["date"] != today or st["state"] == "CLOSED"):
            try:
                b = get_broker()
                eq = b.account().equity
            except Exception:
                eq = day.get("equity", day.get("start_equity", 0))
            pl = round(eq - day.get("start_equity", eq), 2)
            self.state["history"].append({"date": day["date"], "pl": pl, "equity": round(eq, 2), "trades": day.get("trades", 0),
                                          "wins": day.get("wins", 0), "target": self.params.daily_target_usd,
                                          "hit_target": pl >= self.params.daily_target_usd})
            self.state["history"] = self.state["history"][-750:]
            day["closed"] = True
            self.log("system", f"Session {day['date']} closed · P/L {pl:+,.0f} vs target ${self.params.daily_target_usd:,.0f} · "
                               f"{day.get('trades', 0)} trades")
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
            pos = [x.as_dict() for x in b.positions()]
            acct_d = {"cash": round(acct.cash, 2), "equity": round(acct.equity, 2), "buying_power": round(acct.buying_power, 2)}
        except Exception as e:
            acct_d, pos = {"error": str(e)}, []
        for x in pos:
            m = self.state["managed"].get(x["symbol"])
            x["playbook"] = m["playbook"] if m else "manual"
            x["stop"] = m.get("stop") if m else None
            x["target"] = m.get("target") if m else None
        hist = self.state["history"]
        last20 = hist[-20:]
        return {"broker": b.describe(), "broker_errors": broker_errors(), "session": clock.session(), "status": self.status,
                "enabled": self.state.get("enabled", True), "last_tick": self.last_tick, "last_error": self.last_error,
                "account": acct_d, "positions": pos, "orders": _try(b.orders, 30) or [], "day": self.state["day"],
                "params": self.state["params"], "history": hist[-120:], "journal": self.state["journal"][-60:][::-1],
                "log": self.state["log"][-80:][::-1], "tuning": self.state["tuning"][-20:][::-1],
                "summary": {"days": len(last20), "avg_pl": round(sum(h["pl"] for h in last20) / len(last20), 2) if last20 else 0,
                            "hit_rate": round(sum(1 for h in last20 if h["hit_target"]) / len(last20) * 100, 1) if last20 else 0,
                            "worst": min((h["pl"] for h in last20), default=0), "best": max((h["pl"] for h in last20), default=0)},
                "study": self.state.get("study_report")}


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
