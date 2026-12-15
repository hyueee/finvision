"""
Professional DCF (Discounted Cash Flow) Valuation Model.
Two-stage model: high-growth phase tapering to terminal growth.
Computes WACC from beta, risk-free rate (live ^TNX), and debt cost.
"""
import yfinance as yf
import pandas as pd
import numpy as np
from app.shared.utils import safe_float

EQUITY_RISK_PREMIUM = 0.055   # Damodaran long-run ERP for US market
DEFAULT_TERMINAL_GROWTH = 0.025


def _fetch_risk_free_rate() -> float:
    try:
        hist = yf.Ticker("^TNX").history(period="5d")
        if not hist.empty:
            return float(hist["Close"].iloc[-1]) / 100
    except Exception:
        pass
    return 0.045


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
        if s is None or len(s) == 0:
            return default
        v = s.iloc[n]
        return float(v) if pd.notna(v) else default
    except Exception:
        return default


def _get_historical_fcf(cf: pd.DataFrame) -> list:
    ocf_row = cap_row = None
    for idx in (cf.index if cf is not None and not cf.empty else []):
        s = str(idx).lower()
        if "operating" in s and "cash" in s:
            ocf_row = idx
        if "capital" in s and ("expenditure" in s or "capex" in s):
            cap_row = idx

    result = []
    for i, col in enumerate(cf.columns[:4]):
        ocf = _col(cf.loc[ocf_row] if ocf_row else pd.Series(), i) if ocf_row else 0
        cap = _col(cf.loc[cap_row] if cap_row else pd.Series(), i) if cap_row else 0
        if cap > 0:
            cap = -cap  # capex is cash outflow
        result.append(ocf + cap)
    return result


def _compute_wacc(info: dict, rf: float) -> float:
    beta = min(max(safe_float(info.get("beta", 1.0)) or 1.0, 0.3), 3.0)
    re   = rf + beta * EQUITY_RISK_PREMIUM  # cost of equity (CAPM)

    debt = safe_float(info.get("totalDebt", 0))
    mcap = safe_float(info.get("marketCap", 0))
    if debt <= 0 or mcap <= 0:
        return round(re, 4)

    total_v  = mcap + debt
    e_wt     = mcap / total_v
    d_wt     = debt / total_v
    int_exp  = abs(safe_float(info.get("interestExpense", 0)))
    rd       = min(max(int_exp / debt if debt > 0 and int_exp > 0 else 0.05, 0.02), 0.15)
    tax      = safe_float(info.get("taxRateForCalcs", 0.21))
    tax      = tax if 0 < tax < 0.5 else 0.21
    wacc     = e_wt * re + d_wt * rd * (1 - tax)
    return round(min(max(wacc, 0.05), 0.25), 4)


def run_dcf(ticker: str,
            projection_years: int = 10,
            terminal_growth: float = DEFAULT_TERMINAL_GROWTH,
            custom_growth_rate: float = None,   # in %, e.g. 12.0
            custom_wacc: float = None,           # in %, e.g. 9.0
            margin_of_safety_pct: float = 25.0) -> dict:
    """
    Full DCF valuation. Returns a dict with all model outputs.
    Pass custom_growth_rate / custom_wacc (in %) to override auto-calculation.
    """
    try:
        rf   = _fetch_risk_free_rate()
        t    = yf.Ticker(ticker)
        info = t.info or {}
        if not info:
            return {"error": f"No data for {ticker}"}

        try:
            cf = t.cashflow
        except Exception:
            cf = pd.DataFrame()
        try:
            inc = t.financials
        except Exception:
            inc = pd.DataFrame()

        # ── Base FCF ──────────────────────────────────────────────────────────
        hist_fcf = _get_historical_fcf(cf) if not cf.empty else []
        base_fcf = hist_fcf[0] if hist_fcf and hist_fcf[0] > 0 else safe_float(info.get("freeCashflow", 0))
        if base_fcf <= 0:
            base_fcf = safe_float(info.get("operatingCashflow", 0))
        if base_fcf <= 0:
            return {"error": (f"{ticker} has negative/zero FCF — DCF not applicable. "
                              "The company is not yet free-cash-flow positive.")}

        # ── Growth Rate ───────────────────────────────────────────────────────
        if custom_growth_rate is not None:
            growth_rate = custom_growth_rate / 100
        else:
            ag = safe_float(info.get("earningsGrowth", 0))
            rg = safe_float(info.get("revenueGrowth", 0))
            if abs(ag) < 0.005: ag = 0
            if abs(rg) < 0.005: rg = 0
            if ag > 0 and rg > 0:
                growth_rate = min(ag, rg)
            elif ag > 0:
                growth_rate = ag
            elif rg > 0:
                growth_rate = rg
            elif len(hist_fcf) >= 2 and hist_fcf[-1] > 0:
                n = len(hist_fcf) - 1
                growth_rate = (hist_fcf[0] / hist_fcf[-1]) ** (1 / n) - 1
            else:
                growth_rate = 0.08
            growth_rate = min(max(growth_rate, 0.0), 0.35)

        # ── WACC ─────────────────────────────────────────────────────────────
        wacc = (custom_wacc / 100) if custom_wacc is not None else _compute_wacc(info, rf)

        # ── Two-stage projection ──────────────────────────────────────────────
        mid = projection_years // 2
        rows = []
        cur_fcf = base_fcf
        for yr in range(1, projection_years + 1):
            if yr <= mid:
                g = growth_rate
            else:
                prog = (yr - mid) / (projection_years - mid)
                g = growth_rate + (terminal_growth - growth_rate) * prog
            cur_fcf *= (1 + g)
            pv = cur_fcf / ((1 + wacc) ** yr)
            rows.append({
                "Year": yr, "Phase": "Growth" if yr <= mid else "Taper",
                "FCF ($M)": round(cur_fcf / 1e6, 1),
                "Growth Rate": f"{g:.1%}",
                "PV of FCF ($M)": round(pv / 1e6, 1),
            })
        sum_pv = sum(r["PV of FCF ($M)"] for r in rows) * 1e6

        # ── Terminal value ────────────────────────────────────────────────────
        tg = min(terminal_growth, wacc * 0.8)
        last_fcf_val = rows[-1]["FCF ($M)"] * 1e6
        tv   = last_fcf_val * (1 + tg) / (wacc - tg)
        pv_tv = tv / ((1 + wacc) ** projection_years)

        # ── Equity value per share ────────────────────────────────────────────
        ev       = sum_pv + pv_tv
        debt     = safe_float(info.get("totalDebt", 0))
        cash     = safe_float(info.get("totalCash", 0))
        net_debt = debt - cash
        eq_val   = ev - net_debt
        shares   = safe_float(info.get("sharesOutstanding", 0))
        if shares <= 0:
            return {"error": "Shares outstanding not available."}
        iv = eq_val / shares
        if iv <= 0:
            return {"error": "Implied equity value is negative — net debt exceeds enterprise value."}

        price    = safe_float(info.get("currentPrice") or info.get("regularMarketPrice", 0))
        upside   = (iv / price - 1) * 100 if price > 0 else 0
        mos_px   = iv * (1 - margin_of_safety_pct / 100)

        # ── Sensitivity table (WACC × growth) ────────────────────────────────
        w_range  = [wacc - 0.02, wacc - 0.01, wacc, wacc + 0.01, wacc + 0.02]
        g_range  = [growth_rate * r for r in [0.6, 0.8, 1.0, 1.2, 1.4]]
        sens_rows = []
        for g in g_range:
            row = {"Growth Rate": f"{g:.1%}"}
            for w in w_range:
                fcf_pv_s = 0; cf_s = base_fcf
                for yr in range(1, projection_years + 1):
                    cf_s *= (1 + g)
                    fcf_pv_s += cf_s / ((1 + w) ** yr)
                tv_s  = cf_s * (1 + tg) / max(w - tg, 0.001)
                ev_s  = fcf_pv_s + tv_s / ((1 + w) ** projection_years)
                iv_s  = (ev_s - net_debt) / shares
                row[f"WACC {w:.1%}"] = f"${iv_s:.2f}" if iv_s > 0 else "neg."
            sens_rows.append(row)

        return {
            "error": None,
            "ticker": ticker,
            "company_name": info.get("longName", ticker),
            "current_price": price,
            "intrinsic_value": round(iv, 2),
            "upside_pct": round(upside, 1),
            "margin_of_safety_price": round(mos_px, 2),
            "wacc": wacc,
            "growth_rate": growth_rate,
            "terminal_growth": tg,
            "risk_free_rate": rf,
            "beta": safe_float(info.get("beta", 1.0)),
            "base_fcf": base_fcf,
            "enterprise_value": ev,
            "equity_value": eq_val,
            "net_debt": net_debt,
            "shares": shares,
            "sum_pv_fcf": sum_pv,
            "pv_terminal_value": pv_tv,
            "tv_pct_of_ev": round(pv_tv / ev * 100, 1) if ev > 0 else 0,
            "projection_df": pd.DataFrame(rows),
            "sensitivity_df": pd.DataFrame(sens_rows).set_index("Growth Rate"),
            "historical_fcf": hist_fcf,
        }

    except Exception as e:
        return {"error": f"DCF failed: {e}"}
