"""Paper-trading brokers for the live AI bot. PAPER ONLY: no code path here can reach a real account.

Brokers (choose with FINVISION_BROKER = auto | moomoo | webull | alpaca | local):
  moomoo  Moomoo OpenAPI via the OpenD gateway (127.0.0.1:11111), trd_env fixed to SIMULATE.
          Paper stock and paper option accounts are separate; both are discovered automatically.
  webull  Webull OpenAPI sandbox (paper) host only; needs WEBULL_APP_KEY / WEBULL_APP_SECRET sandbox keys.
  alpaca  Alpaca paper endpoint (TradingClient(paper=True)); needs ALPACA_API_KEY / ALPACA_SECRET_KEY.
  local   Built-in simulator on Yahoo prices, $5,000 by default (fills at last price ± slippage).
auto tries moomoo, then webull, then alpaca, then local.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

SCANNER_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIVE_DIR = os.path.join(SCANNER_DIR, "data", "live")


class RealTradingBlocked(RuntimeError):
    """Raised if anything tries to leave the paper environment."""


@dataclass
class Position:
    symbol: str          # stock ticker, or option code e.g. AAPL270115C00200000
    qty: float
    avg_cost: float
    price: float
    kind: str = "stock"  # stock | option
    underlying: str = ""
    multiplier: int = 1

    @property
    def market_value(self) -> float:
        return self.qty * self.price * self.multiplier

    @property
    def unrealized(self) -> float:
        return (self.price - self.avg_cost) * self.qty * self.multiplier

    def as_dict(self) -> dict:
        return {"symbol": self.symbol, "qty": self.qty, "avg_cost": round(self.avg_cost, 4), "price": round(self.price, 4),
                "kind": self.kind, "underlying": self.underlying or self.symbol, "multiplier": self.multiplier,
                "market_value": round(self.market_value, 2), "unrealized": round(self.unrealized, 2),
                "unrealized_pct": round((self.price / self.avg_cost - 1) * 100, 2) if self.avg_cost else 0.0}


@dataclass
class Account:
    cash: float
    equity: float
    buying_power: float
    currency: str = "USD"
    extra: dict = field(default_factory=dict)


# ── market data (Yahoo; shared by every broker for bars/quotes it cannot stream) ──

def _yf_quote_one(sym: str) -> dict | None:
    import yfinance as yf
    t = yf.Ticker(sym)
    df = t.history(period="2d", interval="1m", prepost=False, auto_adjust=False)
    if df is None or df.empty:
        return None
    last = df.iloc[-1]
    day = df[df.index.date == df.index[-1].date()]
    prev = df[df.index.date < df.index[-1].date()]
    prev_close = float(prev["Close"].iloc[-1]) if len(prev) else float(day["Open"].iloc[0])
    return {"symbol": sym, "price": float(last["Close"]), "prev_close": prev_close,
            "change_pct": (float(last["Close"]) / prev_close - 1) * 100 if prev_close else 0.0,
            "volume": float(day["Volume"].sum()), "high": float(day["High"].max()), "low": float(day["Low"].min()),
            "open": float(day["Open"].iloc[0]), "time": df.index[-1].isoformat()}


def yf_quotes(symbols: list[str]) -> dict[str, dict]:
    from concurrent.futures import ThreadPoolExecutor
    symbols = list(dict.fromkeys(s for s in symbols if s))
    out: dict[str, dict] = {}
    if not symbols:
        return out
    with ThreadPoolExecutor(max_workers=min(16, len(symbols))) as pool:
        for sym, q in zip(symbols, pool.map(lambda s: _safe(_yf_quote_one, s), symbols)):
            if q:
                out[sym] = q
    return out


def _safe(fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception:
        return None


_TF = {"1m": ("1m", "2d"), "5m": ("5m", "10d"), "15m": ("15m", "30d"), "1h": ("60m", "90d"), "1d": ("1d", "2y")}


def yf_bars(sym: str, tf: str = "5m") -> pd.DataFrame:
    import yfinance as yf
    interval, period = _TF.get(tf, _TF["5m"])
    df = yf.Ticker(sym).history(period=period, interval=interval, prepost=False, auto_adjust=True)
    if df is None or df.empty:
        return pd.DataFrame()
    df.index = pd.to_datetime(df.index)
    return df[["Open", "High", "Low", "Close", "Volume"]]


def yf_option_chain(sym: str, min_dte: int = 21, max_dte: int = 60) -> list[dict]:
    """Calls and puts for the first expiry inside [min_dte, max_dte] days."""
    import yfinance as yf
    t = yf.Ticker(sym)
    today = datetime.now().date()
    exps = [e for e in (t.options or []) if min_dte <= (pd.Timestamp(e).date() - today).days <= max_dte]
    if not exps:
        return []
    exp = exps[0]
    ch = t.option_chain(exp)
    rows = []
    for kind, df in (("C", ch.calls), ("P", ch.puts)):
        for _, r in df.iterrows():
            bid, ask = float(r.get("bid") or 0), float(r.get("ask") or 0)
            mid = (bid + ask) / 2 if bid and ask else float(r.get("lastPrice") or 0)
            rows.append({"code": r["contractSymbol"], "underlying": sym, "type": kind, "strike": float(r["strike"]),
                         "expiry": exp, "dte": (pd.Timestamp(exp).date() - today).days, "bid": bid, "ask": ask, "mid": mid,
                         "iv": float(r.get("impliedVolatility") or 0), "oi": float(r.get("openInterest") or 0),
                         "volume": float(r.get("volume") or 0)})
    return rows


def yf_option_quotes(codes: list[str]) -> dict[str, dict]:
    """Bid/ask/mid for OCC option codes, one Yahoo chain request per underlying+expiry."""
    import yfinance as yf
    groups: dict[tuple, list[str]] = {}
    for c in codes:
        o = parse_occ(c)
        if o:
            groups.setdefault((o["underlying"], o["expiry"]), []).append(c)
    out = {}
    for (und, exp), cs in groups.items():
        try:
            ch = yf.Ticker(und).option_chain(exp)
        except Exception:
            continue
        for df in (ch.calls, ch.puts):
            for _, r in df[df["contractSymbol"].isin(cs)].iterrows():
                bid, ask = float(r.get("bid") or 0), float(r.get("ask") or 0)
                mid = (bid + ask) / 2 if bid and ask else float(r.get("lastPrice") or 0)
                out[r["contractSymbol"]] = {"bid": bid, "ask": ask, "mid": mid}
    return out


# ── base ─────────────────────────────────────────────────────────────────────

class Broker:
    name = "base"
    paper = True

    def connected(self) -> bool: return True
    def account(self) -> Account: raise NotImplementedError
    def positions(self) -> list[Position]: raise NotImplementedError
    def orders(self, n: int = 50) -> list[dict]: return []
    def quotes(self, symbols: list[str]) -> dict[str, dict]: return yf_quotes(symbols)
    def bars(self, sym: str, tf: str = "5m") -> pd.DataFrame: return yf_bars(sym, tf)
    def option_chain(self, sym: str, min_dte: int = 21, max_dte: int = 60) -> list[dict]: return yf_option_chain(sym, min_dte, max_dte)

    def option_quotes(self, codes: list[str]) -> dict[str, dict]:
        return yf_option_quotes(codes)

    def buy(self, symbol: str, qty: float, price_hint: float, kind: str = "stock", underlying: str = "", reason: str = "") -> dict:
        raise NotImplementedError

    def sell(self, symbol: str, qty: float, price_hint: float, kind: str = "stock", reason: str = "") -> dict:
        raise NotImplementedError

    def describe(self) -> dict:
        return {"name": self.name, "paper": True, "connected": self.connected()}


# ── local simulator ──────────────────────────────────────────────────────────

class LocalBroker(Broker):
    """Paper account kept in data/live/local_account.json. Market orders fill at the live price ± slippage."""
    name = "local"
    SLIPPAGE_BPS = 3.0
    OPT_COMMISSION = 0.65  # per contract, like most US brokers

    def __init__(self, starting_cash: float = 5_000.0, path: str | None = None):
        self.path = path or os.path.join(LIVE_DIR, "local_account.json")
        self.lock = threading.Lock()
        self.state = self._load() or {"cash": starting_cash, "start": starting_cash, "positions": {}, "orders": []}

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None

    def _save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.state, fh, indent=1)
        os.replace(tmp, self.path)

    def _mark(self, positions: dict) -> dict[str, float]:
        stocks = [p["underlying"] if p["kind"] == "stock" else None for p in positions.values()]
        q = yf_quotes([s for s in stocks if s])
        px = {s: v["price"] for s, v in q.items()}
        oq = yf_option_quotes([c for c, p in positions.items() if p["kind"] == "option"])
        for code, p in positions.items():
            if p["kind"] == "option":
                px[code] = (oq.get(code) or {}).get("mid") or p.get("last", p["avg_cost"])
        return px

    def positions(self) -> list[Position]:
        with self.lock:
            pos = dict(self.state["positions"])
        px = self._mark(pos)
        out = []
        for code, p in pos.items():
            price = px.get(code if p["kind"] == "option" else p["underlying"], p.get("last", p["avg_cost"]))
            p["last"] = price
            out.append(Position(code, p["qty"], p["avg_cost"], price, p["kind"], p["underlying"], p["multiplier"]))
        return out

    def account(self) -> Account:
        pos = self.positions()
        mv = sum(p.market_value for p in pos)
        cash = self.state["cash"]
        return Account(cash=cash, equity=cash + mv, buying_power=cash, extra={"start": self.state.get("start")})

    def orders(self, n: int = 50) -> list[dict]:
        return list(reversed(self.state["orders"][-n:]))

    def _fill(self, side: str, symbol: str, qty: float, price: float, kind: str, underlying: str, reason: str) -> dict:
        """Signed positions: options may be sold to open (the short leg of a spread). Stocks are long-only."""
        mult = 100 if kind == "option" else 1
        slip = 0.0 if kind == "option" else price * self.SLIPPAGE_BPS / 1e4  # option prices arrive already set at mid ± 25% spread
        fill = price + slip if side == "BUY" else price - slip
        fee = self.OPT_COMMISSION * qty if kind == "option" else 0.0
        signed = qty if side == "BUY" else -qty
        with self.lock:
            pos = self.state["positions"]
            p = pos.get(symbol)
            have = p["qty"] if p else 0.0
            if side == "SELL" and kind != "option" and have < qty - 1e-9:
                return {"ok": False, "error": "no such position"}
            if side == "BUY" and signed * fill * mult + fee > self.state["cash"] and have >= 0:
                return {"ok": False, "error": "insufficient paper cash"}
            self.state["cash"] -= signed * fill * mult + fee
            new = have + signed
            if abs(new) <= 1e-9:
                pos.pop(symbol, None)
            elif p is None or (have > 0) != (new > 0) or have == 0:
                pos[symbol] = {"code": symbol, "qty": new, "avg_cost": fill, "kind": kind, "underlying": underlying or (p or {}).get("underlying") or symbol,
                               "multiplier": mult, "opened": datetime.now().isoformat(timespec="seconds"), "last": fill}
            else:
                if abs(new) > abs(have):  # adding in the same direction: average the cost
                    p["avg_cost"] = (p["avg_cost"] * abs(have) + fill * qty) / abs(new)
                p["qty"] = new
            order = {"id": f"L{int(time.time() * 1000)}", "time": datetime.now().isoformat(timespec="seconds"), "side": side,
                     "symbol": symbol, "qty": qty, "price": round(fill, 4), "kind": kind, "status": "FILLED", "reason": reason}
            self.state["orders"].append(order)
            self.state["orders"] = self.state["orders"][-500:]
            self._save()
        return {"ok": True, **order}

    def buy(self, symbol, qty, price_hint, kind="stock", underlying="", reason=""):
        return self._fill("BUY", symbol, qty, price_hint, kind, underlying, reason)

    def sell(self, symbol, qty, price_hint, kind="stock", reason="", underlying=""):
        p = self.state["positions"].get(symbol, {})
        return self._fill("SELL", symbol, qty, price_hint, p.get("kind", kind), p.get("underlying", underlying or symbol), reason)


def parse_occ(code: str) -> dict | None:
    """AAPL270115C00200000 -> underlying, expiry 2027-01-15, type C, strike 200."""
    und = _underlying_of(code)
    rest = code[len(und):]
    if len(rest) != 15:
        return None
    try:
        return {"underlying": und, "expiry": f"20{rest[0:2]}-{rest[2:4]}-{rest[4:6]}", "type": rest[6], "strike": int(rest[7:]) / 1000}
    except ValueError:
        return None


def _option_mark(p: dict) -> float | None:
    """Mid price of a held option contract from Yahoo's chain."""
    import yfinance as yf
    try:
        code = p.get("code") or ""
        info = parse_occ(code)
        if not info:
            return None
        ch = yf.Ticker(info["underlying"]).option_chain(info["expiry"])
        df = ch.calls if info["type"] == "C" else ch.puts
        hit = df[df["contractSymbol"] == code]
        if len(hit):
            r = hit.iloc[0]
            bid, ask = float(r.get("bid") or 0), float(r.get("ask") or 0)
            return (bid + ask) / 2 if bid and ask else float(r.get("lastPrice") or 0)
    except Exception:
        return None
    return None


# ── Moomoo (OpenD, SIMULATE only) ───────────────────────────────────────────

def _mm_code(sym: str) -> str:
    """Ticker or OCC option code -> Moomoo code (options: US.AAPL270115C200000, strike x1000 unpadded)."""
    if sym.startswith("US."):
        return sym
    o = parse_occ(sym)
    if o:
        return f"US.{o['underlying']}{sym[len(o['underlying']):len(o['underlying']) + 7]}{int(round(o['strike'] * 1000))}"
    return f"US.{sym.replace('-', '.')}"


def _mm_sym(code: str) -> str:
    """Moomoo code -> ticker, or OCC code for options."""
    c = code[3:] if code.startswith("US.") else code
    und = _underlying_of(c)
    rest = c[len(und):]
    if len(rest) >= 8 and rest[:6].isdigit() and rest[6] in "CP" and rest[7:].isdigit():
        return f"{und}{rest[:7]}{int(rest[7:]):08d}"
    return c.replace(".", "-")


class MoomooBroker(Broker):
    name = "moomoo"

    def __init__(self, host: str | None = None, port: int | None = None):
        import socket
        self.host = host or os.environ.get("MOOMOO_OPEND_HOST", "127.0.0.1")
        self.port = int(port or os.environ.get("MOOMOO_OPEND_PORT", "11111"))
        with socket.socket() as sk:  # don't let the SDK spin up retry threads when OpenD isn't running
            sk.settimeout(1.0)
            if sk.connect_ex((self.host, self.port)) != 0:
                raise RuntimeError(f"moomoo: OpenD is not running on {self.host}:{self.port}")
        import moomoo as mm
        self.mm = mm
        self.env = mm.TrdEnv.SIMULATE  # the only environment this class ever uses
        firm = os.environ.get("MOOMOO_SECURITY_FIRM", "FUTUMY")
        self.quote_ctx = mm.OpenQuoteContext(host=self.host, port=self.port)
        self.trd_ctx = mm.OpenSecTradeContext(filter_trdmarket=mm.TrdMarket.US, host=self.host, port=self.port,
                                              security_firm=getattr(mm.SecurityFirm, firm, mm.SecurityFirm.FUTUMY))
        self.stock_acc, self.option_acc = self._find_paper_accounts()
        self.quotes_ok = True

    def _check(self, ret, data):
        if ret != self.mm.RET_OK:
            raise RuntimeError(f"moomoo: {data}")
        return data

    def _find_paper_accounts(self) -> tuple[int, int]:
        df = self._check(*self.trd_ctx.get_acc_list())
        sim = df[df["trd_env"] == self.mm.TrdEnv.SIMULATE]
        if sim.empty:
            raise RuntimeError("moomoo: no paper (SIMULATE) account visible in OpenD")
        kind = sim.get("sim_acc_type", pd.Series(["STOCK"] * len(sim), index=sim.index)).astype(str).str.upper()
        stock = sim[kind.str.contains("STOCK")]
        opt = sim[kind.str.contains("OPTION")]
        s_id = int((stock if len(stock) else sim)["acc_id"].iloc[0])
        o_id = int((opt if len(opt) else sim)["acc_id"].iloc[0])
        return s_id, o_id

    def _env_guard(self, env):
        if env != self.mm.TrdEnv.SIMULATE:
            raise RealTradingBlocked("FinVision only trades paper accounts")
        return env

    def connected(self) -> bool:
        try:
            self._check(*self.trd_ctx.get_acc_list())
            return True
        except Exception:
            return False

    def account(self) -> Account:
        tot = {"cash": 0.0, "equity": 0.0, "bp": 0.0}
        for acc in {self.stock_acc, self.option_acc}:
            df = self._check(*self.trd_ctx.accinfo_query(trd_env=self._env_guard(self.env), acc_id=acc, currency=self.mm.Currency.USD))
            r = df.iloc[0]
            tot["cash"] += float(r.get("cash", 0) or 0)
            tot["equity"] += float(r.get("total_assets", 0) or 0)
            tot["bp"] += float(r.get("power", r.get("cash", 0)) or 0)
        return Account(cash=tot["cash"], equity=tot["equity"], buying_power=tot["bp"])

    def positions(self) -> list[Position]:
        out = []
        for acc, kind in ((self.stock_acc, "stock"), (self.option_acc, "option")):
            df = self._check(*self.trd_ctx.position_list_query(trd_env=self._env_guard(self.env), acc_id=acc))
            for _, r in df.iterrows():
                qty = float(r.get("qty", 0) or 0)
                if not qty:
                    continue
                code = str(r["code"])
                is_opt = parse_occ(_mm_sym(code)) is not None
                out.append(Position(_mm_sym(code), qty, float(r.get("cost_price", 0) or 0), float(r.get("nominal_price", 0) or 0),
                                    "option" if is_opt else "stock", _underlying_of(_mm_sym(code)) if is_opt else _mm_sym(code),
                                    100 if is_opt else 1))
            if self.option_acc == self.stock_acc:
                break
        return out

    def orders(self, n: int = 50) -> list[dict]:
        rows = []
        for acc in {self.stock_acc, self.option_acc}:
            df = self._check(*self.trd_ctx.order_list_query(trd_env=self._env_guard(self.env), acc_id=acc))
            for _, r in df.head(n).iterrows():
                rows.append({"id": str(r["order_id"]), "time": str(r.get("create_time", "")), "side": str(r.get("trd_side", "")),
                             "symbol": _mm_sym(str(r["code"])), "qty": float(r.get("qty", 0) or 0),
                             "price": float(r.get("dealt_avg_price") or r.get("price") or 0), "status": str(r.get("order_status", "")),
                             "reason": str(r.get("remark", "") or "")})
        return sorted(rows, key=lambda x: x["time"], reverse=True)[:n]

    def quotes(self, symbols: list[str]) -> dict[str, dict]:
        if self.quotes_ok and symbols:
            try:
                df = self._check(*self.quote_ctx.get_market_snapshot([_mm_code(s) for s in symbols]))
                out = {}
                for _, r in df.iterrows():
                    s = _mm_sym(str(r["code"]))
                    prev = float(r.get("prev_close_price", 0) or 0)
                    last = float(r.get("last_price", 0) or 0)
                    out[s] = {"symbol": s, "price": last, "prev_close": prev, "change_pct": (last / prev - 1) * 100 if prev else 0,
                              "volume": float(r.get("volume", 0) or 0), "high": float(r.get("high_price", 0) or 0),
                              "low": float(r.get("low_price", 0) or 0), "open": float(r.get("open_price", 0) or 0),
                              "time": str(r.get("update_time", "")), "source": "moomoo"}
                if out:
                    return out
            except Exception:
                self.quotes_ok = False  # no US quote right on OpenAPI: fall back to Yahoo
        return yf_quotes(symbols)

    def _place(self, side, symbol, qty, price_hint, kind, reason):
        mm = self.mm
        acc = self.option_acc if kind == "option" else self.stock_acc
        code = _mm_code(symbol)
        # Limit order a little through the market so it fills like a market order but never at a silly price.
        pad = 0.02 if kind == "option" else 0.002
        px = price_hint * (1 + pad) if side == "BUY" else price_hint * (1 - pad)
        px = round(px, 2)
        ret, data = self.trd_ctx.place_order(price=px, qty=qty, code=code,
                                             trd_side=mm.TrdSide.BUY if side == "BUY" else mm.TrdSide.SELL,
                                             order_type=mm.OrderType.NORMAL, trd_env=self._env_guard(self.env),
                                             acc_id=acc, remark=(reason or "FinVision bot")[:60])
        if ret != mm.RET_OK:
            return {"ok": False, "error": str(data)}
        r = data.iloc[0]
        return {"ok": True, "id": str(r["order_id"]), "time": datetime.now().isoformat(timespec="seconds"), "side": side,
                "symbol": symbol, "qty": qty, "price": px, "kind": kind, "status": str(r.get("order_status", "SUBMITTED")), "reason": reason}

    def buy(self, symbol, qty, price_hint, kind="stock", underlying="", reason=""):
        return self._place("BUY", symbol, qty, price_hint, kind, reason)

    def sell(self, symbol, qty, price_hint, kind="stock", reason=""):
        return self._place("SELL", symbol, qty, price_hint, kind, reason)

    def option_chain(self, sym, min_dte=21, max_dte=60):
        """Yahoo chain, with delta / implied vol overwritten by Moomoo's own Greeks for near-the-money contracts."""
        chain = yf_option_chain(sym, min_dte, max_dte)
        if not chain or not self.quotes_ok:
            return chain
        try:
            spot = self.quotes([sym])[sym]["price"]
            near = [o for o in chain if abs(o["strike"] / spot - 1) <= 0.10][:60]
            df = self._check(*self.quote_ctx.get_market_snapshot([_mm_code(o["code"]) for o in near]))
            g = {_mm_sym(str(r["code"])): r for _, r in df.iterrows()}
            for o in near:
                r = g.get(o["code"])
                if r is None:
                    continue
                d = r.get("option_delta")
                iv = r.get("option_implied_volatility")
                if d is not None and d == d:
                    o["delta"], o["greeks_source"] = float(d), "moomoo"
                if iv is not None and iv == iv and float(iv) > 0:
                    o["iv"] = float(iv) / 100 if float(iv) > 3 else float(iv)
        except Exception:
            pass
        return chain

    def describe(self):
        return {**super().describe(), "stock_account": self.stock_acc, "option_account": self.option_acc,
                "quotes": "moomoo" if self.quotes_ok else "yahoo"}


def _underlying_of(code: str) -> str:
    i = 0
    while i < len(code) and not code[i].isdigit():
        i += 1
    return code[:i] or code


# ── Alpaca (paper endpoint only) ────────────────────────────────────────────

class AlpacaBroker(Broker):
    name = "alpaca"

    def __init__(self):
        from alpaca.trading.client import TradingClient
        key, secret = os.environ.get("ALPACA_API_KEY"), os.environ.get("ALPACA_SECRET_KEY")
        if not key or not secret:
            raise RuntimeError("alpaca: set ALPACA_API_KEY and ALPACA_SECRET_KEY in .env")
        self.client = TradingClient(key, secret, paper=True)  # paper=True is fixed: never the live endpoint

    def connected(self):
        try:
            self.client.get_account()
            return True
        except Exception:
            return False

    def account(self):
        a = self.client.get_account()
        return Account(cash=float(a.cash), equity=float(a.equity), buying_power=float(a.buying_power))

    def positions(self):
        out = []
        for p in self.client.get_all_positions():
            is_opt = str(getattr(p, "asset_class", "")).lower().endswith("option")
            out.append(Position(p.symbol, float(p.qty), float(p.avg_entry_price), float(p.current_price or 0),
                                "option" if is_opt else "stock", _underlying_of(p.symbol) if is_opt else p.symbol, 100 if is_opt else 1))
        return out

    def orders(self, n=50):
        from alpaca.trading.requests import GetOrdersRequest
        from alpaca.trading.enums import QueryOrderStatus
        rows = self.client.get_orders(GetOrdersRequest(status=QueryOrderStatus.ALL, limit=n))
        return [{"id": str(o.id), "time": str(o.submitted_at), "side": str(o.side).split(".")[-1].upper(), "symbol": o.symbol,
                 "qty": float(o.qty or 0), "price": float(o.filled_avg_price or 0), "status": str(o.status).split(".")[-1].upper(),
                 "reason": o.client_order_id or ""} for o in rows]

    def _place(self, side, symbol, qty, reason):
        from alpaca.trading.requests import MarketOrderRequest
        from alpaca.trading.enums import OrderSide, TimeInForce
        try:
            o = self.client.submit_order(MarketOrderRequest(symbol=symbol, qty=qty, side=OrderSide.BUY if side == "BUY" else OrderSide.SELL,
                                                            time_in_force=TimeInForce.DAY))
            return {"ok": True, "id": str(o.id), "time": datetime.now().isoformat(timespec="seconds"), "side": side, "symbol": symbol,
                    "qty": qty, "price": 0.0, "status": str(o.status).split(".")[-1].upper(), "reason": reason}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def buy(self, symbol, qty, price_hint, kind="stock", underlying="", reason=""):
        return self._place("BUY", symbol, qty, reason)

    def sell(self, symbol, qty, price_hint, kind="stock", reason=""):
        return self._place("SELL", symbol, qty, reason)


# ── Webull OpenAPI (paper / sandbox only) ───────────────────────────────────

WEBULL_PAPER_HOST = "api.sandbox.webull.com"


def _pick(d: dict, *keys, default=0.0):
    """First present key, searching nested dicts/lists (Webull field names vary by region/version)."""
    if isinstance(d, dict):
        for k in keys:
            if d.get(k) not in (None, ""):
                return d[k]
        for v in d.values():
            if isinstance(v, (dict, list)):
                r = _pick(v, *keys, default=None)
                if r is not None:
                    return r
    elif isinstance(d, list):
        for v in d:
            r = _pick(v, *keys, default=None)
            if r is not None:
                return r
    return default


class WebullBroker(Broker):
    """Webull OpenAPI against the paper-trading sandbox. Needs sandbox keys: Webull developer portal → My Application →
    'Using OpenAPI service in Paper Trading'. The host is forced to a sandbox/test host; production hosts are refused."""
    name = "webull"

    def __init__(self):
        key, secret = os.environ.get("WEBULL_APP_KEY"), os.environ.get("WEBULL_APP_SECRET")
        if not key or not secret:
            raise RuntimeError("webull: set WEBULL_APP_KEY and WEBULL_APP_SECRET (paper/sandbox keys) in .env")
        self.host = os.environ.get("WEBULL_PAPER_HOST", WEBULL_PAPER_HOST).strip().replace("https://", "").replace("http://", "").strip("/")
        if not any(t in self.host for t in ("sandbox", "uat")):
            raise RealTradingBlocked(f"webull: {self.host} is not a paper/sandbox host")
        self.region = os.environ.get("WEBULL_REGION", "us").lower()
        from webull.core.client import ApiClient
        from webull.trade.trade_client import TradeClient
        self.api = ApiClient(key, secret, self.region)
        self.api.add_endpoint(self.region, self.host)
        self.api._stream_logger_set = True  # keep the SDK from logging every call to stdout and webull_trade_sdk.log
        self.trade = TradeClient(self.api)
        self.account_id = os.environ.get("WEBULL_ACCOUNT_ID") or self._first_account()
        self._cache: dict = {}

    def _json(self, res):
        if getattr(res, "status_code", 200) != 200:
            raise RuntimeError(f"webull HTTP {res.status_code}: {str(getattr(res, 'text', ''))[:200]}")
        return res.json()

    def _first_account(self) -> str:
        data = self._json(self.trade.account_v2.get_account_list())
        acc = _pick(data, "account_id", default=None)
        if not acc:
            raise RuntimeError("webull: no account in the sandbox")
        return str(acc)

    def _cached(self, key, fn, ttl=4.0):  # Webull allows ~2 account calls / 2 s
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        v = fn()
        self._cache[key] = (time.time(), v)
        return v

    def connected(self):
        try:
            self._first_account()
            return True
        except Exception:
            return False

    def account(self):
        d = self._cached("bal", lambda: self._json(self.trade.account_v2.get_account_balance(self.account_id)))
        eq = float(_pick(d, "total_net_liquidation_value", "net_liquidation_value", "total_asset", "total_assets", "net_liquidation"))
        cash = float(_pick(d, "total_cash_balance", "cash_balance", "settled_cash", "cash"))
        bp = float(_pick(d, "day_buying_power", "buying_power", "overnight_buying_power", default=cash))
        return Account(cash=cash, equity=eq or cash, buying_power=bp)

    def positions(self):
        d = self._cached("pos", lambda: self._json(self.trade.account_v2.get_account_position(self.account_id)))
        rows = d if isinstance(d, list) else _pick(d, "holdings", "positions", "items", "data", default=[])
        out = []
        for r in rows or []:
            qty = float(_pick(r, "quantity", "qty", "position", default=0) or 0)
            if not qty:
                continue
            itype = str(_pick(r, "instrument_type", "asset_type", default="EQUITY")).upper()
            sym = str(_pick(r, "symbol", "ticker", default=""))
            is_opt = "OPTION" in itype
            if is_opt:
                exp = str(_pick(r, "init_exp_date", "option_expire_date", "expiration_date", default=""))[:10]
                strike = float(_pick(r, "strike_price", default=0) or 0)
                cp = "C" if str(_pick(r, "option_type", default="CALL")).upper().startswith("C") else "P"
                und = str(_pick(r, "underlying_symbol", default=sym))
                sym = f"{und}{exp[2:4]}{exp[5:7]}{exp[8:10]}{cp}{int(round(strike * 1000)):08d}" if exp else sym
            out.append(Position(sym, qty, float(_pick(r, "cost_price", "avg_cost", "average_cost", default=0) or 0),
                                float(_pick(r, "last_price", "market_price", "price", default=0) or 0),
                                "option" if is_opt else "stock", _underlying_of(sym) if is_opt else sym, 100 if is_opt else 1))
        return out

    def orders(self, n=50):
        try:
            d = self._json(self.trade.order_v3.get_order_history(self.account_id, page_size=n))
        except Exception:
            return []
        rows = d if isinstance(d, list) else _pick(d, "orders", "items", "data", default=[])
        return [{"id": str(_pick(r, "client_order_id", "order_id", default="")), "time": str(_pick(r, "place_time", "create_time", default="")),
                 "side": str(_pick(r, "side", default="")), "symbol": str(_pick(r, "symbol", default="")),
                 "qty": float(_pick(r, "quantity", "total_quantity", default=0) or 0),
                 "price": float(_pick(r, "filled_price", "avg_filled_price", "limit_price", default=0) or 0),
                 "status": str(_pick(r, "status", "order_status", default="")), "reason": ""} for r in (rows or [])[:n]]

    def _place(self, side, symbol, qty, price_hint, kind, reason):
        import uuid
        pad = 0.02 if kind == "option" else 0.002
        px = round(price_hint * (1 + pad) if side == "BUY" else price_hint * (1 - pad), 2)
        cid = uuid.uuid4().hex[:32]
        base = {"client_order_id": cid, "combo_type": "NORMAL", "order_type": "LIMIT", "limit_price": f"{px:.2f}",
                "quantity": str(int(qty)), "side": side, "time_in_force": "DAY", "entrust_type": "QTY"}
        if kind == "option":
            o = parse_occ(symbol)
            if not o:
                return {"ok": False, "error": f"bad option code {symbol}"}
            leg = {"side": side, "quantity": str(int(qty)), "symbol": o["underlying"], "strike_price": f"{o['strike']:g}",
                   "init_exp_date": o["expiry"], "instrument_type": "OPTION", "option_type": "CALL" if o["type"] == "C" else "PUT", "market": "US"}
            order = {**base, "option_strategy": "SINGLE", "legs": [leg]}
        else:
            order = {**base, "symbol": symbol, "instrument_type": "EQUITY", "market": "US", "support_trading_session": "CORE"}
        try:
            res = self.trade.order_v3.place_order(self.account_id, [order])
            if getattr(res, "status_code", 200) != 200 and kind == "option":  # older field name in some SDK versions
                order["legs"][0]["option_expire_date"] = order["legs"][0].pop("init_exp_date")
                res = self.trade.order_v3.place_order(self.account_id, [order])
            self._json(res)
        except Exception as e:
            return {"ok": False, "error": str(e)[:200]}
        self._cache.clear()
        return {"ok": True, "id": cid, "time": datetime.now().isoformat(timespec="seconds"), "side": side, "symbol": symbol,
                "qty": qty, "price": px, "kind": kind, "status": "SUBMITTED", "reason": reason}

    def buy(self, symbol, qty, price_hint, kind="stock", underlying="", reason=""):
        return self._place("BUY", symbol, qty, price_hint, kind, reason)

    def sell(self, symbol, qty, price_hint, kind="stock", reason=""):
        return self._place("SELL", symbol, qty, price_hint, kind, reason)

    def describe(self):
        return {**super().describe(), "account": self.account_id, "host": self.host, "region": self.region, "quotes": "yahoo"}


# ── selection ────────────────────────────────────────────────────────────────

_BROKER: Broker | None = None
_LAST_ERR: dict = {}


def get_broker(refresh: bool = False) -> Broker:
    global _BROKER
    if _BROKER is not None and not refresh:
        return _BROKER
    want = os.environ.get("FINVISION_BROKER", "auto").lower()
    order = [want] if want in ("moomoo", "webull", "alpaca", "local") else ["moomoo", "webull", "alpaca", "local"]
    for name in order:
        try:
            if name == "moomoo":
                _BROKER = MoomooBroker()
            elif name == "webull":
                _BROKER = WebullBroker()
            elif name == "alpaca":
                _BROKER = AlpacaBroker()
            else:
                _BROKER = LocalBroker(float(os.environ.get("FINVISION_LOCAL_CASH", "5000")))
            _LAST_ERR.pop(name, None)
            return _BROKER
        except Exception as e:
            _LAST_ERR[name] = str(e)[:200]
    _BROKER = LocalBroker()
    return _BROKER


def broker_errors() -> dict:
    return dict(_LAST_ERR)


def _finite(x) -> float:
    try:
        x = float(x)
        return x if math.isfinite(x) else 0.0
    except (TypeError, ValueError):
        return 0.0
