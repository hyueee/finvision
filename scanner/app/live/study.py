"""After-hours study: close the books, replay recent sessions, tune within bounds, and ask the AI for a review.

Tuning rules (to avoid curve-fitting to noise):
  * Replay the last ~55 sessions of 5-minute bars for the bot's watchlist with the live ORB rule.
  * Split by date: first 70% = train, last 30% = test. Candidates are nearby parameter sets (and any AI
    suggestion), all clamped to strategy.BOUNDS.
  * A candidate replaces the current rules only if, on the TEST days, it makes at least 10%
    more than the current rules (and at least 0.02% of equity per day), with >= 20 test trades, positive train P/L, and a worst day no worse than
    the daily loss limit. Every decision — adopted or not — is written to the tuning log.
  * Risk per trade can only step up 25% at a time, and only when the current rules are profitable out of sample.
"""
from __future__ import annotations

import itertools
import json
import random

from app.live.strategy import BOUNDS, Params, clamp, prepare_days, replay_orb


def _fetch(symbols: list[str]):
    from concurrent.futures import ThreadPoolExecutor
    import yfinance as yf
    from app.shared.data_sources import get_daily_history

    def intra(s):
        try:
            df = yf.Ticker(s).history(period="60d", interval="5m", prepost=False, auto_adjust=True)
            return df if df is not None and not df.empty else None
        except Exception:
            return None

    def daily(s):
        try:
            return get_daily_history(s, period="1y")
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=12) as pool:
        i = dict(zip(symbols, pool.map(intra, symbols)))
        d = dict(zip(symbols, pool.map(daily, symbols)))
    return {k: v for k, v in i.items() if v is not None}, {k: v for k, v in d.items() if v is not None}


def candidates(cur: Params, n: int = 24, seed: int = 7) -> list[Params]:
    grid = {
        "orb_minutes": sorted({cur.orb_minutes, 5, 15, 30}),
        "rvol_min": sorted({round(cur.rvol_min + d, 2) for d in (-0.25, 0, 0.25, 0.5)}),
        "target_r": sorted({round(cur.target_r + d, 2) for d in (-0.5, 0, 0.5, 1.0)}),
        "stop_atr": sorted({round(cur.stop_atr + d, 2) for d in (-0.25, 0, 0.5)}),
    }
    combos = list(itertools.product(*grid.values()))
    random.Random(seed).shuffle(combos)
    out = []
    for c in combos[:n]:
        p = Params.from_dict({**cur.to_dict(), **dict(zip(grid.keys(), c))})
        out.append(clamp(p))
    return out


def evaluate(days, p: Params, train: set, test: set, equity: float) -> dict:
    return {"train": replay_orb(days, p, equity, only_dates=train), "test": replay_orb(days, p, equity, only_dates=test)}


def better(cand: dict, cur: dict, p: Params, equity: float) -> bool:
    ct, kt = cand["test"], cur["test"]
    gain = ct["per_day"] - kt["per_day"]
    return (ct["trades"] >= 20 and cand["train"]["per_day"] > 0 and gain >= max(equity * 0.0002, abs(kt["per_day"]) * 0.10)
            and ct["worst_day"] >= -equity * p.daily_loss_limit_pct / 100)


def _learning(bot):
    try:
        from app.live.learning import summary
        return summary(bot)
    except Exception:
        return []


def ai_review(bot, cur_eval: dict, equity: float = 5000.0) -> dict | None:
    """Ask the configured AI for a short review and, optionally, parameter suggestions (JSON)."""
    try:
        from app.shared import ai
        if not ai.provider():
            return None
        journal = bot.state["journal"][-40:]
        hist = bot.state["history"][-20:]
        prompt = (
            f"You review a paper-trading bot with a ${equity:,.0f} budget (US stocks + options, opening-range breakout, swing). "
            "Be a sceptical risk manager; under $25k the pattern-day-trader rule allows 3 day trades per 5 sessions.\n"
            f"Daily target: ${bot.params.daily_target_usd:.0f}. Current parameters: {json.dumps(bot.state['params'])}\n"
            f"Allowed parameter ranges: {json.dumps(BOUNDS)}\n"
            f"Last sessions (P/L): {json.dumps(hist)}\nRecent closed trades: {json.dumps(journal, default=str)[:6000]}\n"
            f"Per-strategy results (R multiples, size weights): {json.dumps(_learning(bot))}\n"
            f"Replay of current ORB rules, last ~55 sessions, train/test: {json.dumps({k: {x: v for x, v in cur_eval[k].items() if x != 'daily'} for k in cur_eval})}\n"
            "Reply as JSON: {\"verdict\": one sentence, \"observations\": [<=4 short bullets], "
            "\"suggest\": {param: value, ...} (only params from the allowed ranges, at most 3, or {} if no change is justified)}"
        )
        return ai.parse_json(ai.complete(prompt, max_tokens=700))
    except Exception as e:
        return {"verdict": f"AI review unavailable: {e}", "observations": [], "suggest": {}}


def nightly_study(bot, symbols: list[str] | None = None, equity: float | None = None) -> dict:
    p = bot.params
    try:
        from app.live.brokers import get_broker
        equity = equity or bot.books({x.symbol: x for x in get_broker().positions()})["equity"]
    except Exception:
        equity = equity or p.capital_usd
    symbols = symbols or bot.watchlist()[:30]
    bot.log("study", f"Studying {len(symbols)} names: replaying ~55 sessions of 5-minute bars…")
    intraday, dailies = _fetch(symbols)
    days = prepare_days(intraday, dailies)
    dates = sorted({d["date"] for d in days})
    if len(dates) < 15:
        bot.log("study", "Not enough intraday history to study tonight.")
        return {}
    cut = int(len(dates) * 0.7)
    train, test = set(dates[:cut]), set(dates[cut:])
    cur_eval = evaluate(days, p, train, test, equity)
    best, best_eval, src = None, cur_eval, None
    for c in candidates(p):
        ev = evaluate(days, c, train, test, equity)
        if better(ev, best_eval, c, equity):
            best, best_eval, src = c, ev, "grid"
    review = ai_review(bot, cur_eval, equity)
    if review and isinstance(review.get("suggest"), dict) and review["suggest"]:
        sug = clamp(Params.from_dict({**p.to_dict(), **{k: v for k, v in review["suggest"].items() if k in BOUNDS}}))
        if sug.risk_per_trade_pct > p.risk_per_trade_pct * 1.25:
            sug.risk_per_trade_pct = round(p.risk_per_trade_pct * 1.25, 3)
        ev = evaluate(days, sug, train, test, equity)
        if better(ev, best_eval, sug, equity):
            best, best_eval, src = sug, ev, "ai"
    # scale risk toward the daily target only when the edge is real out of sample
    if best is None and cur_eval["test"]["per_day"] > 0 and cur_eval["test"]["trades"] >= 20 \
            and cur_eval["test"]["per_day"] < p.daily_target_usd and p.risk_per_trade_pct < BOUNDS["risk_per_trade_pct"][1]:
        up = clamp(Params.from_dict({**p.to_dict(), "risk_per_trade_pct": round(p.risk_per_trade_pct * 1.25, 3)}))
        ev = evaluate(days, up, train, test, equity)
        if ev["test"]["worst_day"] >= -equity * p.daily_loss_limit_pct / 100 and ev["test"]["per_day"] > cur_eval["test"]["per_day"]:
            best, best_eval, src = up, ev, "risk-step"

    entry = {"date": bot.state["day"].get("date"), "sessions": len(dates), "symbols": len(intraday),
             "current": {k: {x: v for x, v in cur_eval[k].items() if x != "daily"} for k in cur_eval},
             "review": review, "adopted": None}
    if best is not None:
        changes = {k: [getattr(p, k), getattr(best, k)] for k in BOUNDS if getattr(p, k) != getattr(best, k)}
        bot.state["params"] = best.to_dict()
        entry["adopted"] = {"source": src, "changes": changes,
                            "new": {k: {x: v for x, v in best_eval[k].items() if x != "daily"} for k in best_eval}}
        bot.log("tune", f"Adopted new rules ({src}): " + ", ".join(f"{k} {a}→{b}" for k, (a, b) in changes.items())
                        + f" · test P/L/day {cur_eval['test']['per_day']:+,.0f} → {best_eval['test']['per_day']:+,.0f}")
    else:
        bot.log("tune", f"Kept current rules · replay test P/L/day {cur_eval['test']['per_day']:+,.0f} over "
                        f"{cur_eval['test']['days']} sessions, {cur_eval['test']['trades']} trades, win {cur_eval['test']['win_rate']}%")
    if review and review.get("verdict"):
        bot.log("ai", f"AI review: {review['verdict']}")
    bot.state["tuning"].append(entry)
    bot.state["tuning"] = bot.state["tuning"][-120:]
    bot.state["study_report"] = entry
    bot.save()
    return entry
