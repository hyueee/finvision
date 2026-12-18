"""FinVision Guild: JSON API + static game client.

Run:  python scanner/game_server.py      (opens http://localhost:8600)

Reuses the existing FinVision engines (scanners, research, paper trading,
XP/quests, gacha). The built web client lives in game-client/dist and is
served at "/". The classic Streamlit app keeps running separately on :8501.
"""
from __future__ import annotations

import math
import os
import sys
import threading
import time
import uuid
from datetime import date, datetime

SCANNER_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCANNER_DIR)
sys.path.insert(0, SCANNER_DIR)
os.chdir(SCANNER_DIR)  # engines use paths relative to scanner/

import pandas as pd  # noqa: E402
from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from app.shared import game, gacha  # noqa: E402
from app.shared.env import load_env  # noqa: E402
from app.shared.prefs import in_focus, market_focus  # noqa: E402

load_env()
app = FastAPI(title="FinVision Guild")
DIST = os.path.join(ROOT_DIR, "game-client", "dist")
CLASSIC_URL = os.environ.get("FINVISION_CLASSIC_URL", "http://localhost:8501")


# ── helpers ─────────────────────────────────────────────────────────────────

def clean(v):
    """Make numpy/pandas/NaN values JSON-safe."""
    if isinstance(v, dict):
        return {str(k): clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [clean(x) for x in v]
    if hasattr(v, "item") and not isinstance(v, (str, bytes)):
        try:
            v = v.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(v, float):
        return None if math.isnan(v) or math.isinf(v) else round(v, 4)
    if isinstance(v, (pd.Timestamp, datetime, date)):
        return v.isoformat()[:10]
    if v is None or isinstance(v, (int, str, bool)):
        return v
    return str(v)


def player_view() -> dict:
    p = game.load_player()
    info = game.level_info(p["xp"])
    today = date.today().isoformat()
    done = p["today"].get("quests_done", []) if p["today"].get("date") == today else []
    return {
        **info, "streak": p.get("streak", 0), "best_streak": p.get("best_streak", 0),
        "quests": [{"id": q, "text": game.QUEST_POOL[q], "done": q in done, "xp": game.QUEST_BONUS}
                   for q in game.daily_quests(today)],
        "badges": [{"id": k, "icon": v[0], "name": v[1], "desc": v[2], "unlocked": p["achievements"].get(k)}
                   for k, v in game.ACHIEVEMENTS.items()],
        "counts": p.get("counts", {}),
    }


def act(action: str, **ctx) -> list[dict]:
    try:
        return game.award(action, **ctx)
    except Exception:
        return []


SCANNERS = {
    "swing": ("app.swing.outputs", "symbol", "setup_bucket", "Swing"),
    "intraday": ("app.intraday.outputs", "symbol", "setup_bucket", "Intraday"),
    "longterm": ("app.longterm.outputs", "symbol", "investment_bucket", "Long-term"),
}


def latest_df(kind: str) -> pd.DataFrame:
    import importlib
    try:
        df = importlib.import_module(SCANNERS[kind][0]).load_latest()
    except Exception:
        return pd.DataFrame()
    if df is None or df.empty:
        return pd.DataFrame()
    col = SCANNERS[kind][1]
    return df[df[col].astype(str).map(in_focus)].reset_index(drop=True)


def cards_from(kind: str, limit: int | None = None) -> list[dict]:
    df = latest_df(kind)
    if df.empty or "total_score" not in df:
        return []
    _, sym_col, bucket_col, label = SCANNERS[kind]
    df = df.sort_values("total_score", ascending=False)
    if limit:
        df = df.head(limit)
    from app.shared.marketdata import sector_map
    sectors = sector_map()
    out = []
    for _, r in df.iterrows():
        price = r.get("latest_close", r.get("current_price"))
        out.append(clean(gacha.card(
            r[sym_col], r["total_score"], r.get(bucket_col), label, price,
            {"grade": r.get("signal_quality"), "rsi": r.get("rsi_14"),
             "ret20": r.get("return_20d_pct"), "sector": r.get("sector") or sectors.get(r[sym_col]),
             "earnings_in": r.get("days_to_earnings"), "name": r.get("company_name") or r.get("short_name")})))
    return out


def scanned_at(kind: str) -> str | None:
    df = latest_df(kind)
    if df.empty:
        return None
    for c in ("scanned_at", "scan_time", "timestamp"):
        if c in df:
            return str(df[c].iloc[0])[:16]
    return None


# ── background jobs (scans, replays, research) ─────────────────────────────

JOBS: dict[str, dict] = {}


def start_job(kind: str, fn) -> str:
    jid = uuid.uuid4().hex[:10]
    JOBS[jid] = {"id": jid, "kind": kind, "status": "running", "progress": 0.0, "label": "Starting...",
                 "result": None, "error": None, "started": time.time()}

    def progress(i, total, label):
        JOBS[jid].update(progress=min((i + 1) / max(total, 1), 1.0), label=str(label))

    def run():
        try:
            JOBS[jid]["result"] = clean(fn(progress))
            JOBS[jid]["status"] = "done"
        except Exception as exc:  # surfaced to the client
            JOBS[jid].update(status="error", error=f"{type(exc).__name__}: {exc}"[:300])

    threading.Thread(target=run, daemon=True).start()
    return jid


@app.get("/api/jobs/{jid}")
def job(jid: str):
    if jid not in JOBS:
        raise HTTPException(404, "No such job")
    return JOBS[jid]


# ── AI trading desk (live paper bot) + real-time market data ────────────────

_SNAP: dict = {"t": 0.0, "v": None}


@app.get("/api/desk")
def desk(fresh: bool = False):
    from app.live.bot import get_bot
    if fresh or time.time() - _SNAP["t"] > 5 or _SNAP["v"] is None:
        _SNAP["v"] = clean(get_bot().snapshot())
        _SNAP["t"] = time.time()
    return _SNAP["v"]


class DeskToggle(BaseModel):
    enabled: bool


@app.post("/api/desk/toggle")
def desk_toggle(body: DeskToggle):
    from app.live.bot import get_bot
    bot = get_bot()
    bot.state["enabled"] = body.enabled
    bot.log("system", "Bot resumed" if body.enabled else "Bot paused by you")
    bot.save()
    return desk(fresh=True)


@app.post("/api/desk/params")
def desk_params(body: dict):
    from app.live.bot import get_bot
    from app.live.strategy import Params
    bot = get_bot()
    old = bot.state["params"]
    new = Params.from_dict({**old, **{k: v for k, v in body.items() if k in old}}).to_dict()
    changes = {k: [old[k], new[k]] for k in new if old.get(k) != new[k]}
    if "capital_usd" in changes:
        bot.set_capital(new["capital_usd"])
    bot.state["params"] = new
    if changes:
        bot.log("tune", "You changed: " + ", ".join(f"{k} {a}→{b}" for k, (a, b) in changes.items()))
        bot.state["tuning"].append({"date": datetime.now().isoformat(timespec="minutes"), "adopted": {"source": "you", "changes": changes}})
    bot.save()
    return desk(fresh=True)


@app.post("/api/desk/study")
def desk_study():
    from app.live.bot import get_bot
    from app.live.study import nightly_study
    return {"job": start_job("study", lambda progress: nightly_study(get_bot()))}


@app.post("/api/desk/flatten")
def desk_flatten():
    """Close every position the bot opened (paper): shares, options and both legs of spreads."""
    from app.live.bot import get_bot
    from app.live.brokers import get_broker
    bot, b = get_bot(), get_broker()
    positions = {x.symbol: x for x in b.positions()}
    n = 0
    for key, m in list(bot.state["managed"].items()):
        bot._close(b, key, m, positions, "closed by you", "You asked the bot to close all of its positions.")
        n += 1
    bot.save()
    return {"closed": n, **desk(fresh=True)}


@app.get("/api/bars/{symbol}")
def bars(symbol: str, tf: str = "5m"):
    from app.live.brokers import get_broker
    sym = symbol.upper().strip()
    df = get_broker().bars(sym, tf)
    if df is None or df.empty:
        raise HTTPException(404, f"No bars for {sym}")
    df = df.tail(1500)
    idx = df.index.tz_convert("UTC") if df.index.tz is not None else df.index.tz_localize("UTC")
    if tf == "1d":  # daily candles keyed by calendar date
        idx = pd.DatetimeIndex(pd.to_datetime(df.index.date)).tz_localize("UTC")
    ts = (idx - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1)
    return {"symbol": sym, "tf": tf, "bars": [{"t": int(t), "o": round(float(r.Open), 4), "h": round(float(r.High), 4), "l": round(float(r.Low), 4),
                                              "c": round(float(r.Close), 4), "v": float(r.Volume)} for t, r in zip(ts, df.itertuples())]}


@app.get("/api/quotes")
def quotes(symbols: str):
    from app.live.brokers import get_broker
    syms = [s.strip().upper() for s in symbols.split(",") if s.strip()][:40]
    return clean(get_broker().quotes(syms))


@app.get("/api/stream")
async def stream(symbols: str):
    """Server-sent events: a quote snapshot every 3 s while the market is open (15 s otherwise)."""
    import asyncio
    import json as _json
    from fastapi.responses import StreamingResponse
    from app.live import clock
    from app.live.brokers import get_broker
    syms = [s.strip().upper() for s in symbols.split(",") if s.strip()][:20]

    async def gen():
        while True:
            try:
                q = await asyncio.to_thread(get_broker().quotes, syms)
                payload = {"session": clock.session(), "quotes": clean(q), "server_time": int(time.time())}
                yield f"data: {_json.dumps(payload)}\n\n"
            except Exception as e:
                yield f"data: {_json.dumps({'error': str(e)[:200]})}\n\n"
            await asyncio.sleep(3 if clock.is_open() else 15)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ── loadout (scan universe + liquidity filters) ──────────────────────────────

class Loadout(BaseModel):
    universe: str | None = None
    min_price: float | None = None
    min_dollar_vol_m: float | None = None
    min_rel_vol: float | None = None


@app.get("/api/loadout")
def get_loadout():
    from app.shared.marketdata import filters, universe
    f = filters()
    wl = os.path.join(SCANNER_DIR, "watchlist.txt")
    n_wl = sum(1 for ln in open(wl, encoding="utf-8") if ln.strip() and not ln.startswith("#")) if os.path.exists(wl) else 0
    return {**f, "counts": {**{u: len(universe(u)) for u in ("sp500_etf", "sp500", "etf")}, "watchlist": n_wl}}


@app.post("/api/loadout")
def set_loadout(body: Loadout):
    from app.shared.prefs import save_prefs
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    if "universe" in upd and upd["universe"] not in ("sp500_etf", "sp500", "etf", "watchlist"):
        raise HTTPException(400, "Unknown universe")
    for k, lo, hi in (("min_price", 0, 1000), ("min_dollar_vol_m", 0, 5000), ("min_rel_vol", 0, 10)):
        if k in upd:
            upd[k] = max(lo, min(hi, float(upd[k])))
    save_prefs(**upd)
    return get_loadout()


# ── home / state ────────────────────────────────────────────────────────────

@app.get("/api/state")
def state():
    from app.shared.data_sources import get_daily_history
    from ui.mascot import mood_for_market

    realm = []
    for sym, name in (("SPY", "S&P 500"), ("QQQ", "Nasdaq 100"), ("IWM", "Russell 2000"), ("DIA", "Dow 30"), ("^VIX", "VIX")):
        h = get_daily_history(sym, period="6mo")
        if h is None or h.empty or len(h) < 2:
            realm.append({"symbol": sym, "name": name, "price": None})
            continue
        c = h["Close"].dropna()
        realm.append({"symbol": sym, "name": name, "price": float(c.iloc[-1]),
                      "change": float((c.iloc[-1] / c.iloc[-2] - 1) * 100),
                      "spark": [round(float(x), 2) for x in c.tail(60)]})
    spy = next((r for r in realm if r["symbol"] == "SPY"), {})
    mood = mood_for_market(spy.get("change"))
    vix = next((r for r in realm if r["symbol"] == "^VIX"), {}).get("price")
    vtxt = f" VIX {vix:.1f}." if vix else ""
    chg = spy.get("change", 0) or 0
    lines = {
        "excited": f"Risk-on. S&P 500 {chg:+.1f}%.{vtxt} Breakouts tend to follow through on days like this; size normally.",
        "happy": f"Constructive tape. S&P 500 {chg:+.1f}%.{vtxt} Good window to run the scanners and review A-grade setups.",
        "neutral": f"Range day. S&P 500 {chg:+.1f}%.{vtxt} Favour pullbacks to support over chasing.",
        "worried": f"Risk-off. S&P 500 {chg:+.1f}%.{vtxt} Tighten stops, cut size, wait for the dust to settle.",
    }
    top = sorted(cards_from("swing", 20) + cards_from("longterm", 10) + cards_from("intraday", 10),
                 key=lambda c: c.get("score") or 0, reverse=True)
    seen, summons = set(), []
    for c in top:
        if c["symbol"] not in seen:
            seen.add(c["symbol"]); summons.append(c)
    col = gacha.load_collection()
    return clean({
        "player": player_view(), "realm": realm, "mascot": {"mood": mood, "line": lines[mood]},
        "summons": summons[:8], "focus": market_focus(), "classic_url": CLASSIC_URL,
        "free_summon": col.get("last_free") != date.today().isoformat(),
        "arena": arena_summary(), "missions": {k: {"count": len(latest_df(k)), "scanned_at": scanned_at(k), "label": v[3]}
                                                for k, v in SCANNERS.items()},
        "ai_enabled": bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("GEMINI_API_KEY")),
    })


@app.post("/api/checkin")
def checkin():
    return {"events": act("daily_login"), "player": player_view()}


@app.get("/api/player")
def player():
    return player_view()


# ── gacha ───────────────────────────────────────────────────────────────────

@app.post("/api/summon")
def do_summon():
    pool = []
    for k in SCANNERS:
        pool += cards_from(k, 60)
    col = gacha.load_collection()
    try:
        got = gacha.summon(pool, col)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    gacha.save_collection(col)
    events = act("summon", ssr=got["rarity"] == "SSR", collection_size=len(col["cards"])) if got["free"] else []
    return clean({"card": got, "events": events, "player": player_view()})


@app.get("/api/collection")
def collection():
    col = gacha.load_collection()
    cards = sorted(col["cards"].values(), key=lambda c: (-(c.get("stars") or 0), -(c.get("score") or 0)))
    legacy = {"Swing Hunt": "Swing", "Lightning Raid": "Intraday", "Long Expedition": "Long-term", "Oracle": "Intel"}
    for c in cards:  # cards saved before the tactical rename
        c["class"] = gacha.hero_class(str(c.get("setup", "")).upper().replace(" ", "_"))
        c["colour"] = gacha.rarity(c.get("score"))["colour"]
        c["scanner"] = legacy.get(c.get("scanner"), c.get("scanner"))
    return clean({"cards": cards, "pulls": col.get("pulls", 0)})


# ── missions (scanners) ─────────────────────────────────────────────────────

@app.get("/api/missions/{kind}")
def mission(kind: str):
    if kind not in SCANNERS:
        raise HTTPException(404, "Unknown mission")
    return {"kind": kind, "label": SCANNERS[kind][3], "cards": cards_from(kind, 200), "scanned_at": scanned_at(kind)}


@app.post("/api/missions/{kind}/run")
def run_mission(kind: str):
    import importlib
    from app.shared.universe import get_universe

    if kind not in SCANNERS:
        raise HTTPException(404, "Unknown mission")
    scan = importlib.import_module(f"app.{kind}.scanner")
    outs = importlib.import_module(SCANNERS[kind][0])
    cfg = importlib.import_module(f"app.{kind}.config")
    symbols = get_universe(kind)  # Loadout decides: S&P 500 / ETFs / both / watchlist

    def fn(progress):
        df = scan.run_scan(symbols, cfg.DEFAULT_MODE, progress_cb=progress)
        if df is not None and not df.empty:
            outs.save_outputs(df, cfg.DEFAULT_MODE)
        from app.shared.parallel import get_report
        rep = get_report(df) or {}
        events = act("scan") if df is not None and not df.empty else []
        from app.shared.marketdata import LAST_PRESCREEN
        return {"found": 0 if df is None else len(df), "report": rep, "events": events,
                "prescreen": dict(LAST_PRESCREEN)}

    return {"job": start_job(f"scan:{kind}", fn)}


# ── oracle (research) ───────────────────────────────────────────────────────

ORACLE_CACHE: dict = {}


@app.post("/api/oracle/{ticker}")
def oracle(ticker: str):
    from app.research.config import DEFAULT_MODE
    from ui.research import _run_research

    t = ticker.strip().upper()

    def fn(progress):
        progress(0, 3, f"Reading the stars for {t}...")
        r = _run_research(t, DEFAULT_MODE)
        raw, s, a = r["raw"], r["scores"], r["analysis"]
        hist = r["hist"]
        closes = []
        if hist is not None and not hist.empty:
            h = hist.tail(180)
            closes = [{"d": str(i)[:10], "c": round(float(v), 2)} for i, v in h["Close"].items()]
        card = gacha.card(t, s.total_score, raw.get("investment_bucket"), "Intel", raw.get("current_price"),
                          {"name": raw.get("company_name") or raw.get("long_name"), "sector": raw.get("sector"),
                           "grade": s.signal_quality})
        stats = {"Quality": s.quality_score, "Growth": s.growth_score, "Value": s.valuation_score,
                 "Balance": s.balance_sheet_score, "Profit": s.profitability_score, "Event": s.event_score}
        ORACLE_CACHE[t] = (raw, s, a.get("data_confidence"))
        out = {
            "card": card, "stats": stats, "closes": closes,
            "summary": a.get("executive_summary"), "thesis": raw.get("thesis"),
            "bucket": raw.get("investment_bucket"), "hint": raw.get("strategy_hint"),
            "flags": raw.get("caution_flags") or [], "swot": a.get("swot"), "conclusion": a.get("conclusion"),
            "confidence": a.get("data_confidence"), "regime": a.get("market_regime"),
            "metrics": {k: raw.get(k) for k in ("current_price", "daily_return_pct", "return_20d_pct", "rsi_14",
                                                 "pct_from_52w_high", "trailing_pe", "forward_pe", "revenue_growth",
                                                 "profit_margin", "debt_to_equity", "dividend_yield", "market_cap",
                                                 "days_to_earnings", "analyst_target_mean", "fifty_two_week_low",
                                                 "fifty_two_week_high")},
            "events": act("research"),
        }
        return out

    return {"job": start_job(f"oracle:{t}", fn)}


@app.post("/api/oracle/{ticker}/ai")
def oracle_ai(ticker: str):
    from app.shared import ai

    t = ticker.strip().upper()
    if t not in ORACLE_CACHE:
        raise HTTPException(400, "Consult the Oracle for this ticker first.")
    raw, s, conf = ORACLE_CACHE[t]
    try:
        out = ai.summarize_stock(ai.stock_facts(raw, s, conf))
    except ai.AIError as exc:
        raise HTTPException(400, str(exc))
    return clean({"ai": out, "events": act("ai_summary")})


# ── arena (paper trading) ───────────────────────────────────────────────────

class Trade(BaseModel):
    ticker: str
    dollars: float = 10_000


def arena_summary() -> dict:
    from app.paper import engine, manual, runner
    you, claude = manual.load_you(), runner.load_account()
    out = {"you": None, "claude": None, "board": []}
    if you:
        eq = engine.equity(you, {})  # cash + positions at their last known price
        start = engine.BotConfig.from_dict(you["config"]).starting_cash
        out["you"] = {"equity": eq, "return_pct": (eq / start - 1) * 100, "cash": you["cash"],
                      "positions": [{"symbol": k, "qty": p["qty"], "entry": p["entry_price"],
                                     "last": p.get("last_price", p["entry_price"]),
                                     "pnl": (p.get("last_price", p["entry_price"]) - p["entry_price"]) * p["qty"],
                                     "ret": (p.get("last_price", p["entry_price"]) / p["entry_price"] - 1) * 100}
                                    for k, p in you["positions"].items()],
                      "trades": you["trades"][-20:][::-1], "wins": sum(1 for t in you["trades"] if t["pnl"] > 0),
                      "curve": you["equity_curve"], "created": you.get("created")}
        out["board"] = manual.scoreboard(you, claude)
    if claude:
        s = engine.stats(claude)
        out["claude"] = {"equity": s["equity"], "return_pct": s["return_pct"], "trades": s["trades"],
                         "win_rate": s["win_rate_pct"], "open": s["open_positions"], "last_date": claude.get("last_date"),
                         "log": claude["log"][-12:][::-1], "curve": claude["equity_curve"]}
    return clean(out)


@app.get("/api/arena")
def arena():
    return arena_summary()


@app.post("/api/arena/start")
def arena_start():
    from app.paper import manual
    if manual.load_you() is None:
        manual.reset_you()
    return arena_summary()


@app.post("/api/arena/buy")
def arena_buy(t: Trade):
    from app.paper import manual
    you = manual.load_you() or manual.reset_you()
    price, day = manual.latest_price(t.ticker)
    try:
        msg = manual.buy(you, t.ticker, t.dollars, price, day or date.today().isoformat())
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    manual.save_you(you)
    return {"message": msg, "events": act("trade"), "arena": arena_summary()}


@app.post("/api/arena/sell")
def arena_sell(t: Trade):
    from app.paper import manual
    you = manual.load_you()
    if you is None:
        raise HTTPException(400, "Start your account first.")
    price, day = manual.latest_price(t.ticker)
    try:
        tr = manual.sell(you, t.ticker.upper(), price, day or date.today().isoformat())
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    manual.save_you(you)
    wins = sum(1 for x in you["trades"] if x["pnl"] > 0)
    return clean({"trade": tr, "events": act("trade", wins=wins), "arena": arena_summary()})


@app.post("/api/arena/refresh")
def arena_refresh():
    from app.paper import manual, runner
    you = manual.load_you()
    if you is None:
        raise HTTPException(400, "Start your account first.")
    prices, day = {}, None
    for s_ in list(you["positions"]) + ["SPY"]:
        p_, d_ = manual.latest_price(s_)
        if p_ is not None:
            prices[s_] = p_
            day = max(day or d_, d_)
    if day is None:
        raise HTTPException(503, "Couldn't reach Yahoo Finance; try again in a minute.")
    manual.mark_to_market(you, prices, prices.get("SPY"), day)
    manual.save_you(you)
    board = {r["name"]: r["return_pct"] for r in manual.scoreboard(you, runner.load_account())}
    mine, n = board.get("You", 0), len(you["equity_curve"])
    events = act("daily_login", wins=sum(1 for x in you["trades"] if x["pnl"] > 0),
                 beat_spy=n >= 5 and mine > board.get("S&P 500 (SPY)", 1e9),
                 beat_claude=n >= 5 and mine > board.get("Claude bot", 1e9))
    return {"events": events, "arena": arena_summary()}


@app.post("/api/arena/claude-step")
def claude_step():
    from app.paper import runner

    def fn(progress):
        acct, msgs = runner.run_live_step(progress_cb=progress)
        return {"messages": msgs, "events": act("paper_step"), "arena": arena_summary()}

    return {"job": start_job("claude-step", fn)}


@app.post("/api/arena/replay")
def replay(days: int = 60, n: int = 80):
    from app.paper import engine, runner

    def fn(progress):
        acct = runner.run_replay(runner.replay_universe(max(10, min(n, 200))), days=max(10, min(days, 250)),
                                 progress_cb=progress)
        s = engine.stats(acct)
        return {"stats": s, "curve": acct["equity_curve"], "log": acct["log"][-30:][::-1],
                "trades": acct["trades"][-40:][::-1], "events": act("replay")}

    return {"job": start_job("replay", fn)}


# ── static client ───────────────────────────────────────────────────────────

if os.path.isdir(os.path.join(DIST, "assets")):
    app.mount("/assets", StaticFiles(directory=os.path.join(DIST, "assets")), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    target = os.path.join(DIST, path)
    if path and os.path.isfile(target):
        return FileResponse(target)
    index = os.path.join(DIST, "index.html")
    if os.path.isfile(index):
        return FileResponse(index)
    return JSONResponse({"error": "Game client not built. Run: cd game-client && npm install && npm run build"}, 503)


def _port_open(port: int) -> bool:
    import socket
    with socket.socket() as sk:
        sk.settimeout(0.5)
        return sk.connect_ex(("127.0.0.1", port)) == 0


def ensure_classic():
    """Start the Classic Streamlit app (Armory pages) unless it is already up; log to data/logs/classic.log."""
    import atexit
    import subprocess
    if os.environ.get("FINVISION_NO_CLASSIC") == "1":
        return None
    log_dir = os.path.join(SCANNER_DIR, "data", "logs")
    os.makedirs(log_dir, exist_ok=True)
    pid_path = os.path.join(log_dir, "classic.pid")
    try:  # a Classic left over from a closed window runs old code: replace it
        with open(pid_path) as fh:
            os.kill(int(fh.read().strip()), 15)
        for _ in range(20):
            if not _port_open(8501):
                break
            time.sleep(0.25)
    except (OSError, ValueError):
        pass
    if _port_open(8501):
        return None  # something else already serves Classic
    log = open(os.path.join(log_dir, "classic.log"), "w", encoding="utf-8", errors="replace")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", os.path.join(SCANNER_DIR, "app.py"), "--server.port", "8501",
         "--server.headless", "true", "--browser.gatherUsageStats", "false"],
        cwd=os.path.dirname(SCANNER_DIR),  # repo root, so .streamlit/config.toml (theme) is picked up
        stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
    with open(pid_path, "w") as fh:
        fh.write(str(proc.pid))
    atexit.register(lambda: proc.poll() is None and proc.terminate())
    print("Classic tools starting at http://localhost:8501 (log: scanner/data/logs/classic.log)")
    return proc


if __name__ == "__main__":
    import logging
    import uvicorn
    import webbrowser

    logging.getLogger("yfinance").setLevel(logging.CRITICAL)  # ETFs have no fundamentals: don't spam 404s
    ensure_classic()
    if os.environ.get("FINVISION_BOT", "1") != "0":
        from app.live.bot import get_bot
        get_bot().start()  # paper-trading bot: trades in market hours, studies after the close
    port = int(os.environ.get("FINVISION_GAME_PORT", "8600"))
    if "--no-browser" not in sys.argv:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://localhost:{port}")).start()
    uvicorn.run(app, host=os.environ.get("FINVISION_HOST", "127.0.0.1"), port=port, log_level="warning")
