"""
Statistical Pairs Trading Scanner.

Finds cointegrated stock pairs — historically correlated stocks that
have temporarily diverged. Trade the spread back to mean.

Method:
  1. Compute 60-day Pearson correlation
  2. OLS hedge ratio: A = β × B + ε → β = cov(A,B)/var(B)
  3. Spread = A - β × B
  4. Z-score = (spread - mean) / std
  5. ADF-lite stationarity test (statsmodels if available, manual fallback)
  6. Signal: |Z| > 2.0 → trade the spread

Trade logic:
  Z > +2: A is expensive vs B → SELL A, BUY B
  Z < -2: A is cheap vs B  → BUY A, SELL B
  Z → 0: close both legs
"""
import pandas as pd
import numpy as np
from app.shared.data_sources import get_daily_history
from app.shared.utils import safe_float

try:
    from statsmodels.tsa.stattools import adfuller
    _HAS_STATSMODELS = True
except ImportError:
    _HAS_STATSMODELS = False


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _zscore(series: pd.Series) -> pd.Series:
    mean, std = series.mean(), series.std()
    return (series - mean) / std if std > 0 else pd.Series(0, index=series.index)


def _adf_pvalue(series: pd.Series) -> float:
    """ADF test p-value — low p-value means spread is stationary (cointegrated)."""
    if _HAS_STATSMODELS:
        try:
            result = adfuller(series.dropna(), autolag="AIC")
            return float(result[1])  # p-value
        except Exception:
            pass
    # Manual fallback: simple AR(1) t-stat
    try:
        s = series.dropna().values
        y  = s[1:]
        x  = s[:-1]
        beta = np.cov(x, y)[0, 1] / np.var(x) - 1  # AR(1) - 1
        resid = y - (x * (1 + beta))
        se = np.std(resid) / (np.sqrt(np.var(x) * len(x)))
        t_stat = beta / se if se > 0 else 0
        # Rough p-value approximation: t < -3 ≈ p < 0.05
        return 0.01 if t_stat < -3 else 0.05 if t_stat < -2 else 0.15
    except Exception:
        return 1.0


def _hedge_ratio(a: pd.Series, b: pd.Series) -> float:
    """OLS hedge ratio β such that spread = A - β×B is stationary."""
    try:
        cov  = np.cov(a, b)[0, 1]
        var_b = np.var(b)
        return cov / var_b if var_b > 0 else 1.0
    except Exception:
        return 1.0


# ─── Pair Analyzer ────────────────────────────────────────────────────────────

def analyze_pair(sym_a: str, sym_b: str, period: str = "6mo") -> dict | None:
    """
    Analyze a single stock pair for cointegration and current trading signal.
    Returns None if pair is invalid or not cointegrated.
    """
    df_a = get_daily_history(sym_a, period=period)
    df_b = get_daily_history(sym_b, period=period)

    if df_a.empty or df_b.empty:
        return None

    # Align on common dates
    prices = pd.DataFrame({"A": df_a["Close"], "B": df_b["Close"]}).dropna()
    if len(prices) < 60:
        return None

    a, b = prices["A"], prices["B"]

    # Correlation
    corr = round(float(a.corr(b)), 3)
    if corr < 0.60:
        return None  # Not correlated enough

    # Hedge ratio + spread
    beta   = _hedge_ratio(a, b)
    spread = a - beta * b

    # Stationarity test
    p_val = _adf_pvalue(spread)

    # Z-score
    z_series = _zscore(spread)
    z_current = round(float(z_series.iloc[-1]), 2)
    z_5d_ago  = round(float(z_series.iloc[-5]),  2) if len(z_series) >= 5 else z_current

    # Signal
    if z_current > 2.0:
        signal = "SHORT_SPREAD"  # A expensive vs B — sell A, buy B
        signal_text = f"SELL {sym_a} / BUY {sym_b}"
    elif z_current < -2.0:
        signal = "LONG_SPREAD"   # A cheap vs B — buy A, sell B
        signal_text = f"BUY {sym_a} / SELL {sym_b}"
    elif abs(z_current) < 0.5 and abs(z_5d_ago) >= 1.5:
        signal = "CLOSE"
        signal_text = "Close existing pairs position (spread reverted)"
    else:
        signal = "MONITOR"
        signal_text = "No signal — spread within normal range"

    # Half-life of mean reversion (Ornstein-Uhlenbeck approximation)
    try:
        z_vals = z_series.values
        lambda_ = -np.log(np.corrcoef(z_vals[:-1], z_vals[1:])[0, 1])
        half_life = round(np.log(2) / lambda_, 1) if lambda_ > 0 else None
    except Exception:
        half_life = None

    return {
        "sym_a":      sym_a,
        "sym_b":      sym_b,
        "correlation": corr,
        "p_value":    round(p_val, 3),
        "cointegrated": p_val < 0.10,
        "hedge_ratio": round(beta, 3),
        "z_score":    z_current,
        "z_5d_ago":   z_5d_ago,
        "signal":     signal,
        "signal_text": signal_text,
        "half_life_days": half_life,
        "price_a":    round(float(a.iloc[-1]), 2),
        "price_b":    round(float(b.iloc[-1]), 2),
        "spread_mean": round(float(spread.mean()), 2),
        "spread_std":  round(float(spread.std()), 2),
        "spread_current": round(float(spread.iloc[-1]), 2),
    }


# ─── Universe Pair Scanner ────────────────────────────────────────────────────

def scan_pairs(symbols: list, max_pairs: int | None = None,
               same_sector_only: bool = True, progress_cb=None) -> pd.DataFrame:
    """
    Scan a list of symbols for cointegrated pairs.
    When same_sector_only=True (default), only tests pairs within the same sector.
    This reduces O(n²) combinations to manageable sector-grouped pairs.
    Returns DataFrame of significant pairs sorted by |Z-score|.
    """
    from app.shared.sector_profiles import get_swing_sector_key

    # Fetch all prices first
    prices = {}
    sector_map = {}
    for i, sym in enumerate(symbols):
        if progress_cb:
            progress_cb(i, len(symbols), sym)
        try:
            df = get_daily_history(sym, period="6mo")
            if not df.empty and len(df) >= 60:
                prices[sym] = df["Close"]
                sector_map[sym] = get_swing_sector_key(sym)
        except Exception:
            pass

    syms = list(prices.keys())
    results = []

    # Test pairs — grouped by sector when same_sector_only=True
    for i in range(len(syms)):
        for j in range(i + 1, len(syms)):
            # Sector filter: skip cross-sector pairs when enabled
            if same_sector_only:
                sec_a = sector_map.get(syms[i], "GENERAL")
                sec_b = sector_map.get(syms[j], "GENERAL")
                if sec_a != sec_b and "GENERAL" not in (sec_a, sec_b):
                    continue
            sym_a, sym_b = syms[i], syms[j]
            try:
                a, b = prices[sym_a].align(prices[sym_b], join="inner")
                if len(a) < 60:
                    continue

                corr = float(a.corr(b))
                if corr < 0.65:
                    continue

                beta   = _hedge_ratio(a, b)
                spread = a - beta * b
                p_val  = _adf_pvalue(spread)
                if p_val >= 0.15:
                    continue  # Not cointegrated

                z = _zscore(spread)
                z_cur = float(z.iloc[-1])

                if abs(z_cur) < 1.5:
                    continue  # No trade signal

                results.append({
                    "Pair":          f"{sym_a}/{sym_b}",
                    "Sym A":         sym_a,
                    "Sym B":         sym_b,
                    "Sector":        sector_map.get(sym_a, "General"),
                    "Correlation":   round(corr, 2),
                    "ADF p-value":   round(p_val, 3),
                    "Hedge Ratio β": round(beta, 3),
                    "Z-Score":       round(z_cur, 2),
                    "Signal":        f"SHORT {sym_a}/BUY {sym_b}" if z_cur > 0 else f"BUY {sym_a}/SHORT {sym_b}",
                    "Action":        "RESEARCH" if abs(z_cur) >= 2.0 and p_val < 0.05 else "WATCH",
                })

            except Exception:
                pass

    if not results:
        return pd.DataFrame()

    df_out = pd.DataFrame(results)
    df_out["abs_z"] = df_out["Z-Score"].abs()
    ranked = df_out.sort_values("abs_z", ascending=False).drop("abs_z", axis=1)
    return ranked.head(max_pairs).reset_index(drop=True) if max_pairs else ranked.reset_index(drop=True)
