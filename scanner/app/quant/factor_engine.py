"""
Multi-Factor Ranking Engine — sector-calibrated composite scoring.

Five factors, each normalized 0-100, combined with sector-specific weights.
Different sectors have different primary drivers:
  Tech/Biotech:    Momentum + Technical dominate (growth + price action)
  Value/Financials:Value + Quality dominate (cheap price + stable earnings)
  Utilities/REITs: Value + Quality + Dividend (yield + stability)
  Industrials:     Technical + Quality + Momentum (cyclical but quality-driven)

Factor Score 0-100 → ranked 1-99 across universe.
Sector Factor Rank → ranked within peer group.
"""
import pandas as pd
import numpy as np
from app.shared.utils import safe_float
from app.shared.sector_profiles import get_swing_sector_key

# ── Default factor weights ────────────────────────────────────────────────────

DEFAULT_WEIGHTS = {
    "momentum":  0.25,
    "quality":   0.20,
    "value":     0.20,
    "technical": 0.20,
    "volume":    0.15,
}

# Sector-specific weights override: different sectors prioritize different factors
SECTOR_FACTOR_WEIGHTS: dict[str, dict] = {
    "TECH":          {"momentum": 0.30, "quality": 0.22, "value": 0.13, "technical": 0.22, "volume": 0.13},
    "SEMICONDUCTOR": {"momentum": 0.28, "quality": 0.22, "value": 0.15, "technical": 0.22, "volume": 0.13},
    "HEALTHCARE":    {"momentum": 0.22, "quality": 0.28, "value": 0.18, "technical": 0.22, "volume": 0.10},
    "BIOTECH":       {"momentum": 0.25, "quality": 0.20, "value": 0.12, "technical": 0.30, "volume": 0.13},
    "FINANCIALS":    {"momentum": 0.18, "quality": 0.30, "value": 0.28, "technical": 0.15, "volume": 0.09},
    "PHARMA":        {"momentum": 0.20, "quality": 0.28, "value": 0.20, "technical": 0.22, "volume": 0.10},
    "ENERGY":        {"momentum": 0.22, "quality": 0.20, "value": 0.28, "technical": 0.18, "volume": 0.12},
    "MATERIALS":     {"momentum": 0.22, "quality": 0.20, "value": 0.25, "technical": 0.18, "volume": 0.15},
    "CONSUMER_DISC": {"momentum": 0.25, "quality": 0.20, "value": 0.20, "technical": 0.22, "volume": 0.13},
    "CONSUMER_STAP": {"momentum": 0.15, "quality": 0.25, "value": 0.28, "technical": 0.15, "volume": 0.17},
    "INDUSTRIALS":   {"momentum": 0.22, "quality": 0.23, "value": 0.22, "technical": 0.20, "volume": 0.13},
    "REALESTATE":    {"momentum": 0.15, "quality": 0.22, "value": 0.30, "technical": 0.15, "volume": 0.18},
    "UTILITIES":     {"momentum": 0.12, "quality": 0.25, "value": 0.35, "technical": 0.12, "volume": 0.16},
    "TELECOM":       {"momentum": 0.15, "quality": 0.25, "value": 0.30, "technical": 0.15, "volume": 0.15},
    "ETF":           {"momentum": 0.28, "quality": 0.15, "value": 0.20, "technical": 0.27, "volume": 0.10},
}


def _norm(series: pd.Series, invert: bool = False) -> pd.Series:
    s = pd.to_numeric(series, errors="coerce").replace([np.inf, -np.inf], np.nan)
    if s.notna().sum() == 0:
        return pd.Series(50.0, index=series.index)
    # Winsorization keeps one data error/outlier from defining the whole rank.
    if s.notna().sum() >= 5:
        lower, upper = s.quantile([0.05, 0.95])
        s = s.clip(lower, upper)
    s = s.fillna(s.median())
    lo, hi = s.min(), s.max()
    if hi == lo:
        return pd.Series(50.0, index=series.index)
    out = (s - lo) / (hi - lo) * 100
    return 100 - out if invert else out


def _get_weights(sector_key: str) -> dict:
    return SECTOR_FACTOR_WEIGHTS.get(sector_key, DEFAULT_WEIGHTS)


def compute_factor_scores(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute per-factor scores and composite Factor Score for a scan result DataFrame.
    Works for both swing (technical) and longterm (fundamental) results.
    Returns df with: f_momentum, f_quality, f_value, f_technical, f_volume,
                     factor_score, factor_rank, sector_factor_rank.
    """
    out = df.copy()
    if len(out) == 0:
        return out

    # Determine sector key per stock
    def _get_key(row):
        if "sector_label" in row and pd.notna(row.get("sector_label")):
            # Map label back to key
            label = str(row.get("sector_label", ""))
            for k, v in {
                "Technology": "TECH", "Semiconductors": "SEMICONDUCTOR",
                "Healthcare": "HEALTHCARE", "Biotechnology": "BIOTECH",
                "Financials": "FINANCIALS", "Pharmaceuticals": "PHARMA",
                "Energy": "ENERGY", "Materials": "MATERIALS",
                "Consumer Discret.": "CONSUMER_DISC", "Consumer Staples": "CONSUMER_STAP",
                "Industrials": "INDUSTRIALS", "Real Estate / REIT": "REALESTATE",
                "Utilities": "UTILITIES", "Telecom": "TELECOM", "ETF": "ETF",
            }.items():
                if k.lower() in label.lower():
                    return v
        if "symbol" in row:
            return get_swing_sector_key(str(row.get("symbol", "")))
        return "GENERAL"

    out["_sector_key"] = out.apply(_get_key, axis=1)

    # ── Momentum Factor ───────────────────────────────────────────────────────
    r20  = _norm(pd.to_numeric(out.get("return_20d_pct",  pd.Series(0.0, index=out.index)), errors="coerce"))
    r60  = _norm(pd.to_numeric(out.get("return_60d_pct",  pd.Series(0.0, index=out.index)), errors="coerce"))
    r252 = _norm(pd.to_numeric(out.get("return_252d",     out.get("return_1y_pct", pd.Series(0.0, index=out.index))), errors="coerce"))
    rs   = _norm(pd.to_numeric(out.get("rs_rank",         pd.Series(50.0, index=out.index)), errors="coerce"))
    out["f_momentum"] = (r20 * 0.30 + r60 * 0.25 + r252 * 0.25 + rs * 0.20).round(1)

    # ── Quality Factor (sector-calibrated) ────────────────────────────────────
    if "roe" in out.columns:
        roe  = _norm(pd.to_numeric(out["roe"],          errors="coerce"))
        pm   = _norm(pd.to_numeric(out.get("profit_margin", pd.Series(0, index=out.index)), errors="coerce"))
        hs   = _norm(pd.to_numeric(out.get("health_score",  pd.Series(5, index=out.index)), errors="coerce"))
        roic = _norm(pd.to_numeric(out.get("roic",          pd.Series(0, index=out.index)), errors="coerce"))
        out["f_quality"] = (roe * 0.30 + pm * 0.25 + hs * 0.25 + roic * 0.20).round(1)
    else:
        sq_map = {"A": 90, "B": 70, "C": 50, "D": 25}
        sq = out.get("signal_quality", pd.Series("C", index=out.index)).map(sq_map).fillna(50)
        cf = _norm(pd.to_numeric(out.get("signal_confluence", pd.Series(0, index=out.index)), errors="coerce"))
        out["f_quality"] = (sq * 0.6 + cf * 0.4).round(1)

    # ── Value Factor (sector-calibrated, lower = better) ─────────────────────
    if "trailing_pe" in out.columns:
        # Loss-making/negative multiples are undefined, not "cheap".
        pe_raw = pd.to_numeric(out.get("trailing_pe", pd.Series(np.nan, index=out.index)), errors="coerce")
        pb_raw = pd.to_numeric(out.get("price_to_book", pd.Series(np.nan, index=out.index)), errors="coerce")
        ps_raw = pd.to_numeric(out.get("price_to_sales", pd.Series(np.nan, index=out.index)), errors="coerce")
        pe = _norm(pe_raw.where(pe_raw > 0), invert=True)
        pb = _norm(pb_raw.where(pb_raw > 0), invert=True)
        ps = _norm(ps_raw.where(ps_raw > 0), invert=True)
        dy = _norm(pd.to_numeric(out.get("dividend_yield", pd.Series(0, index=out.index)), errors="coerce"))

        # Sectors with high dividend expected: weight dividend yield more in value factor
        def _value_row(row, pe_v, pb_v, ps_v, dy_v):
            key = row.get("_sector_key", "GENERAL")
            if key in ("UTILITIES", "REALESTATE", "TELECOM", "CONSUMER_STAP"):
                # Yield-focused: dividend score matters more
                return pe_v * 0.25 + pb_v * 0.20 + ps_v * 0.15 + dy_v * 0.40
            elif key in ("TECH", "SEMICONDUCTOR", "BIOTECH"):
                # Growth sectors: P/S matters more than P/E
                return pe_v * 0.20 + pb_v * 0.15 + ps_v * 0.45 + dy_v * 0.20
            elif key in ("FINANCIALS",):
                # Banks: P/B is the primary metric
                return pe_v * 0.20 + pb_v * 0.55 + ps_v * 0.15 + dy_v * 0.10
            else:
                return pe_v * 0.35 + pb_v * 0.25 + ps_v * 0.20 + dy_v * 0.20

        out["f_value"] = out.apply(
            lambda r: _value_row(r,
                safe_float(pe.loc[r.name] if r.name in pe.index else 50),
                safe_float(pb.loc[r.name] if r.name in pb.index else 50),
                safe_float(ps.loc[r.name] if r.name in ps.index else 50),
                safe_float(dy.loc[r.name] if r.name in dy.index else 50),
            ), axis=1
        ).round(1)
    else:
        disc = _norm(pd.to_numeric(out.get("pct_from_52w_high", pd.Series(-10, index=out.index)), errors="coerce"), invert=True)
        out["f_value"] = disc.round(1)

    # ── Technical Factor ──────────────────────────────────────────────────────
    # Built from independent price inputs; using total_score here would count
    # every upstream component again inside the factor composite.
    sma50 = _norm(pd.to_numeric(out.get("pct_vs_sma50", pd.Series(np.nan, index=out.index)), errors="coerce"))
    sma200 = _norm(pd.to_numeric(out.get("pct_vs_sma200", pd.Series(np.nan, index=out.index)), errors="coerce"))
    r20_tech = _norm(pd.to_numeric(out.get("return_20d_pct", pd.Series(np.nan, index=out.index)), errors="coerce"))
    rsi_raw = pd.to_numeric(out.get("rsi_14", pd.Series(np.nan, index=out.index)), errors="coerce")
    rsi_balance = (100 - (rsi_raw - 55).abs() * 2).clip(0, 100).fillna(50)
    out["f_technical"] = (sma50 * 0.30 + sma200 * 0.30 + r20_tech * 0.25 + rsi_balance * 0.15).round(1)

    # ── Volume Factor ─────────────────────────────────────────────────────────
    vr  = _norm(pd.to_numeric(out.get("volume_ratio",  pd.Series(1.0, index=out.index)), errors="coerce"))
    obv = pd.to_numeric(out.get("obv_rising", pd.Series(True, index=out.index)), errors="coerce").fillna(0).astype(float) * 100
    out["f_volume"] = (vr * 0.7 + obv * 0.3).round(1)

    # ── Composite Factor Score (sector-specific weights) ──────────────────────
    def _composite(row):
        key = row.get("_sector_key", "GENERAL")
        w   = _get_weights(key)
        return (
            safe_float(row.get("f_momentum",  50)) * w["momentum"]  +
            safe_float(row.get("f_quality",   50)) * w["quality"]   +
            safe_float(row.get("f_value",     50)) * w["value"]      +
            safe_float(row.get("f_technical", 50)) * w["technical"]  +
            safe_float(row.get("f_volume",    50)) * w["volume"]
        )

    out["factor_score"] = out.apply(_composite, axis=1).round(1)

    # ── Universe Factor Rank 1-99 ─────────────────────────────────────────────
    n = len(out)
    if n > 1:
        rank = out["factor_score"].rank(method="min", ascending=True)
        out["factor_rank"] = ((rank - 1) / (n - 1) * 98 + 1).round(0).astype(int).clip(1, 99)
    else:
        out["factor_rank"] = 50

    # ── Sector Factor Rank (within sector peer group) ─────────────────────────
    def _sector_rank(values):
        if len(values) <= 1:
            return pd.Series(50, index=values.index)
        rank = values.rank(method="min", ascending=True)
        return ((rank - 1) / (len(values) - 1) * 98 + 1).round(0).astype(int).clip(1, 99)

    out["sector_factor_rank"] = out.groupby("_sector_key")["factor_score"].transform(_sector_rank)
    out = out.drop(columns=["_sector_key"], errors="ignore")

    return out.sort_values("factor_score", ascending=False)
