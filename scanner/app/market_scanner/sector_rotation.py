import pandas as pd
import numpy as np
import logging
from app.market_scanner.utils import safe_float

log = logging.getLogger(__name__)


def compute_sector_rotation(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute sector-level rotation metrics from the full scan DataFrame.

    Input columns expected (will default if missing):
        sector, return_5d_pct, return_20d_pct, return_60d_pct,
        current_price, sma_50, sma_200, volume_ratio,
        rating_label, pct_from_20d_high

    Returns a DataFrame with one row per sector, sorted by sector_strength_score desc.
    """
    if df.empty:
        return pd.DataFrame()

    required_cols = ["sector", "return_5d_pct", "return_20d_pct", "return_60d_pct",
                     "current_price", "sma_50", "sma_200", "volume_ratio", "rating_label"]
    for col in required_cols:
        if col not in df.columns:
            df[col] = None

    # Coerce numeric columns
    for col in ["return_5d_pct", "return_20d_pct", "return_60d_pct",
                "current_price", "sma_50", "sma_200", "volume_ratio"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # pct_from_20d_high default
    if "pct_from_20d_high" not in df.columns:
        df["pct_from_20d_high"] = None
    df["pct_from_20d_high"] = pd.to_numeric(df["pct_from_20d_high"], errors="coerce")

    # Derived flags
    df["_above_sma50"]  = df["current_price"] > df["sma_50"]
    df["_above_sma200"] = df["current_price"] > df["sma_200"]
    df["_near_high"]    = df["pct_from_20d_high"] > -3

    sector_rows = []

    for sector, grp in df.groupby("sector", sort=False):
        if pd.isna(sector) or str(sector).strip() == "":
            sector = "Unknown"

        n = len(grp)

        avg_return_5d  = float(grp["return_5d_pct"].mean())  if grp["return_5d_pct"].notna().any()  else 0.0
        avg_return_20d = float(grp["return_20d_pct"].mean()) if grp["return_20d_pct"].notna().any() else 0.0
        avg_return_60d = float(grp["return_60d_pct"].mean()) if grp["return_60d_pct"].notna().any() else 0.0

        pct_above_sma50  = float(grp["_above_sma50"].sum() / n * 100)  if n > 0 else 0.0
        pct_above_sma200 = float(grp["_above_sma200"].sum() / n * 100) if n > 0 else 0.0
        avg_volume_ratio = float(grp["volume_ratio"].mean()) if grp["volume_ratio"].notna().any() else 1.0

        # Breakout count: near 20d high AND strong/watch rating
        strong_labels = {"STRONG_WATCH", "WATCH"}
        is_strong = grp["rating_label"].isin(strong_labels)
        breakout_count = int((is_strong & grp["_near_high"]).sum())
        strong_watch_count = int(is_strong.sum())

        # Sector strength score — all inputs normalised to 0-100 range before weighting.
        # Returns are clipped to ±30% (anything beyond is outlier noise for sector scoring).
        # pct_above_sma50 is already 0-100.
        # avg_volume_ratio normalised: 1.0 = neutral (50pts), 2.0 = high (100pts), 0.5 = low (0pts).
        ret20_norm  = max(0.0, min(100.0, (avg_return_20d + 30) / 60 * 100))
        ret5_norm   = max(0.0, min(100.0, (avg_return_5d  + 15) / 30 * 100))
        vol_norm    = max(0.0, min(100.0, (avg_volume_ratio - 0.5) / 1.5 * 100))
        sma50_norm  = pct_above_sma50  # already 0-100

        raw_score = (
            ret20_norm * 0.35
            + sma50_norm * 0.30
            + ret5_norm  * 0.20
            + vol_norm   * 0.15
        )

        sector_rows.append({
            "sector":              sector,
            "stock_count":         n,
            "avg_return_5d":       round(avg_return_5d, 2),
            "avg_return_20d":      round(avg_return_20d, 2),
            "avg_return_60d":      round(avg_return_60d, 2),
            "pct_above_sma50":     round(pct_above_sma50, 1),
            "pct_above_sma200":    round(pct_above_sma200, 1),
            "avg_volume_ratio":    round(avg_volume_ratio, 2),
            "breakout_count":      breakout_count,
            "strong_watch_count":  strong_watch_count,
            "_raw_score":          raw_score,
        })

    if not sector_rows:
        return pd.DataFrame()

    result = pd.DataFrame(sector_rows)

    # Normalise _raw_score to 0-100
    min_raw = result["_raw_score"].min()
    max_raw = result["_raw_score"].max()
    if max_raw > min_raw:
        result["sector_strength_score"] = (
            (result["_raw_score"] - min_raw) / (max_raw - min_raw) * 100
        ).round(1)
    else:
        result["sector_strength_score"] = 50.0

    result = result.drop(columns=["_raw_score"])
    result = result.sort_values("sector_strength_score", ascending=False).reset_index(drop=True)

    # Rank
    result["sector_rank"] = result["sector_strength_score"].rank(
        ascending=False, method="min"
    ).astype(int)

    # Status (quintile-based)
    n_sectors = len(result)
    q1 = max(1, int(n_sectors * 0.2))
    q2 = max(2, int(n_sectors * 0.4))
    q3 = max(3, int(n_sectors * 0.6))
    q4 = max(4, int(n_sectors * 0.8))

    def _status(rank: int) -> str:
        if rank <= q1:
            return "LEADING"
        if rank <= q2:
            return "IMPROVING"
        if rank <= q3:
            return "NEUTRAL"
        if rank <= q4:
            return "WEAKENING"
        return "LAGGING"

    result["sector_status"] = result["sector_rank"].apply(_status)

    # Explanation
    def _explain(row) -> str:
        status = row["sector_status"]
        avg20  = row["avg_return_20d"]
        pct50  = row["pct_above_sma50"]
        sc     = row["strong_watch_count"]

        if status == "LEADING":
            return (
                f"{row['sector']} is a leading sector with {avg20:+.1f}% average 20-day return "
                f"and {pct50:.0f}% of stocks above their 50-day moving average."
            )
        if status == "IMPROVING":
            return (
                f"{row['sector']} is gaining momentum — {pct50:.0f}% of stocks are above SMA-50 "
                f"and the 20-day average return is {avg20:+.1f}%."
            )
        if status == "NEUTRAL":
            return (
                f"{row['sector']} is holding steady with mixed signals; "
                f"{sc} stocks in the watch list."
            )
        if status == "WEAKENING":
            return (
                f"{row['sector']} is showing weakness — most stocks are below key moving averages "
                f"with a {avg20:+.1f}% 20-day return."
            )
        return (
            f"{row['sector']} is lagging the broader market with {avg20:+.1f}% average 20-day return "
            f"and only {pct50:.0f}% of stocks above SMA-50."
        )

    result["sector_explanation"] = result.apply(_explain, axis=1)

    return result
