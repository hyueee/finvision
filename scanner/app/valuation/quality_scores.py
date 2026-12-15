"""
Professional accounting quality and risk scores:
- Piotroski F-Score  (9-point financial health)
- Altman Z-Score     (bankruptcy prediction)
- Beneish M-Score    (earnings manipulation detection)
- DuPont ROE decomposition
"""
import yfinance as yf
import pandas as pd
import numpy as np
from app.shared.utils import safe_float


def _fetch_all(ticker: str) -> dict:
    t = yf.Ticker(ticker)
    info = {}; income = pd.DataFrame(); balance = pd.DataFrame(); cashflow = pd.DataFrame()
    try: info = t.info or {}
    except Exception: pass
    try: income = t.financials
    except Exception: pass
    try: balance = t.balance_sheet
    except Exception: pass
    try: cashflow = t.cashflow
    except Exception: pass
    return {"info": info, "income": income, "balance": balance, "cashflow": cashflow}


def _row(df: pd.DataFrame, *keys) -> pd.Series:
    if df is None or df.empty:
        return pd.Series(dtype=float)
    for key in keys:
        for idx in df.index:
            if key.lower() in str(idx).lower():
                return df.loc[idx]
    return pd.Series(dtype=float)


def _col(s: pd.Series, n: int = 0, default: float = 0.0) -> float:
    try:
        if s is None or len(s) == 0: return default
        v = s.iloc[n]
        return float(v) if pd.notna(v) else default
    except Exception:
        return default


# ── Piotroski F-Score ─────────────────────────────────────────────────────────

def compute_piotroski(info: dict, income: pd.DataFrame,
                      balance: pd.DataFrame, cashflow: pd.DataFrame) -> dict:
    """
    9-point binary score. 7-9 = strong quality, 4-6 = neutral, 0-3 = weak.
    """
    s = {}  # individual scores

    # Profitability
    roa = safe_float(info.get("returnOnAssets", 0))
    ocf = safe_float(info.get("operatingCashflow", 0))
    fcf = safe_float(info.get("freeCashflow", 0))
    ni  = safe_float(info.get("netIncomeToCommon", 0))
    ta  = safe_float(info.get("totalAssets", 0))

    s["F1 ROA positive"]  = 1 if roa > 0 else 0
    s["F2 OCF positive"]  = 1 if ocf > 0 else 0
    s["F3 FCF positive"]  = 1 if fcf > 0 else 0
    s["F4 OCF > Net Income"] = 1 if (ta > 0 and ocf / ta > ni / ta) else 0

    # Leverage / Liquidity
    cr = safe_float(info.get("currentRatio", 0))
    s["F5 Current ratio >= 1"] = 1 if cr >= 1.0 else 0
    s["F6 Leverage stable"]    = 1  # default; updated below if historical data available
    s["F7 No significant dilution"] = 1  # default pass

    if not balance.empty and len(balance.columns) >= 2:
        try:
            ltd0 = _col(_row(balance, "long term debt", "total debt"), 0)
            ltd1 = _col(_row(balance, "long term debt", "total debt"), 1)
            eq0  = _col(_row(balance, "stockholder", "total equity"), 0)
            eq1  = _col(_row(balance, "stockholder", "total equity"), 1)
            lev0 = ltd0 / eq0 if eq0 > 0 else 0
            lev1 = ltd1 / eq1 if eq1 > 0 else 0
            s["F6 Leverage stable"] = 1 if lev0 <= lev1 * 1.05 else 0
        except Exception:
            pass

    # Operational efficiency
    gm = safe_float(info.get("grossMargins", 0))
    s["F8 Gross margin adequate"] = 1 if gm >= 0.20 else 0
    rev = safe_float(info.get("totalRevenue", 0))
    s["F9 Asset turnover positive"] = 1 if (ta > 0 and rev / ta > 0.3) else 0

    if not income.empty and not balance.empty and len(income.columns) >= 2:
        try:
            rev0 = _col(_row(income, "total revenue", "revenue"), 0)
            rev1 = _col(_row(income, "total revenue", "revenue"), 1)
            cgs0 = _col(_row(income, "cost of revenue", "cost of goods"), 0)
            cgs1 = _col(_row(income, "cost of revenue", "cost of goods"), 1)
            gm0  = (rev0 - cgs0) / rev0 if rev0 > 0 else 0
            gm1  = (rev1 - cgs1) / rev1 if rev1 > 0 else 0
            s["F8 Gross margin adequate"] = 1 if gm0 > gm1 else (1 if gm0 >= 0.20 else 0)

            ta0 = _col(_row(balance, "total assets"), 0)
            ta1 = _col(_row(balance, "total assets"), 1)
            at0 = rev0 / ta0 if ta0 > 0 else 0
            at1 = rev1 / ta1 if ta1 > 0 else 0
            s["F9 Asset turnover positive"] = 1 if at0 > at1 else 0
        except Exception:
            pass

    total = sum(s.values())
    grade = ("Strong" if total >= 7 else "Neutral" if total >= 4 else "Weak")
    color = ("#22c55e" if total >= 7 else "#f59e0b" if total >= 4 else "#ef4444")

    return {
        "f_score": total,
        "grade": grade,
        "color": color,
        "scores": s,
        "note": (
            "Score 7-9: High accounting quality — strong buy signal in academic research.\n"
            "Score 4-6: Average quality — neutral.\n"
            "Score 0-3: Low quality — elevated risk of financial distress."
        ),
    }


# ── Altman Z-Score ────────────────────────────────────────────────────────────

def compute_altman_z(info: dict, income: pd.DataFrame, balance: pd.DataFrame) -> dict:
    """
    Z = 1.2×X1 + 1.4×X2 + 3.3×X3 + 0.6×X4 + 1.0×X5
    Not designed for financial companies.
    """
    sector = str(info.get("sector", "")).lower()
    if any(x in sector for x in ["financial", "bank", "insurance"]):
        return {"z_score": None, "zone": "N/A (Financial Sector)", "color": "#888",
                "note": "Altman Z-Score is not applicable to banks or financial companies.", "components": {}}

    ta   = safe_float(info.get("totalAssets", 0))
    if ta <= 0:
        return {"z_score": None, "zone": "Insufficient Data", "color": "#888",
                "note": "Total assets not available.", "components": {}}

    mcap = safe_float(info.get("marketCap", 0))
    rev  = safe_float(info.get("totalRevenue", 0))
    ebit = safe_float(info.get("ebit", 0))
    debt = safe_float(info.get("totalDebt", 0))

    wc = re = 0.0
    if not balance.empty:
        try:
            ca  = _col(_row(balance, "current assets", "total current assets"), 0)
            cl  = _col(_row(balance, "current liabilities", "total current liabilities"), 0)
            wc  = ca - cl
        except Exception: pass
        try:
            re = _col(_row(balance, "retained earnings"), 0)
        except Exception: pass

    x1 = wc   / ta
    x2 = re   / ta
    x3 = ebit / ta if ebit != 0 else 0
    x4 = mcap / debt if debt > 0 else (mcap / ta if ta > 0 else 0)
    x5 = rev  / ta if rev > 0 else 0

    z = 1.2*x1 + 1.4*x2 + 3.3*x3 + 0.6*x4 + 1.0*x5

    if z > 2.99:
        zone, color = "Safe Zone", "#22c55e"
        note = "Low bankruptcy risk. Financially stable."
    elif z > 1.81:
        zone, color = "Grey Zone", "#f59e0b"
        note = "Moderate distress risk. Monitor closely."
    else:
        zone, color = "Distress Zone", "#ef4444"
        note = "High bankruptcy risk. Strong caution advised."

    return {
        "z_score": round(z, 2),
        "zone": zone,
        "color": color,
        "note": note,
        "components": {
            "X1 Working Capital/Assets": round(x1, 3),
            "X2 Retained Earnings/Assets": round(x2, 3),
            "X3 EBIT/Assets": round(x3, 3),
            "X4 Market Cap/Liabilities": round(x4, 3),
            "X5 Revenue/Assets": round(x5, 3),
        },
    }


# ── Beneish M-Score ──────────────────────────────────────────────────────────

def compute_beneish_m(info: dict, income: pd.DataFrame, balance: pd.DataFrame) -> dict:
    """
    8-variable earnings manipulation detection model.
    M > -1.78 → likely manipulator (Beneish 1999).
    Requires 2 years of financial data.
    """
    if income.empty or balance.empty or len(income.columns) < 2 or len(balance.columns) < 2:
        return {"m_score": None, "risk": "Insufficient Data", "color": "#888",
                "note": "Need 2+ years of financials.", "components": {}}

    def sdiv(a, b):
        return a / b if b and b != 0 else 0.0

    try:
        rev0  = _col(_row(income, "total revenue", "revenue"), 0)
        rev1  = _col(_row(income, "total revenue", "revenue"), 1)
        cogs0 = _col(_row(income, "cost of revenue", "cost of goods"), 0)
        cogs1 = _col(_row(income, "cost of revenue", "cost of goods"), 1)
        ni0   = _col(_row(income, "net income"), 0)
        dep0  = _col(_row(income, "depreciation", "amortization"), 0)
        dep1  = _col(_row(income, "depreciation", "amortization"), 1)
        sga0  = _col(_row(income, "selling", "general"), 0)
        sga1  = _col(_row(income, "selling", "general"), 1)

        ar0   = _col(_row(balance, "receivable", "accounts receivable"), 0)
        ar1   = _col(_row(balance, "receivable", "accounts receivable"), 1)
        ta0   = _col(_row(balance, "total assets"), 0)
        ta1   = _col(_row(balance, "total assets"), 1)
        ca0   = _col(_row(balance, "current assets"), 0)
        ca1   = _col(_row(balance, "current assets"), 1)
        ppe0  = _col(_row(balance, "net ppe", "property plant"), 0)
        ppe1  = _col(_row(balance, "net ppe", "property plant"), 1)
        ltd0  = _col(_row(balance, "long term debt"), 0)
        ltd1  = _col(_row(balance, "long term debt"), 1)

        DSRI  = sdiv(sdiv(ar0, rev0), sdiv(ar1, rev1))
        gm0   = sdiv(rev0 - cogs0, rev0)
        gm1   = sdiv(rev1 - cogs1, rev1)
        GMI   = sdiv(gm1, gm0)
        nca0  = 1 - sdiv(ca0 + ppe0, ta0)
        nca1  = 1 - sdiv(ca1 + ppe1, ta1)
        AQI   = sdiv(nca0, nca1)
        SGI   = sdiv(rev0, rev1)
        dr0   = sdiv(dep0, dep0 + ppe0)
        dr1   = sdiv(dep1, dep1 + ppe1)
        DEPI  = sdiv(dr1, dr0)
        SGAI  = sdiv(sdiv(sga0, rev0), sdiv(sga1, rev1))
        lev0  = sdiv(ltd0, ta0)
        lev1  = sdiv(ltd1, ta1)
        LVGI  = sdiv(lev0, lev1)
        ocf   = safe_float(info.get("operatingCashflow", 0))
        TATA  = sdiv(ni0 - ocf, ta0)

        M = (-4.84 + 0.920*DSRI + 0.528*GMI + 0.404*AQI + 0.892*SGI
             + 0.115*DEPI - 0.172*SGAI + 4.679*TATA - 0.327*LVGI)

        if M > -1.78:
            risk, color = "HIGH MANIPULATION RISK", "#ef4444"
            note = "M > -1.78: Possible earnings manipulation. Scrutinise receivables and accruals."
        elif M > -2.22:
            risk, color = "MODERATE RISK", "#f59e0b"
            note = "M in grey zone. Some warning signals present."
        else:
            risk, color = "LOW RISK", "#22c55e"
            note = "M < -2.22: Low probability of earnings manipulation."

        return {
            "m_score": round(M, 2),
            "risk": risk, "color": color, "note": note,
            "components": {
                "DSRI (Receivables Index)": round(DSRI, 3),
                "GMI (Gross Margin Index)": round(GMI, 3),
                "AQI (Asset Quality Index)": round(AQI, 3),
                "SGI (Sales Growth Index)": round(SGI, 3),
                "DEPI (Depreciation Index)": round(DEPI, 3),
                "SGAI (SG&A Index)": round(SGAI, 3),
                "TATA (Accruals/Assets)": round(TATA, 3),
                "LVGI (Leverage Index)": round(LVGI, 3),
            },
        }
    except Exception as e:
        return {"m_score": None, "risk": "Error", "color": "#888",
                "note": str(e), "components": {}}


# ── DuPont Decomposition ──────────────────────────────────────────────────────

def compute_dupont(info: dict) -> dict:
    """3-factor DuPont: ROE = Net Margin × Asset Turnover × Equity Multiplier"""
    pm  = safe_float(info.get("profitMargins", 0))
    rev = safe_float(info.get("totalRevenue", 0))
    ta  = safe_float(info.get("totalAssets", 0))
    bvps= safe_float(info.get("bookValue", 0))
    shares = safe_float(info.get("sharesOutstanding", 0))
    eq  = bvps * shares if bvps > 0 and shares > 0 else 0

    at  = rev / ta if ta > 0 and rev > 0 else 0
    em  = ta / eq  if eq > 0 and ta > 0 else 0
    roe = safe_float(info.get("returnOnEquity", 0))

    dupont_roe = pm * at * em

    if em > 5:
        driver = "Leverage-driven ROE — verify sustainability of debt load"
    elif pm > 0.20:
        driver = "Margin-driven ROE — pricing power and cost discipline"
    elif at > 1.5:
        driver = "Turnover-driven ROE — efficient asset utilisation"
    else:
        driver = "Balanced ROE drivers"

    return {
        "roe_reported": round(roe * 100, 1),
        "roe_dupont":   round(dupont_roe * 100, 1),
        "net_margin":   round(pm * 100, 1),
        "asset_turnover": round(at, 2),
        "equity_multiplier": round(em, 2),
        "driver": driver,
    }


# ── Master runner ─────────────────────────────────────────────────────────────

def run_full_quality(ticker: str) -> dict:
    """Run all quality models for a ticker. Returns combined result dict."""
    d = _fetch_all(ticker)
    info    = d["info"]
    income  = d["income"]
    balance = d["balance"]
    cashflow= d["cashflow"]

    piotroski = compute_piotroski(info, income, balance, cashflow)
    altman    = compute_altman_z(info, income, balance)
    beneish   = compute_beneish_m(info, income, balance)
    dupont    = compute_dupont(info)

    # Overall grade
    f = piotroski["f_score"]
    z = altman.get("z_score")
    m = beneish.get("m_score")
    flags = []
    if f <= 3:
        flags.append("Low Piotroski F-Score — accounting quality concerns")
    if z is not None and z < 1.81:
        flags.append("Altman Z in Distress Zone — elevated bankruptcy risk")
    if m is not None and m > -1.78:
        flags.append("Beneish M-Score: possible earnings manipulation")

    grade = ("A" if f >= 7 and not flags else
             "B" if f >= 5 and len(flags) <= 1 else
             "C" if f >= 4 else "D")

    return {
        "ticker": ticker,
        "company_name": info.get("longName", ticker),
        "quality_grade": grade,
        "flags": flags,
        "piotroski": piotroski,
        "altman": altman,
        "beneish": beneish,
        "dupont": dupont,
        "info": info,
    }
