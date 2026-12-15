"""Cross-scanner score distribution and redundancy diagnostics."""
from __future__ import annotations

import itertools
import pandas as pd


def _score_components(df: pd.DataFrame, score_col: str) -> list[str]:
    excluded = {score_col, "total_score", "total_options_score", "risk_score"}
    return [
        column for column in df.columns
        if column.endswith("_score") and column not in excluded
        and pd.to_numeric(df[column], errors="coerce").notna().sum() >= 3
    ]


def analyze_score_distribution(df: pd.DataFrame, score_col: str) -> dict:
    if df is None or df.empty or score_col not in df.columns:
        return {"summary": {}, "components": pd.DataFrame(), "redundancy_flags": []}

    raw = pd.to_numeric(df[score_col], errors="coerce")
    scores = raw.dropna()
    if scores.empty:
        return {"summary": {}, "components": pd.DataFrame(), "redundancy_flags": []}

    p10, median, p90 = scores.quantile([0.10, 0.50, 0.90])
    missing_pct = (1 - len(scores) / len(df)) * 100
    unique_ratio = scores.nunique() / len(scores)
    flags = []
    if len(scores) < 20:
        flags.append("SMALL_SAMPLE")
    if scores.std(ddof=0) < 5:
        flags.append("LOW_DISPERSION")
    if (scores >= 95).mean() > 0.20:
        flags.append("HIGH_SCORE_SATURATION")
    if (scores <= 5).mean() > 0.20:
        flags.append("LOW_SCORE_SATURATION")
    if unique_ratio < 0.20:
        flags.append("LOW_SCORE_RESOLUTION")
    if missing_pct > 20:
        flags.append("HIGH_MISSING_SCORE_RATE")

    components = _score_components(df, score_col)
    component_rows = []
    numeric_total = pd.to_numeric(df[score_col], errors="coerce")
    for component in components:
        values = pd.to_numeric(df[component], errors="coerce")
        component_rows.append({
            "component": component,
            "available_pct": round(values.notna().mean() * 100, 1),
            "mean": round(values.mean(), 1),
            "std_dev": round(values.std(ddof=0), 1),
            "correlation_to_total": round(values.corr(numeric_total), 3),
        })

    redundancy = []
    numeric_components = {
        column: pd.to_numeric(df[column], errors="coerce") for column in components
    }
    for left, right in itertools.combinations(components, 2):
        corr = numeric_components[left].corr(numeric_components[right])
        if pd.notna(corr) and abs(corr) >= 0.85:
            redundancy.append({"component_a": left, "component_b": right, "correlation": round(corr, 3)})

    summary = {
        "rows": len(df), "scored_rows": len(scores),
        "mean": round(scores.mean(), 1), "std_dev": round(scores.std(ddof=0), 1),
        "p10": round(p10, 1), "median": round(median, 1), "p90": round(p90, 1),
        "spread_p90_p10": round(p90 - p10, 1),
        "missing_pct": round(missing_pct, 1), "unique_pct": round(unique_ratio * 100, 1),
        "diagnostic_flags": ", ".join(flags) if flags else "OK",
    }
    return {
        "summary": summary,
        "components": pd.DataFrame(component_rows).sort_values("correlation_to_total", ascending=False)
        if component_rows else pd.DataFrame(),
        "redundancy_flags": redundancy,
    }


def add_score_percentile(df: pd.DataFrame, score_col: str) -> pd.DataFrame:
    out = df.copy()
    if out.empty or score_col not in out.columns:
        return out
    values = pd.to_numeric(out[score_col], errors="coerce")
    out["score_percentile"] = (values.rank(method="average", pct=True) * 100).round(1)
    return out
