"""Your own fake-money account for the "You vs Claude" game.

Same account format and accounting as the bot (app.paper.engine), but you
choose the trades. Fills use the latest Yahoo price (during US hours that's
today's live bar, otherwise the last close) plus the same slippage and fee.
"""
from __future__ import annotations

import math
import os
from datetime import date

from app.paper import engine, runner

YOU_PATH = os.path.join("data", "paper", "you.json")
NO_TARGET = 1e12  # manual positions have no automatic stop/target


def load_you(path: str | None = None) -> dict | None:
    return runner.load_account(path or YOU_PATH)


def save_you(acct: dict, path: str | None = None) -> None:
    runner.save_account(acct, path or YOU_PATH)


def reset_you(cash: float = 100_000.0, path: str | None = None) -> dict:
    acct = engine.new_account(engine.BotConfig(starting_cash=cash), name="You")
    acct["created"] = date.today().isoformat()
    save_you(acct, path)
    return acct


def latest_price(symbol: str) -> tuple[float | None, str | None]:
    from app.shared.data_sources import get_daily_history

    hist = get_daily_history(symbol.upper(), period="5d")
    if hist is None or hist.empty:
        return None, None
    return float(hist["Close"].iloc[-1]), str(hist.index[-1])[:10]


def buy(acct: dict, symbol: str, dollars: float, price: float, day: str) -> str:
    """Buy as many whole shares as ``dollars`` allows. Returns a message; raises ValueError."""
    cfg = engine.BotConfig.from_dict(acct["config"])
    symbol = symbol.upper().strip()
    if not symbol or price is None or price <= 0:
        raise ValueError("No price available for that ticker.")
    fill = price * (1 + cfg.slippage_bps / 10_000)
    budget = min(float(dollars), acct["cash"] - cfg.commission_per_trade)
    qty = math.floor(budget / fill)
    if qty < 1:
        raise ValueError(f"Not enough cash: 1 share of {symbol} costs ${fill:,.2f}, you have ${acct['cash']:,.2f}.")
    acct["cash"] -= qty * fill + cfg.commission_per_trade
    pos = acct["positions"].get(symbol)
    if pos:  # average into the existing position
        total = pos["qty"] + qty
        pos["entry_price"] = (pos["entry_price"] * pos["qty"] + fill * qty) / total
        pos["qty"] = total
        pos["entry_commission"] = pos.get("entry_commission", 0) + cfg.commission_per_trade
    else:
        acct["positions"][symbol] = {
            "qty": qty, "entry_price": fill, "entry_date": day, "stop": 0.0, "initial_stop": 0.0,
            "target": NO_TARGET, "atr": 0.0, "score": None, "setup": "MANUAL", "bars_held": 0,
            "last_price": price, "entry_commission": cfg.commission_per_trade,
        }
    msg = f"{qty} @ ${fill:,.2f} (${qty * fill:,.0f})"
    engine._log(acct, day, "BUY", symbol, msg)
    return f"Bought {symbol}: {msg}"


def sell(acct: dict, symbol: str, price: float, day: str) -> dict:
    """Sell the whole position. Returns the closed trade."""
    if symbol not in acct["positions"]:
        raise ValueError(f"You don't hold {symbol}.")
    if price is None or price <= 0:
        raise ValueError("No price available for that ticker.")
    pos = acct["positions"][symbol]
    try:
        pos["bars_held"] = (date.fromisoformat(day) - date.fromisoformat(pos["entry_date"])).days
    except ValueError:
        pass
    engine._sell(acct, engine.BotConfig.from_dict(acct["config"]), day, symbol, price, "manual sell")
    return acct["trades"][-1]


def mark_to_market(acct: dict, prices: dict, benchmark: float | None, day: str) -> None:
    engine.record_equity(acct, day, prices, benchmark)


def return_since(curve: list[dict], start: str, key: str = "equity") -> float | None:
    """% change of ``key`` from the first point on/after ``start`` to the last point."""
    pts = [p for p in curve if p["date"] >= start and p.get(key)]
    if len(pts) < 2:
        return None
    return (pts[-1][key] / pts[0][key] - 1) * 100


def scoreboard(you: dict, claude: dict | None) -> list[dict]:
    """Rows for You, Claude and SPY since your account started, best first."""
    start = you.get("created") or (you["equity_curve"][0]["date"] if you["equity_curve"] else date.today().isoformat())
    start_cash = engine.BotConfig.from_dict(you["config"]).starting_cash
    rows = [{"name": "You", "icon": "🧑", "return_pct": (engine.equity(you, {}) / start_cash - 1) * 100}]
    if claude and claude.get("equity_curve"):
        r = return_since(claude["equity_curve"], start)
        if r is not None:
            rows.append({"name": "Claude bot", "icon": "🤖", "return_pct": r})
    spy = return_since(you["equity_curve"], start, "benchmark")
    if spy is not None:
        rows.append({"name": "S&P 500 (SPY)", "icon": "📈", "return_pct": spy})
    return sorted(rows, key=lambda r: r["return_pct"], reverse=True)
