"""Bulk market data + scan universe + liquidity prescreen.

Why: scanning 560 tickers one request at a time is the slowest part of
FinVision. Here daily bars for the whole universe are fetched once on a wide thread
pool; ``get_daily_history`` then serves every scanner from that
in-memory store. Fundamentals and earnings dates (slow, change rarely) are
cached on disk for a day.

Universe (Loadout setting ``universe``):
  sp500_etf (default) · sp500 · etf · watchlist
Prescreen (applied to lists longer than PRESCREEN_MIN_LIST):
  price >= min_price · 20-day avg dollar volume >= min_dollar_vol_m ($M)
  · today's volume / 20-day avg >= min_rel_vol (0 = off)
"""
from __future__ import annotations

import csv
import json
import os
import re
import threading
import time
from datetime import date, datetime, timedelta

import pandas as pd

_HERE = os.path.dirname(os.path.abspath(__file__))
_DATA = os.path.join(_HERE, "universe_data")  # bundled lists (a folder named data/ is gitignored)
_SCANNER_DIR = os.path.dirname(os.path.dirname(_HERE))
CACHE_DIR = os.path.join(_SCANNER_DIR, "data", "cache")
SP500_URL = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
PRESCREEN_MIN_LIST = 40
STORE_TTL = 15 * 60  # seconds a bulk-downloaded history stays fresh

DEFAULT_FILTERS = {"universe": "sp500_etf", "min_price": 5.0, "min_dollar_vol_m": 20.0, "min_rel_vol": 0.0}


# ── universe ────────────────────────────────────────────────────────────────

def _read_csv(path: str) -> list[dict]:
    try:
        with open(path, encoding="utf-8") as fh:
            return list(csv.DictReader(fh))
    except OSError:
        return []


def _sp500_rows() -> list[dict]:
    """S&P 500 constituents: refreshed weekly into data/cache, else the bundled snapshot."""
    cached = os.path.join(CACHE_DIR, "sp500.csv")
    fresh = os.path.exists(cached) and time.time() - os.path.getmtime(cached) < 7 * 86400
    if not fresh and os.environ.get("FINVISION_OFFLINE") != "1":
        try:
            import requests
            r = requests.get(SP500_URL, timeout=10)
            if r.ok and r.text.count("\n") > 450:
                rows = list(csv.DictReader(r.text.splitlines()))
                os.makedirs(CACHE_DIR, exist_ok=True)
                with open(cached, "w", newline="", encoding="utf-8") as fh:
                    w = csv.writer(fh)
                    w.writerow(["symbol", "name", "sector", "sub_industry"])
                    for x in rows:
                        w.writerow([x["Symbol"].replace(".", "-"), x["Security"], x["GICS Sector"], x["GICS Sub-Industry"]])
                fresh = True
        except Exception:
            pass
    rows = _read_csv(cached) if os.path.exists(cached) else []
    return rows or _read_csv(os.path.join(_DATA, "sp500.csv"))


def universe_rows(name: str | None = None) -> list[dict]:
    from app.shared.prefs import load_prefs
    name = name or load_prefs().get("universe", DEFAULT_FILTERS["universe"])
    if name == "watchlist":
        path = os.path.join(_SCANNER_DIR, "watchlist.txt")
        syms = []
        if os.path.exists(path):
            syms = [ln.strip().upper() for ln in open(path, encoding="utf-8") if ln.strip() and not ln.startswith("#")]
        if syms:
            return [{"symbol": s, "name": "", "sector": "", "sub_industry": ""} for s in syms]
        name = "sp500_etf"
    rows = []
    if name in ("sp500", "sp500_etf"):
        rows += _sp500_rows()
    if name in ("etf", "sp500_etf"):
        rows += _read_csv(os.path.join(_DATA, "etfs.csv"))
    seen, out = set(), []
    for r in rows:
        if r["symbol"] not in seen:
            seen.add(r["symbol"]); out.append(r)
    return out


def universe(name: str | None = None) -> list[str]:
    return [r["symbol"] for r in universe_rows(name)]


_ETFS: set = set()


def is_etf(symbol: str) -> bool:
    if not _ETFS:
        _ETFS.update(r["symbol"] for r in _read_csv(os.path.join(_DATA, "etfs.csv")))
    return symbol.upper() in _ETFS


_SECTORS: dict = {}


def sector_map() -> dict[str, str]:
    if not _SECTORS:
        _SECTORS.update({r["symbol"]: r.get("sector", "") for r in universe_rows("sp500_etf")})
    return _SECTORS


# ── bulk daily-bar store ────────────────────────────────────────────────────

_STORE: dict[str, tuple[float, pd.DataFrame]] = {}
_LOCK = threading.Lock()


def _period_start(period: str) -> pd.Timestamp | None:
    m = re.fullmatch(r"(\d+)(d|mo|y|wk)", str(period))
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    days = {"d": n, "wk": 7 * n, "mo": 31 * n, "y": 366 * n}[unit]
    return pd.Timestamp(datetime.now() - timedelta(days=days))


def from_store(symbol: str, period: str) -> pd.DataFrame | None:
    with _LOCK:
        hit = _STORE.get(symbol)
    if not hit or time.time() - hit[0] > STORE_TTL:
        return None
    df = hit[1]
    start = _period_start(period)
    if start is not None:
        idx = df.index.tz_localize(None) if getattr(df.index, "tz", None) is not None else df.index
        df = df[idx >= start]
    return df.copy()


def put_store(symbol: str, df: pd.DataFrame) -> None:
    with _LOCK:
        _STORE[symbol] = (time.time(), df)


PRICE_WORKERS = int(os.environ.get("FINVISION_PRICE_WORKERS", "16"))


def _fetch_many(symbols: list[str], fetch, progress_cb=None, label="Downloading prices") -> int:
    """Run ``fetch(sym) -> DataFrame|None`` over symbols on a thread pool (Ticker.history per symbol;
    yf.download's own threading can stall inside a server thread). Returns # loaded."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    loaded, total = 0, len(symbols)
    if not total:
        return 0
    with ThreadPoolExecutor(max_workers=min(PRICE_WORKERS, total)) as pool:
        futs = {pool.submit(fetch, s): s for s in symbols}
        for i, f in enumerate(as_completed(futs)):
            try:
                if f.result() is not None:
                    loaded += 1
            except Exception:
                pass
            if progress_cb and (i % 10 == 0 or i == total - 1):
                try:
                    progress_cb(i, total, f"{label} {i + 1}/{total}")
                except Exception:
                    pass
    return loaded


def prime_daily(symbols: list[str], period: str = "2y", progress_cb=None) -> int:
    """Load daily bars for every symbol not already fresh in the store. Returns # loaded."""
    import yfinance as yf

    need = [s for s in dict.fromkeys(symbols) if from_store(s, "5d") is None]

    def fetch(sym):
        df = yf.Ticker(sym).history(period=period, interval="1d", auto_adjust=True)
        if df is None or df.empty or "Close" not in df:
            return None
        df.index = pd.to_datetime(df.index)
        put_store(sym, df)
        return df

    return _fetch_many(need, fetch, progress_cb, "Downloading prices")


_INTRA: dict[tuple, tuple[float, pd.DataFrame]] = {}
INTRA_TTL = 120


def intraday_from_store(symbol: str, period: str, interval: str) -> pd.DataFrame | None:
    hit = _INTRA.get((symbol, period, interval))
    if not hit or time.time() - hit[0] > INTRA_TTL:
        return None
    return hit[1].copy()


def prime_intraday(symbols: list[str], period: str = "1d", interval: str = "5m", progress_cb=None) -> int:
    import yfinance as yf

    def fetch(sym):
        df = yf.Ticker(sym).history(period=period, interval=interval, auto_adjust=True)
        if df is None or df.empty:
            return None
        df.index = pd.to_datetime(df.index)
        _INTRA[(sym, period, interval)] = (time.time(), df)
        return df

    return _fetch_many(list(dict.fromkeys(symbols)), fetch, progress_cb, "Downloading intraday bars")


# ── prescreen ───────────────────────────────────────────────────────────────

def liquidity(df: pd.DataFrame) -> dict | None:
    if df is None or len(df) < 21 or "Volume" not in df:
        return None
    close, vol = df["Close"].astype(float), df["Volume"].astype(float)
    avg_vol = vol.iloc[-21:-1].mean()
    return {"price": float(close.iloc[-1]),
            "dollar_vol_m": float((close.iloc[-21:-1] * vol.iloc[-21:-1]).mean() / 1e6),
            "rel_vol": float(vol.iloc[-1] / avg_vol) if avg_vol > 0 else 0.0}


def filters() -> dict:
    from app.shared.prefs import load_prefs
    p = load_prefs()
    return {k: p.get(k, v) for k, v in DEFAULT_FILTERS.items()}


def prescreen(symbols: list[str], progress_cb=None, f: dict | None = None) -> tuple[list[str], dict]:
    """Bulk-download bars, then keep liquid names. Returns (kept symbols, summary)."""
    f = {**filters(), **(f or {})}
    t0 = time.time()
    prime_daily(symbols, progress_cb=progress_cb)
    kept, dropped = [], {"no_data": 0, "price": 0, "dollar_vol": 0, "rel_vol": 0}
    for s in symbols:
        liq = liquidity(from_store(s, "3mo"))
        if liq is None:
            dropped["no_data"] += 1
        elif liq["price"] < f["min_price"]:
            dropped["price"] += 1
        elif liq["dollar_vol_m"] < f["min_dollar_vol_m"]:
            dropped["dollar_vol"] += 1
        elif f["min_rel_vol"] and liq["rel_vol"] < f["min_rel_vol"]:
            dropped["rel_vol"] += 1
        else:
            kept.append(s)
    return kept, {"input": len(symbols), "kept": len(kept), "dropped": dropped,
                  "seconds": round(time.time() - t0, 1), "filters": f}


def prepare_scan(symbols: list[str], progress_cb=None) -> list[str]:
    """Scanner entry point: bulk-load + prescreen big lists; small watchlists pass through."""
    if os.environ.get("FINVISION_NO_PRESCREEN") == "1":  # tests / debugging: scan exactly what was given
        return symbols
    if len(symbols) < PRESCREEN_MIN_LIST:
        prime_daily(symbols, progress_cb=progress_cb)
        return symbols
    kept, summary = prescreen(symbols, progress_cb=progress_cb)
    LAST_PRESCREEN.clear(); LAST_PRESCREEN.update(summary)
    return kept


LAST_PRESCREEN: dict = {}


# ── day-long disk cache for slow, slowly-changing lookups ──────────────────

def disk_cache(folder: str, hours: float):
    def deco(fn):
        def wrapper(symbol: str, *a, **k):
            path = os.path.join(CACHE_DIR, folder, f"{re.sub(r'[^A-Za-z0-9.^-]', '_', symbol)}.json")
            try:
                if time.time() - os.path.getmtime(path) < hours * 3600:
                    with open(path, encoding="utf-8") as fh:
                        val = json.load(fh)
                    return tuple(val) if isinstance(val, list) and fn.__name__ == "get_earnings_date" else val
            except (OSError, ValueError):
                pass
            val = fn(symbol, *a, **k)
            ok = bool(val) and not (isinstance(val, tuple) and all(v is None for v in val))
            if ok:
                try:
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "w", encoding="utf-8") as fh:
                        json.dump(val, fh, default=str)
                except OSError:
                    pass
            return val
        wrapper.__name__ = fn.__name__
        wrapper.__wrapped__ = fn
        return wrapper
    return deco


def today() -> str:
    return date.today().isoformat()
