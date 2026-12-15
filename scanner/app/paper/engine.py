"""Paper-trading engine: Claude's rule-based bot on top of FinVision's swing scores.

Pure functions over a plain-dict account so the same logic drives the live
daily account and the historical replay, and the account can be saved as JSON.

Strategy ("Claude Swing Bot")
-----------------------------
Entries, evaluated at the day's close:
  * swing total_score >= min_score, setup in ENTRY_SETUPS
  * RS rank >= min_rs_rank (market leaders), RSI 14 < max_rsi (not overbought)
  * no earnings within avoid_earnings_days, not flagged HIGH by Risk Radar
  * best scores first, at most max_positions open, max_new_per_day per day
Sizing: risk risk_pct of equity per trade with a stop at atr_stop x ATR,
  capped at max_position_pct of equity and available cash (keeps cash_buffer_pct).
Exits, checked bar by bar (conservative order):
  1. gap below stop -> sell at the open        2. low <= stop -> sell at stop
  3. high >= target (atr_target x ATR) -> sell at target
  4. close-based: trailing stop raised to close - trail_atr x ATR once in profit,
     time stop after max_hold_days, or score drops below exit_score.
Costs: slippage_bps on every fill, commission_per_trade per fill.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

ENTRY_SETUPS = {"BREAKOUT", "PULLBACK", "TREND_CONTINUATION", "MOMENTUM"}


@dataclass
class BotConfig:
    starting_cash: float = 100_000.0
    risk_pct: float = 1.0
    max_positions: int = 8
    max_new_per_day: int = 3
    max_position_pct: float = 15.0
    cash_buffer_pct: float = 5.0
    min_score: float = 62.0
    min_rs_rank: float = 50.0
    max_rsi: float = 75.0
    avoid_earnings_days: int = 5
    atr_stop: float = 2.0
    atr_target: float = 4.0
    trail_atr: float = 2.5
    max_hold_days: int = 20
    exit_score: float = 45.0
    slippage_bps: float = 5.0
    commission_per_trade: float = 1.0

    @classmethod
    def from_dict(cls, d: dict | None) -> "BotConfig":
        d = d or {}
        return cls(**{k: type(getattr(cls(), k))(v) for k, v in d.items() if hasattr(cls(), k)})


def new_account(cfg: BotConfig | None = None, name: str = "Claude Swing Bot") -> dict:
    cfg = cfg or BotConfig()
    return {
        "name": name, "config": asdict(cfg), "cash": cfg.starting_cash, "positions": {},
        "trades": [], "equity_curve": [], "log": [], "last_date": None, "created": None,
    }


def _num(v, default=None):
    try:
        f = float(v)
        return default if math.isnan(f) or math.isinf(f) else f
    except (TypeError, ValueError):
        return default


def equity(account: dict, closes: dict) -> float:
    value = account["cash"]
    for sym, pos in account["positions"].items():
        price = _num(closes.get(sym), pos.get("last_price", pos["entry_price"]))
        value += pos["qty"] * price
    return value


def _log(account, date, action, symbol, reason):
    account["log"].append({"date": date, "action": action, "symbol": symbol, "reason": reason})


def _sell(account, cfg: BotConfig, date, sym, price, reason):
    pos = account["positions"].pop(sym)
    fill = price * (1 - cfg.slippage_bps / 10_000)
    proceeds = pos["qty"] * fill - cfg.commission_per_trade
    account["cash"] += proceeds
    cost = pos["qty"] * pos["entry_price"] + pos.get("entry_commission", cfg.commission_per_trade)
    pnl = proceeds - cost
    account["trades"].append({
        "symbol": sym, "entry_date": pos["entry_date"], "exit_date": date, "qty": pos["qty"],
        "entry_price": round(pos["entry_price"], 4), "exit_price": round(fill, 4),
        "pnl": round(pnl, 2), "return_pct": round(pnl / cost * 100, 2) if cost else 0.0,
        "days_held": pos["bars_held"], "setup": pos.get("setup"), "entry_score": pos.get("score"),
        "exit_reason": reason,
    })
    _log(account, date, "SELL", sym, f"{reason} @ ${fill:,.2f} · P/L ${pnl:+,.0f} ({pnl / cost * 100:+.1f}%)")


def process_exits(account: dict, date: str, bars: dict, scores: dict | None = None) -> None:
    """Apply one day's bar to every open position. ``bars``: sym -> {Open, High, Low, Close}."""
    cfg = BotConfig.from_dict(account["config"])
    scores = scores or {}
    for sym in list(account["positions"]):
        bar = bars.get(sym)
        if not bar:
            continue
        pos = account["positions"][sym]
        o, h, l, c = (_num(bar.get(k)) for k in ("Open", "High", "Low", "Close"))
        if None in (o, h, l, c):
            continue
        pos["bars_held"] += 1
        pos["last_price"] = c
        if o <= pos["stop"]:
            _sell(account, cfg, date, sym, o, "gap below stop")
            continue
        if l <= pos["stop"]:
            _sell(account, cfg, date, sym, pos["stop"], "trailing stop" if pos["stop"] > pos["initial_stop"] else "stop loss")
            continue
        if h >= pos["target"]:
            _sell(account, cfg, date, sym, max(o, pos["target"]), "take profit")
            continue
        score = _num(scores.get(sym))
        if score is not None and score < cfg.exit_score:
            _sell(account, cfg, date, sym, c, f"score fell to {score:.0f}")
            continue
        if pos["bars_held"] >= cfg.max_hold_days:
            _sell(account, cfg, date, sym, c, f"time stop ({cfg.max_hold_days}d)")
            continue
        if c > pos["entry_price"]:
            pos["stop"] = max(pos["stop"], c - cfg.trail_atr * pos["atr"])


def pick_candidates(rows: list[dict], account: dict) -> list[dict]:
    """Filter and rank scanner rows into entry candidates (best first), with the reason each passed."""
    cfg = BotConfig.from_dict(account["config"])
    out = []
    for r in rows:
        sym = r.get("symbol")
        score, rsi, atr, close = (_num(r.get(k)) for k in ("total_score", "rsi_14", "atr_14", "latest_close"))
        if not sym or sym in account["positions"] or None in (score, atr, close) or atr <= 0 or close <= 0:
            continue
        if score < cfg.min_score or str(r.get("setup_bucket")) not in ENTRY_SETUPS:
            continue
        rs = _num(r.get("rs_rank"))
        if rs is not None and rs < cfg.min_rs_rank:
            continue
        if rsi is not None and rsi >= cfg.max_rsi:
            continue
        dte = _num(r.get("days_to_earnings"))
        if dte is not None and 0 <= dte <= cfg.avoid_earnings_days:
            continue
        if r.get("risk_severity") == "HIGH":
            continue
        out.append({"symbol": sym, "score": score, "atr": atr, "close": close, "rsi": rsi, "rs_rank": rs,
                    "setup": r.get("setup_bucket")})
    return sorted(out, key=lambda x: (x["score"], x["rs_rank"] or 0), reverse=True)


def process_entries(account: dict, date: str, candidates: list[dict], closes: dict) -> None:
    cfg = BotConfig.from_dict(account["config"])
    eq = equity(account, closes)
    slots = min(cfg.max_positions - len(account["positions"]), cfg.max_new_per_day)
    for cand in candidates:
        if slots <= 0:
            break
        price = cand["close"] * (1 + cfg.slippage_bps / 10_000)
        per_share_risk = cfg.atr_stop * cand["atr"]
        spendable = account["cash"] - eq * cfg.cash_buffer_pct / 100 - cfg.commission_per_trade
        qty = math.floor(min(eq * cfg.risk_pct / 100 / per_share_risk,
                             eq * cfg.max_position_pct / 100 / price,
                             max(spendable, 0) / price))
        if qty < 1:
            continue
        account["cash"] -= qty * price + cfg.commission_per_trade
        stop = price - per_share_risk
        account["positions"][cand["symbol"]] = {
            "qty": qty, "entry_price": price, "entry_date": date, "stop": stop, "initial_stop": stop,
            "target": price + cfg.atr_target * cand["atr"], "atr": cand["atr"], "score": cand["score"],
            "setup": cand["setup"], "bars_held": 0, "last_price": price,
            "entry_commission": cfg.commission_per_trade,
        }
        slots -= 1
        rs_txt = f", RS {cand['rs_rank']:.0f}" if cand.get("rs_rank") is not None else ""
        _log(account, date, "BUY", cand["symbol"],
             f"{qty} @ ${price:,.2f} · score {cand['score']:.0f} {str(cand['setup']).replace('_', ' ').lower()}"
             f"{rs_txt} · stop ${stop:,.2f} / target ${price + cfg.atr_target * cand['atr']:,.2f}")


def record_equity(account: dict, date: str, closes: dict, benchmark_close: float | None) -> None:
    for sym, pos in account["positions"].items():
        if _num(closes.get(sym)) is not None:
            pos["last_price"] = float(closes[sym])
    curve = account["equity_curve"]
    point = {"date": date, "equity": round(equity(account, closes), 2), "cash": round(account["cash"], 2),
             "positions": len(account["positions"]), "benchmark": _num(benchmark_close)}
    if curve and curve[-1]["date"] == date:
        curve[-1] = point
    else:
        curve.append(point)
    account["last_date"] = date


def stats(account: dict) -> dict:
    cfg = BotConfig.from_dict(account["config"])
    curve = account["equity_curve"]
    trades = account["trades"]
    start = cfg.starting_cash
    last_eq = curve[-1]["equity"] if curve else account["cash"]
    wins = [t for t in trades if t["pnl"] > 0]
    losses = [t for t in trades if t["pnl"] <= 0]
    peak, max_dd = start, 0.0
    for p in curve:
        peak = max(peak, p["equity"])
        max_dd = min(max_dd, p["equity"] / peak - 1)
    bench = [p["benchmark"] for p in curve if p.get("benchmark")]
    gross_win = sum(t["pnl"] for t in wins)
    gross_loss = -sum(t["pnl"] for t in losses)
    return {
        "equity": last_eq, "pnl": last_eq - start, "return_pct": (last_eq / start - 1) * 100,
        "benchmark_return_pct": (bench[-1] / bench[0] - 1) * 100 if len(bench) >= 2 else None,
        "max_drawdown_pct": max_dd * 100, "trades": len(trades),
        "win_rate_pct": len(wins) / len(trades) * 100 if trades else None,
        "avg_win": gross_win / len(wins) if wins else None,
        "avg_loss": -gross_loss / len(losses) if losses else None,
        "profit_factor": gross_win / gross_loss if gross_loss > 0 else None,
        "open_positions": len(account["positions"]), "cash": account["cash"],
        "realized_pnl": sum(t["pnl"] for t in trades), "days": len(curve),
    }
