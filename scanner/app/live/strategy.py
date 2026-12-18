"""Trading rules shared by the live bot and the after-hours study, so a tuned parameter means the same thing in both.

Playbooks
  ORB   Opening-range breakout on 5-minute bars. Long stock when a bar closes above the opening-range high,
        above VWAP, on relative volume >= rvol_min. Stop = opening-range low (capped at stop_atr x ATR);
        target = target_r x risk. Flattened before the close. High-conviction setups (rvol >= option_rvol)
        are expressed with a ~0.6-delta call instead (bullish) — premium is the risk.
  FADE  Mirror of ORB for weak names: closes below the opening-range low, below VWAP, while SPY is red
        -> buy a put (we don't short stock).
  SWING Top-scoring names from the latest Swing scan, bought once the day's trend confirms
        (price above VWAP and yesterday's close). ATR stop/target, held up to swing_max_days.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, fields

import numpy as np
import pandas as pd

# (min, max) for every tunable parameter: the tuner and the AI can never move outside these.
BOUNDS = {
    "capital_usd": (1000.0, 10_000_000.0),
    "risk_per_trade_pct": (0.1, 2.0),
    "max_positions": (2, 15),
    "max_position_pct": (3.0, 35.0),
    "daily_loss_limit_pct": (0.5, 5.0),
    "orb_minutes": (5, 30),
    "rvol_min": (1.0, 3.0),
    "target_r": (1.0, 4.0),
    "stop_atr": (0.5, 3.0),
    "entry_until_min": (60, 330),
    "option_rvol": (1.5, 5.0),
    "option_risk_pct": (0.1, 10.0),
    "max_open_options": (0, 6),
    "spread_min_rr": (0.5, 3.0),
    "iv_hv_max": (1.0, 3.0),
    "spread_take_profit_pct": (30, 90),
    "spread_stop_pct": (25, 70),
    "option_take_profit_pct": (20, 150),
    "option_stop_pct": (20, 60),
    "swing_min_score": (60, 90),
    "swing_risk_pct": (0.1, 2.0),
    "swing_max_days": (3, 20),
}


@dataclass
class Params:
    capital_usd: float = 5000.0          # the bot's own budget, whatever the broker's paper balance is
    daily_target_usd: float = 50.0       # what "a good day" means; the bot eases off once it's banked
    risk_per_trade_pct: float = 1.0      # % of bot equity lost if an intraday stop is hit
    max_positions: int = 4
    max_position_pct: float = 25.0       # % of bot equity in any one name
    daily_loss_limit_pct: float = 3.0    # stop opening trades (and flatten intraday) past this loss
    pdt_guard: bool = True               # under $25k: max 3 day trades per 5 sessions (FINRA pattern-day-trader rule)
    orb_minutes: int = 15
    rvol_min: float = 1.5
    target_r: float = 2.0
    stop_atr: float = 1.0                # cap on stop distance in daily-ATR multiples
    entry_until_min: int = 240           # no new intraday entries after open + N minutes
    use_options: bool = True
    option_rvol: float = 2.5
    option_risk_pct: float = 5.0         # % of bot equity paid in premium / debit per option trade (= its max loss)
    max_open_options: int = 2
    use_spreads: bool = True             # debit spreads first (cheaper, defined risk); single leg only if no spread fits
    spread_min_rr: float = 1.0           # spread must pay at least 1x its cost at the short strike
    iv_hv_max: float = 1.5               # skip buying options when implied vol > 1.5x realised vol
    spread_take_profit_pct: float = 60.0 # close a spread at 60% of its max gain
    spread_stop_pct: float = 50.0        # close a spread after losing 50% of the debit
    swing_options: bool = True           # swing setups as 30-60 DTE call spreads when they fit the budget
    swing_opt_min_dte: int = 30
    swing_opt_max_dte: int = 60
    option_take_profit_pct: float = 60.0
    option_stop_pct: float = 35.0
    option_min_dte: int = 14
    option_max_dte: int = 45
    use_swing: bool = True
    swing_min_score: float = 72.0
    swing_risk_pct: float = 1.0
    swing_max_days: int = 10

    @classmethod
    def from_dict(cls, d: dict | None) -> "Params":
        names = {f.name for f in fields(cls)}
        p = cls(**{k: v for k, v in (d or {}).items() if k in names})
        return clamp(p)

    def to_dict(self) -> dict:
        return asdict(self)


def clamp(p: Params) -> Params:
    for k, (lo, hi) in BOUNDS.items():
        v = getattr(p, k)
        v = max(lo, min(hi, v))
        setattr(p, k, int(round(v)) if isinstance(getattr(Params, k, 0), int) and not isinstance(getattr(Params, k), bool) else v)
    return p


# ── indicators on intraday bars ──────────────────────────────────────────────

def session_bars(df: pd.DataFrame, day) -> pd.DataFrame:
    idx = df.index.tz_convert("America/New_York") if df.index.tz is not None else df.index
    m = (idx.date == day) & (idx.time >= pd.Timestamp("09:30").time()) & (idx.time < pd.Timestamp("16:00").time())
    out = df[m].copy()
    out.index = idx[m]
    return out


def vwap(day: pd.DataFrame) -> pd.Series:
    tp = (day["High"] + day["Low"] + day["Close"]) / 3
    return (tp * day["Volume"]).cumsum() / day["Volume"].cumsum().replace(0, np.nan)


def daily_atr(daily: pd.DataFrame, n: int = 14) -> float:
    if daily is None or len(daily) < n + 1:
        return float("nan")
    h, l, c = daily["High"], daily["Low"], daily["Close"].shift()
    tr = pd.concat([h - l, (h - c).abs(), (l - c).abs()], axis=1).max(axis=1)
    return float(tr.iloc[-n:].mean())


def volume_baseline(history: pd.DataFrame, lookback_days: int = 20) -> np.ndarray:
    """Average cumulative session volume by bar number over the last `lookback_days` sessions."""
    if history is None or history.empty:
        return np.array([])
    idx = history.index.tz_convert("America/New_York") if history.index.tz is not None else history.index
    t = idx.time
    m = (t >= pd.Timestamp("09:30").time()) & (t < pd.Timestamp("16:00").time())
    h = history[m]
    d = idx[m].date
    rows = [g["Volume"].to_numpy().cumsum() for _, g in h.groupby(d)][-lookback_days:]
    if not rows:
        return np.array([])
    n = max(len(r) for r in rows)
    mat = np.full((len(rows), n), np.nan)
    for i, r in enumerate(rows):
        mat[i, : len(r)] = r
    return np.nanmean(mat, axis=0)


def rel_volume(day: pd.DataFrame, baseline: np.ndarray) -> float:
    k = len(day) - 1
    if k < 0 or len(baseline) <= k or not baseline[k]:
        return float("nan")
    return float(day["Volume"].iloc[: k + 1].sum() / baseline[k])


# ── signals ─────────────────────────────────────────────────────────────────

def orb_signal(day: pd.DataFrame, baseline: np.ndarray, atr: float, p: Params, bar_minutes: int = 5,
               spy_change_pct: float = 0.0) -> dict | None:
    """Look at today's bars so far; return the most recent breakout/breakdown signal, if any.

    Returns {side: LONG|SHORT, entry, stop, target, rvol, conviction, bar_time} or None.
    """
    n_or = max(1, int(p.orb_minutes // bar_minutes))
    if len(day) <= n_or:
        return None
    or_hi = float(day["High"].iloc[:n_or].max())
    or_lo = float(day["Low"].iloc[:n_or].min())
    vw = vwap(day)
    last = day.iloc[-1]
    close, t = float(last["Close"]), day.index[-1]
    minutes = (t.hour * 60 + t.minute) - (9 * 60 + 30)
    if minutes > p.entry_until_min:
        return None
    rv = rel_volume(day, baseline)
    if not (rv >= p.rvol_min):
        return None
    cap = p.stop_atr * atr if atr and math.isfinite(atr) else float("inf")
    prev_close = float(day["Close"].iloc[-2])
    if close > or_hi and prev_close <= or_hi * 1.003 and close > float(vw.iloc[-1]):
        stop = max(or_lo, close - cap)
        risk = close - stop
        if risk <= close * 0.002:
            return None
        return {"side": "LONG", "entry": close, "stop": stop, "target": close + p.target_r * risk, "rvol": rv,
                "conviction": rv >= p.option_rvol, "bar_time": t.isoformat(), "or_high": or_hi, "or_low": or_lo,
                "vwap": float(vw.iloc[-1]), "atr": atr, "stop_basis": "opening-range low" if stop == or_lo else f"{p.stop_atr:g}x ATR cap"}
    if close < or_lo and prev_close >= or_lo * 0.997 and close < float(vw.iloc[-1]) and spy_change_pct < 0:
        stop = min(or_hi, close + cap)
        risk = stop - close
        if risk <= close * 0.002:
            return None
        return {"side": "SHORT", "entry": close, "stop": stop, "target": close - p.target_r * risk, "rvol": rv,
                "conviction": True, "bar_time": t.isoformat(), "or_high": or_hi, "or_low": or_lo,
                "vwap": float(vw.iloc[-1]), "atr": atr, "stop_basis": "opening-range high" if stop == or_hi else f"{p.stop_atr:g}x ATR cap"}
    return None


def size_stock(equity: float, entry: float, stop: float, risk_pct: float, max_pos_pct: float, cash: float) -> int:
    risk = abs(entry - stop)
    if risk <= 0 or entry <= 0:
        return 0
    qty = math.floor(equity * risk_pct / 100 / risk)
    qty = min(qty, math.floor(equity * max_pos_pct / 100 / entry), math.floor(cash * 0.98 / entry))
    return max(0, qty)


def pick_option(chain: list[dict], spot: float, side: str, p: Params, budget: float | None = None) -> dict | None:
    """Prefer ~0.6 delta (first in-the-money strike); with a small budget step toward at-the-money (max 5% OTM)
    until one contract fits. Liquid only: bid>0, spread < 15% of mid, OI >= 100."""
    kind = "C" if side == "LONG" else "P"
    opts = [o for o in chain if o["type"] == kind and o["bid"] > 0 and o["ask"] > 0 and o["mid"] > 0.2
            and (o["ask"] - o["bid"]) / o["mid"] < 0.15 and o["oi"] >= 100 and p.option_min_dte <= o["dte"] <= p.option_max_dte]
    if not opts:
        return None
    if kind == "C":
        itm = sorted([o for o in opts if o["strike"] <= spot], key=lambda o: -o["strike"])
        otm = sorted([o for o in opts if spot < o["strike"] <= spot * 1.05], key=lambda o: o["strike"])
    else:
        itm = sorted([o for o in opts if o["strike"] >= spot], key=lambda o: o["strike"])
        otm = sorted([o for o in opts if spot * 0.95 <= o["strike"] < spot], key=lambda o: -o["strike"])
    ladder = itm[:1] + otm
    if budget is None:
        return ladder[0] if ladder else None
    for o in ladder:
        if o["mid"] * 100 <= budget:
            return o
    return None


def option_budget(equity: float, p: Params, cash: float) -> float:
    return min(equity * p.option_risk_pct / 100, cash * 0.5)


def size_option(equity: float, premium: float, p: Params, cash: float) -> int:
    if premium <= 0:
        return 0
    return max(0, math.floor(option_budget(equity, p, cash) / (premium * 100)))


# ── replay of the ORB playbook on intraday history (used by the study/tuner) ─────

def prepare_days(intraday: dict[str, pd.DataFrame], dailies: dict[str, pd.DataFrame]) -> list[dict]:
    """Pre-split history into per-symbol sessions with the arrays the replay needs (done once per study)."""
    out = []
    for sym, df in intraday.items():
        if df is None or df.empty:
            continue
        df = df.copy()
        df.index = df.index.tz_convert("America/New_York") if df.index.tz is not None else df.index
        t = df.index.time
        df = df[(t >= pd.Timestamp("09:30").time()) & (t < pd.Timestamp("16:00").time())]
        groups = [(d, g) for d, g in df.groupby(df.index.date)]
        daily = dailies.get(sym)
        cum_hist: list[np.ndarray] = []
        for d, g in groups:
            vol = g["Volume"].to_numpy(dtype=float)
            if len(g) >= 20 and len(cum_hist) >= 5:
                prev = cum_hist[-20:]
                n = len(vol)
                mat = np.full((len(prev), n), np.nan)
                for i, r in enumerate(prev):
                    k = min(n, len(r))
                    mat[i, :k] = r[:k]
                base = np.nanmean(mat, axis=0)
                dly = daily[daily.index.date < d] if daily is not None and len(daily) else None
                hi, lo, cl = (g[c].to_numpy(dtype=float) for c in ("High", "Low", "Close"))
                tp = (hi + lo + cl) / 3
                cv = np.cumsum(vol)
                out.append({"symbol": sym, "date": d, "high": hi, "low": lo, "close": cl, "vwap": np.cumsum(tp * vol) / np.where(cv > 0, cv, np.nan),
                            "rvol": cv / np.where(base > 0, base, np.nan), "minutes": np.array([(x.hour * 60 + x.minute) - 570 for x in g.index]),
                            "atr": daily_atr(dly) if dly is not None else float("nan")})
            cum_hist.append(np.cumsum(vol))
    return out


def replay_orb(days: list[dict], p: Params, equity: float = 1_000_000.0, bar_minutes: int = 5, only_dates: set | None = None) -> dict:
    """Vectorised replay of the live ORB long rule (same conditions as orb_signal) on prepared sessions."""
    trades = []
    n_or = max(1, int(p.orb_minutes // bar_minutes))
    for s in days:
        if only_dates is not None and s["date"] not in only_dates:
            continue
        hi, lo, cl, vw, rv, mins = s["high"], s["low"], s["close"], s["vwap"], s["rvol"], s["minutes"]
        n = len(cl)
        if n <= n_or + 1:
            continue
        or_hi, or_lo = hi[:n_or].max(), lo[:n_or].min()
        prev = np.concatenate([[np.inf], cl[:-1]])
        ok = (cl > or_hi) & (prev <= or_hi * 1.003) & (cl > vw) & (rv >= p.rvol_min) & (mins <= p.entry_until_min)
        ok[: n_or] = False
        hits = np.flatnonzero(ok)
        if not len(hits):
            continue
        i = int(hits[0])
        entry = cl[i]
        cap = p.stop_atr * s["atr"] if math.isfinite(s["atr"]) else np.inf
        stop = max(or_lo, entry - cap)
        risk = entry - stop
        if risk <= entry * 0.002:
            continue
        target = entry + p.target_r * risk
        qty = size_stock(equity, entry, stop, p.risk_per_trade_pct, p.max_position_pct, equity)
        if qty <= 0:
            continue
        exit_px, why = cl[-1], "close"
        after = slice(i + 1, n)
        stop_hit = np.flatnonzero(lo[after] <= stop)
        tgt_hit = np.flatnonzero(hi[after] >= target)
        eod = np.flatnonzero(mins[after] >= 380)  # 15:50
        cands = [(stop_hit[0], stop, "stop") if len(stop_hit) else None, (tgt_hit[0], target, "target") if len(tgt_hit) else None,
                 (eod[0], cl[i + 1 + eod[0]], "eod") if len(eod) else None]
        cands = [c for c in cands if c]
        if cands:
            _, exit_px, why = min(cands, key=lambda c: (c[0], 0 if c[2] == "stop" else 1))
        pnl = (exit_px - entry) * qty - entry * qty * 0.0006
        trades.append({"date": s["date"].isoformat(), "symbol": s["symbol"], "pnl": float(pnl), "r": float((exit_px - entry) / risk), "exit": why})
    return summarize(trades)


def summarize(trades: list[dict]) -> dict:
    if not trades:
        return {"trades": 0, "days": 0, "total": 0.0, "per_day": 0.0, "win_rate": 0.0, "avg_r": 0.0, "worst_day": 0.0, "daily": {}}
    df = pd.DataFrame(trades)
    daily = df.groupby("date")["pnl"].sum()
    return {"trades": int(len(df)), "days": int(len(daily)), "total": round(float(df["pnl"].sum()), 2),
            "per_day": round(float(daily.mean()), 2), "win_rate": round(float((df["pnl"] > 0).mean() * 100), 1),
            "avg_r": round(float(df["r"].mean()), 3), "worst_day": round(float(daily.min()), 2),
            "green_days_pct": round(float((daily > 0).mean() * 100), 1), "daily": {k: round(v, 2) for k, v in daily.items()}}
