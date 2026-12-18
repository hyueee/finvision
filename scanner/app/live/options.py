"""Option selection for the live bot: Black-Scholes delta, volatility filter, single legs and debit spreads.

Debit spread = buy a ~0.55-0.65 delta option and sell a further-out one near the trade's price target.
It costs 40-60% less than the single leg, the most it can lose is the debit paid, and the most it can make
is (strike width - debit). That shape suits a small account and a defined price target.
"""
from __future__ import annotations

import math

import numpy as np

RISK_FREE = 0.04


def _ncdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs_delta(spot: float, strike: float, dte: int, iv: float, kind: str, r: float = RISK_FREE) -> float | None:
    if spot <= 0 or strike <= 0 or iv <= 0 or dte <= 0:
        return None
    t = dte / 365.0
    d1 = (math.log(spot / strike) + (r + iv * iv / 2) * t) / (iv * math.sqrt(t))
    return _ncdf(d1) if kind == "C" else _ncdf(d1) - 1


def enrich(chain: list[dict], spot: float) -> list[dict]:
    """Add |delta| (broker value if present, else Black-Scholes from the contract's IV) and spread % to each contract."""
    for o in chain:
        if o.get("delta") is None:
            o["delta"] = bs_delta(spot, o["strike"], o["dte"], o.get("iv") or 0, o["type"])
        o["adelta"] = abs(o["delta"]) if o.get("delta") is not None else None
        o["spread_pct"] = (o["ask"] - o["bid"]) / o["mid"] if o.get("mid") else 1.0
    return chain


def liquid(o: dict, min_dte: int, max_dte: int) -> bool:
    return (o["bid"] > 0 and o["ask"] > 0 and o["mid"] > 0.10 and o["spread_pct"] < 0.15 and o["oi"] >= 100
            and min_dte <= o["dte"] <= max_dte and o.get("adelta") is not None)


def hist_vol(closes, n: int = 20) -> float | None:
    """Annualised close-to-close volatility over the last n sessions."""
    c = np.asarray(closes, dtype=float)
    if len(c) < n + 1:
        return None
    r = np.diff(np.log(c[-(n + 1):]))
    return float(r.std(ddof=1) * math.sqrt(252))


def atm_iv(chain: list[dict], spot: float) -> float | None:
    near = sorted((o for o in chain if o.get("iv")), key=lambda o: abs(o["strike"] - spot))[:4]
    return float(np.mean([o["iv"] for o in near])) if near else None


def vol_check(chain: list[dict], spot: float, hv: float | None, max_ratio: float, days_to_earnings: int | None, dte: int) -> tuple[bool, str]:
    """Don't buy options that are expensive: implied vol far above realised vol, or earnings before expiry (IV crush)."""
    iv = atm_iv(chain, spot)
    if days_to_earnings is not None and 0 <= days_to_earnings <= dte:
        return False, f"earnings in {days_to_earnings} days, before expiry: implied volatility would collapse after the report"
    if iv and hv and hv > 0 and iv / hv > max_ratio:
        return False, f"options are expensive: implied vol {iv:.0%} vs {hv:.0%} realised ({iv / hv:.1f}x, limit {max_ratio:g}x)"
    return True, (f"implied vol {iv:.0%} vs {hv:.0%} realised ({iv / hv:.1f}x): fairly priced" if iv and hv else "volatility data incomplete")


def pick_single(chain: list[dict], kind: str, min_dte: int, max_dte: int, budget: float, target_delta: float = 0.6) -> dict | None:
    """Closest to target delta that fits the budget; never below 0.35 delta."""
    opts = [o for o in chain if o["type"] == kind and liquid(o, min_dte, max_dte) and 0.35 <= o["adelta"] <= 0.85]
    opts.sort(key=lambda o: abs(o["adelta"] - target_delta))
    for o in opts:
        if fill_price(o, "BUY") * 100 <= budget:
            return o
    return None


def pick_spread(chain: list[dict], kind: str, target_price: float, min_dte: int, max_dte: int, budget: float,
                min_reward_risk: float = 1.0) -> dict | None:
    """Long leg 0.50-0.70 delta; short leg at the first strike at/beyond the target price, same expiry.
    Returns the affordable combination with the best reward/risk (>= min_reward_risk)."""
    legs = [o for o in chain if o["type"] == kind and liquid(o, min_dte, max_dte)]
    best = None
    for lo in (o for o in legs if 0.5 <= o["adelta"] <= 0.7):
        if kind == "C":
            shorts = sorted((o for o in legs if o["expiry"] == lo["expiry"] and o["strike"] > lo["strike"] and o["strike"] >= target_price),
                            key=lambda o: o["strike"])
        else:
            shorts = sorted((o for o in legs if o["expiry"] == lo["expiry"] and o["strike"] < lo["strike"] and o["strike"] <= target_price),
                            key=lambda o: -o["strike"])
        if not shorts:
            continue
        sh = shorts[0]
        debit = fill_price(lo, "BUY") - fill_price(sh, "SELL")
        width = abs(sh["strike"] - lo["strike"])
        if debit <= 0.05 or debit >= width:
            continue
        rr = (width - debit) / debit
        if debit * 100 > budget or rr < min_reward_risk:
            continue
        cand = {"long": lo, "short": sh, "debit": round(debit, 2), "width": width, "max_loss": round(debit * 100, 2),
                "max_gain": round((width - debit) * 100, 2), "reward_risk": round(rr, 2), "expiry": lo["expiry"], "dte": lo["dte"],
                "breakeven": round(lo["strike"] + debit if kind == "C" else lo["strike"] - debit, 2)}
        if best is None or cand["reward_risk"] > best["reward_risk"]:
            best = cand
    return best


def fill_price(o: dict, side: str, frac: float = 0.25) -> float:
    """Realistic fill: mid plus (buy) or minus (sell) a quarter of the bid-ask spread."""
    half = (o["ask"] - o["bid"]) * frac
    return round(o["mid"] + half if side == "BUY" else max(0.01, o["mid"] - half), 2)
