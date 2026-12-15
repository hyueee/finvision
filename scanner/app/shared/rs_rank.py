"""
IBD-style Relative Strength (RS) Rank — compares each stock's 12-month
price performance against every other stock in the universe, normalized 1-99.

Also computes sector-relative RS (rank within sector peer group).

RS 90+ = top 10% of all stocks — this is where the biggest winners come from.
RS < 70 = underperformer — avoid buying until RS improves.
Sector RS 90+ = leading within its own sector peer group.
"""
import pandas as pd
import numpy as np
from app.shared.utils import safe_float


def compute_rs_score(r63: float, r126: float, r189: float, r252: float) -> float:
    """IBD approximation: weight recent performance more than older quarters."""
    return r63 * 0.40 + r126 * 0.20 + r189 * 0.20 + r252 * 0.20


def _percentile_rank(scores: pd.Series) -> pd.Series:
    """Convert raw scores to 1-99 percentile rank."""
    n = len(scores)
    if n <= 1:
        return pd.Series(50, index=scores.index)
    rank = scores.rank(method="min", ascending=True)
    return ((rank - 1) / (n - 1) * 98 + 1).round(0).astype(int).clip(1, 99)


def _rs_label(rank: int) -> str:
    if rank >= 90: return "Top 10%"
    if rank >= 80: return "Strong"
    if rank >= 70: return "Moderate"
    if rank >= 50: return "Average"
    return "Weak"


def rank_rs(results_df: pd.DataFrame) -> pd.DataFrame:
    """
    Given a DataFrame with return columns, compute:
      rs_score        — raw composite RS score
      rs_rank         — 1-99 percentile rank vs full universe
      rs_label        — human-readable label
      sector_rs_rank  — 1-99 rank within same sector group
      sector_rs_label — label for sector rank

    Uses: return_63d, return_126d, return_189d, return_252d
    Falls back to: return_20d_pct, return_60d_pct, return_1y_pct
    """
    if results_df.empty:
        return results_df

    df = results_df.copy()

    for col in ["return_63d", "return_126d", "return_189d", "return_252d"]:
        if col not in df.columns:
            # Best available fallback
            if col == "return_63d":
                df[col] = df.get("return_20d_pct", pd.Series(0, index=df.index))
            elif col == "return_126d":
                df[col] = df.get("return_60d_pct", pd.Series(0, index=df.index))
            elif col == "return_189d":
                df[col] = df.get("return_60d_pct", pd.Series(0, index=df.index)) * 1.5
            elif col == "return_252d":
                df[col] = df.get("return_1y_pct", df.get("return_60d_pct", pd.Series(0, index=df.index)) * 3)

    df["rs_score"] = df.apply(
        lambda r: compute_rs_score(
            safe_float(r.get("return_63d",  0)),
            safe_float(r.get("return_126d", 0)),
            safe_float(r.get("return_189d", 0)),
            safe_float(r.get("return_252d", 0)),
        ), axis=1
    )

    # Universe-wide RS rank
    df["rs_rank"]  = _percentile_rank(df["rs_score"])
    df["rs_label"] = df["rs_rank"].apply(_rs_label)

    # Sector-relative RS rank — rank within each sector group
    sector_col = None
    for col in ["sector_label", "sector_key", "sector", "sector_group"]:
        if col in df.columns:
            sector_col = col
            break

    if sector_col:
        sector_ranks = df.groupby(sector_col)["rs_score"].transform(_percentile_rank)
        df["sector_rs_rank"]  = sector_ranks.round(0).astype(int).clip(1, 99)
        df["sector_rs_label"] = df["sector_rs_rank"].apply(_rs_label)
    else:
        df["sector_rs_rank"]  = df["rs_rank"]
        df["sector_rs_label"] = df["rs_label"]

    return df
