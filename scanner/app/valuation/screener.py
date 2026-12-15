"""
Professional investment screeners:
- Magic Formula (Greenblatt): rank by Earnings Yield + ROIC
- Graham Number: √(22.5 × EPS × BVPS)
- CANSLIM criteria (O'Neil)
- Dividend Growth screener
"""
import yfinance as yf
import pandas as pd
import numpy as np
from app.shared.utils import safe_float


def _info(ticker: str) -> dict:
    try:
        return yf.Ticker(ticker).info or {}
    except Exception:
        return {}


# ── Graham Number ─────────────────────────────────────────────────────────────

def compute_graham_number(ticker: str) -> dict:
    """
    Benjamin Graham's maximum buy price for defensive investors.
    Graham Number = √(22.5 × EPS × BVPS)
    Below Graham Number = potentially undervalued.
    """
    info  = _info(ticker)
    eps   = safe_float(info.get("trailingEps", 0))
    bvps  = safe_float(info.get("bookValue", 0))
    price = safe_float(info.get("currentPrice") or info.get("regularMarketPrice", 0))
    pe    = safe_float(info.get("trailingPE", 0))
    pb    = safe_float(info.get("priceToBook", 0))

    if eps <= 0 or bvps <= 0:
        return {
            "ticker": ticker, "company_name": info.get("longName", ticker),
            "graham_number": None, "current_price": price,
            "margin_of_safety_pct": None, "eps": eps, "bvps": bvps,
            "pe": pe, "pb": pb,
            "verdict": "N/A — negative EPS or book value",
            "verdict_color": "#888",
        }

    gn  = (22.5 * eps * bvps) ** 0.5
    mos = (gn / price - 1) * 100 if price > 0 else 0

    if price <= gn * 0.75:
        verdict = f"DEEPLY UNDERVALUED — {abs(mos):.0f}% below Graham Number"
        color   = "#22c55e"
    elif price <= gn:
        verdict = f"UNDERVALUED — {abs(mos):.0f}% below Graham Number"
        color   = "#40c4ff"
    elif price <= gn * 1.25:
        verdict = f"FAIRLY VALUED — {mos:.0f}% above Graham Number"
        color   = "#f59e0b"
    else:
        verdict = f"OVERVALUED — {mos:.0f}% above Graham Number"
        color   = "#ef4444"

    return {
        "ticker": ticker, "company_name": info.get("longName", ticker),
        "sector": info.get("sector", ""),
        "current_price": round(price, 2),
        "graham_number": round(gn, 2),
        "margin_of_safety_pct": round(mos, 1),
        "eps": round(eps, 2), "bvps": round(bvps, 2),
        "pe": round(pe, 1) if pe else None,
        "pb": round(pb, 2) if pb else None,
        "verdict": verdict, "verdict_color": color,
        "market_cap": safe_float(info.get("marketCap", 0)),
    }


# ── Magic Formula ─────────────────────────────────────────────────────────────

def compute_magic_formula(ticker: str) -> dict:
    """
    Greenblatt's Magic Formula:
    Rank stocks by Earnings Yield (EBIT/EV) and ROIC simultaneously.
    High EY = cheap; High ROIC = quality.
    """
    info = _info(ticker)

    ebit = safe_float(info.get("ebit", 0))
    ev   = safe_float(info.get("enterpriseValue", 0))
    ta   = safe_float(info.get("totalAssets", 0))
    ca   = safe_float(info.get("totalCurrentAssets", 0))
    cl   = safe_float(info.get("totalCurrentLiabilities", 0))
    cash = safe_float(info.get("totalCash", 0))
    price = safe_float(info.get("currentPrice") or info.get("regularMarketPrice", 0))
    mcap  = safe_float(info.get("marketCap", 0))

    # Earnings Yield = EBIT / Enterprise Value
    ey = (ebit / ev * 100) if ev > 0 and ebit > 0 else 0

    # ROIC = EBIT / (Net Working Capital + Net Fixed Assets)
    nwc = max(0, (ca - cash) - cl)
    nfa = max(0, ta - ca)
    ic  = nwc + nfa
    roic = (ebit / ic * 100) if ic > 0 and ebit > 0 else 0

    return {
        "ticker": ticker,
        "company_name": info.get("longName", ticker),
        "sector": info.get("sector", ""),
        "current_price": round(price, 2),
        "market_cap": mcap,
        "earnings_yield": round(ey, 1),
        "roic": round(roic, 1),
        "ebit_m": round(ebit / 1e6, 1),
        "ev_m": round(ev / 1e6, 1),
        "pe": safe_float(info.get("trailingPE", 0)),
        "ev_ebitda": safe_float(info.get("enterpriseToEbitda", 0)),
    }


def screen_magic_formula(tickers: list, progress_cb=None) -> pd.DataFrame:
    results = []
    for i, t in enumerate(tickers):
        if progress_cb:
            progress_cb(i, len(tickers), t)
        try:
            r = compute_magic_formula(t)
            if r.get("earnings_yield", 0) > 0 and r.get("roic", 0) > 0:
                results.append(r)
        except Exception:
            pass
    if not results:
        return pd.DataFrame()
    df = pd.DataFrame(results)
    df["ey_rank"]   = df["earnings_yield"].rank(ascending=False, method="min")
    df["roic_rank"] = df["roic"].rank(ascending=False, method="min")
    df["mf_rank"]   = (df["ey_rank"] + df["roic_rank"]).rank(ascending=True, method="min").astype(int)
    df = df.sort_values("mf_rank").reset_index(drop=True)
    return df


def screen_graham(tickers: list, progress_cb=None) -> pd.DataFrame:
    results = []
    for i, t in enumerate(tickers):
        if progress_cb:
            progress_cb(i, len(tickers), t)
        try:
            r = compute_graham_number(t)
            if r.get("graham_number") and r.get("margin_of_safety_pct") is not None:
                results.append(r)
        except Exception:
            pass
    if not results:
        return pd.DataFrame()
    df = pd.DataFrame(results)
    return df.sort_values("margin_of_safety_pct", ascending=False).reset_index(drop=True)


# ── CANSLIM ───────────────────────────────────────────────────────────────────

def compute_canslim(ticker: str) -> dict:
    """
    William O'Neil's CANSLIM growth stock criteria.
    C – Current quarterly earnings >25% YoY
    A – Annual earnings growth >25% over past 3 years
    N – Near new highs (within 15% of 52w high)
    S – Supply/demand (above-average volume)
    L – Leader in sector (strong 1-year relative performance)
    I – Institutional sponsorship >30%
    M – Market direction (price above SMA50)
    """
    info = _info(ticker)
    price = safe_float(info.get("currentPrice") or info.get("regularMarketPrice", 0))

    def check(label, passes, value, target):
        return {"label": label, "pass": passes, "value": value, "target": target}

    eq_g = safe_float(info.get("earningsGrowth", 0))
    if abs(eq_g) <= 0.5: eq_g *= 100

    rev_g = safe_float(info.get("revenueGrowth", 0))
    if abs(rev_g) <= 0.5: rev_g *= 100

    hi52 = safe_float(info.get("fiftyTwoWeekHigh", 0))
    pct_hi = (price / hi52 - 1) * 100 if hi52 > 0 else -100

    vol    = safe_float(info.get("volume", 0))
    avg_v  = safe_float(info.get("averageVolume", 0))
    vr     = vol / avg_v if avg_v > 0 else 0

    ret1y  = safe_float(info.get("52WeekChange", 0))
    if abs(ret1y) <= 0.5: ret1y *= 100

    inst   = safe_float(info.get("institutionPercentHeld", 0)) * 100
    sma50  = safe_float(info.get("fiftyDayAverage", 0))

    checks = [
        check("C – Current Earnings", eq_g >= 25,  f"{eq_g:+.0f}%",      ">25% quarterly EPS growth"),
        check("A – Annual Growth",     rev_g >= 20,  f"{rev_g:+.0f}%",     ">20% annual revenue growth"),
        check("N – Near New Highs",    pct_hi >= -15, f"{pct_hi:+.0f}% from 52w high", "Within 15% of 52-week high"),
        check("S – Volume (Demand)",   vr >= 1.5,    f"{vr:.1f}× avg vol", ">1.5× average volume"),
        check("L – Leader (1yr Ret)",  ret1y >= 20,  f"{ret1y:+.0f}%",    ">20% 1-year return"),
        check("I – Institutional",     inst >= 30,   f"{inst:.0f}%",       ">30% institutional ownership"),
        check("M – Market Direction",  price > sma50 if sma50 > 0 else False,
              f"${price:.2f} vs SMA50 ${sma50:.2f}", "Price above 50-day SMA"),
    ]

    score = sum(1 for c in checks if c["pass"])
    grade = ("Strong CANSLIM" if score >= 5 else "Moderate" if score >= 3 else "Weak")
    color = ("#22c55e" if score >= 5 else "#f59e0b" if score >= 3 else "#ef4444")

    return {
        "ticker": ticker,
        "company_name": info.get("longName", ticker),
        "sector": info.get("sector", ""),
        "current_price": price,
        "canslim_score": score,
        "canslim_max": len(checks),
        "grade": grade,
        "color": color,
        "checks": checks,
        "market_cap": safe_float(info.get("marketCap", 0)),
    }


# ── Dividend Growth ───────────────────────────────────────────────────────────

def compute_dividend_score(ticker: str) -> dict:
    """
    Score dividend sustainability and growth quality.
    Professional dividend investors look at: yield, payout ratio, FCF coverage,
    consecutive growth years, and revenue/earnings growth.
    """
    info   = _info(ticker)
    price  = safe_float(info.get("currentPrice") or info.get("regularMarketPrice", 0))
    dps    = safe_float(info.get("dividendRate", 0))           # annual dividend per share
    dy     = safe_float(info.get("dividendYield", 0)) * 100    # in %
    pr_raw = safe_float(info.get("payoutRatio"), None)
    pr     = pr_raw * 100 if pr_raw is not None else None
    fcf    = safe_float(info.get("freeCashflow", 0))
    ni     = safe_float(info.get("netIncomeToCommon", 0))
    shares = safe_float(info.get("sharesOutstanding", 0))
    rev_g  = safe_float(info.get("revenueGrowth", 0))
    if abs(rev_g) <= 0.5: rev_g *= 100

    div_paid = dps * shares if dps > 0 and shares > 0 else 0
    fcf_coverage = fcf / div_paid if div_paid > 0 and fcf > 0 else 0
    ni_coverage  = ni  / div_paid if div_paid > 0 and ni > 0 else 0

    sector = str(info.get("sector", "")).lower()
    is_reit = "real estate" in sector
    max_pr  = 95 if is_reit else 75  # REITs must pay out 90%+

    flags = []
    if dy < 1.0 and dps > 0:
        flags.append("Yield below 1% — minimal income return")
    if pr is not None and pr > max_pr and not is_reit:
        flags.append(f"Payout ratio {pr:.0f}% > {max_pr}% limit — sustainability risk")
    if fcf_coverage < 1.0 and fcf_coverage > 0:
        flags.append("FCF does not cover dividend — dividend funded by debt or cash")
    if dy > 8 and not is_reit:
        flags.append("Yield >8% may signal market pricing in a dividend cut")

    score = 0
    if 2 <= dy <= 7:      score += 25
    if pr is not None and 0 <= pr < max_pr: score += 25
    if fcf_coverage >= 1.5: score += 25
    if rev_g >= 5:         score += 25

    return {
        "ticker": ticker,
        "company_name": info.get("longName", ticker),
        "sector": info.get("sector", ""),
        "current_price": price,
        "dividend_yield_pct": round(dy, 2),
        "annual_dps": round(dps, 3),
        "payout_ratio_pct": round(pr, 1) if pr is not None else None,
        "fcf_coverage": round(fcf_coverage, 2),
        "ni_coverage":  round(ni_coverage, 2),
        "revenue_growth_pct": round(rev_g, 1),
        "sustainability_score": score,
        "flags": flags,
        "grade": ("A" if score >= 75 else "B" if score >= 50 else "C" if score >= 25 else "D"),
        "market_cap": safe_float(info.get("marketCap", 0)),
    }


def screen_dividend(tickers: list, min_yield: float = 2.0, progress_cb=None) -> pd.DataFrame:
    results = []
    for i, t in enumerate(tickers):
        if progress_cb:
            progress_cb(i, len(tickers), t)
        try:
            r = compute_dividend_score(t)
            if r.get("dividend_yield_pct", 0) >= min_yield:
                results.append(r)
        except Exception:
            pass
    if not results:
        return pd.DataFrame()
    return pd.DataFrame(results).sort_values("sustainability_score", ascending=False).reset_index(drop=True)
