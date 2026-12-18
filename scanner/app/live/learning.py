"""Learning after every closed trade.

For each strategy (playbook x instrument, e.g. ORB:stock, ORB:call_spread, SWING:call_spread) the bot keeps
the R-multiple of its recent trades (R = P/L / risk taken). After each close it re-scores that strategy:

  fewer than 8 trades ........ size x1.0   ("still learning")
  expectancy < -0.25R ........ size x0.5   (losing: halve exposure)
  expectancy < -0.50R, n>=12 . paused 5 sessions, then back at x0.5 on probation
  expectancy > +0.30R, n>=12 . size x1.25  (working: lean in, capped)

It also checks one entry filter: if trades taken on relative volume < 2x lose money while >= 2x trades make money
(10+ trades each side), the minimum relative volume is raised by 0.25 (within the parameter bounds).

Every change is written to the decision log with the numbers behind it. These rules only resize or pause what
already exists; new rules still have to pass the nightly out-of-sample study.
"""
from __future__ import annotations

import numpy as np

from app.live import clock
from app.live.strategy import BOUNDS

WINDOW = 30
MIN_N = 8


def instrument(m: dict) -> str:
    if m.get("kind") == "spread":
        return "call_spread" if m.get("side", "LONG") == "LONG" else "put_spread"
    if m.get("kind") == "option":
        return "call" if m.get("side", "LONG") == "LONG" else "put"
    return "stock"


def key_of(m: dict) -> str:
    return f"{m.get('playbook', '?')}:{instrument(m)}"


def weight(bot, key: str) -> float:
    s = bot.state.setdefault("learning", {}).get(key)
    if not s:
        return 1.0
    if s.get("paused_until") and clock.trade_date() < s["paused_until"]:
        return 0.0
    return float(s.get("weight", 1.0))


def _expectancy(rs: list[float]) -> float:
    return float(np.mean(rs)) if rs else 0.0


def on_close(bot, m: dict, r_mult: float | None, pnl: float):
    """Call after every closed trade."""
    if r_mult is None:
        return
    L = bot.state.setdefault("learning", {})
    k = key_of(m)
    s = L.setdefault(k, {"r": [], "weight": 1.0, "wins": 0, "n_total": 0})
    s["r"] = (s["r"] + [round(float(r_mult), 3)])[-WINDOW:]
    s["n_total"] += 1
    s["wins"] += 1 if pnl > 0 else 0
    s.setdefault("rvol_trades", []).append({"rvol": m.get("rvol"), "r": round(float(r_mult), 3)})
    s["rvol_trades"] = s["rvol_trades"][-60:]
    rs = s["r"][-15:]
    n, exp = len(s["r"]), _expectancy(rs)
    old = s["weight"]
    if n < MIN_N:
        new, note = 1.0, f"still learning ({n}/{MIN_N} trades)"
    elif exp < -0.5 and n >= 12:
        new, note = 0.5, "paused for 5 sessions after a losing streak"
        if not s.get("paused_until") or s["paused_until"] < clock.trade_date():
            s["paused_until"] = _add_sessions(5)
            bot.log("learn", f"Paused {k} for 5 sessions", why=[
                f"Last {len(rs)} trades average {exp:+.2f}R (losing about {abs(exp):.2f}x the risk per trade).",
                "Pausing stops the bleeding; it comes back at half size on probation."])
    elif exp < -0.25:
        new, note = 0.5, "losing: half size"
    elif exp > 0.3 and n >= 12:
        new, note = 1.25, "working: size up 25%"
    else:
        new, note = 1.0, "normal size"
    s.update({"weight": new, "expectancy": round(exp, 3), "n": n, "note": note,
              "win_rate": round(sum(1 for x in s["r"] if x > 0) / n * 100, 1) if n else 0})
    if new != old:
        bot.log("learn", f"{k}: position size x{old:g} → x{new:g} ({note})", why=[
            f"Last {len(rs)} trades: average {exp:+.2f}R, win rate {s['win_rate']}%.",
            "Size follows results: shrink what loses, lean into what works, within fixed limits."])
    _tune_rvol(bot, s, k)


def _tune_rvol(bot, s: dict, k: str):
    tr = [t for t in s.get("rvol_trades", []) if t.get("rvol")]
    lo = [t["r"] for t in tr if t["rvol"] < 2.0]
    hi = [t["r"] for t in tr if t["rvol"] >= 2.0]
    if len(lo) >= 10 and len(hi) >= 10 and np.mean(lo) < 0 < np.mean(hi):
        p = bot.state["params"]
        cur = float(p.get("rvol_min", 1.5))
        new = min(BOUNDS["rvol_min"][1], round(cur + 0.25, 2))
        if new > cur:
            p["rvol_min"] = new
            s["rvol_trades"] = []  # start a fresh sample under the new rule
            bot.log("learn", f"Raised minimum relative volume {cur:g}x → {new:g}x", why=[
                f"{k}: {len(lo)} trades under 2x volume averaged {np.mean(lo):+.2f}R; {len(hi)} trades at 2x+ averaged {np.mean(hi):+.2f}R.",
                "Low-volume breakouts are failing, so the bot now waits for stronger participation."])
            bot.state["tuning"].append({"date": clock.trade_date(), "adopted": {"source": "learning", "changes": {"rvol_min": [cur, new]}}})


def _add_sessions(n: int) -> str:
    d = clock.now_ny().date()
    from datetime import timedelta
    while n > 0:
        d += timedelta(days=1)
        if clock.is_trading_day(d):
            n -= 1
    return d.isoformat()


def summary(bot) -> list[dict]:
    out = []
    for k, s in sorted(bot.state.get("learning", {}).items()):
        out.append({"strategy": k, "trades": s.get("n", len(s.get("r", []))), "expectancy_r": s.get("expectancy", 0),
                    "win_rate": s.get("win_rate", 0), "size": weight(bot, k), "note": s.get("note", ""), "paused_until": s.get("paused_until")})
    return out
