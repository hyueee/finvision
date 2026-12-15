import pandas as pd
import logging
from app.market_scanner.detectors import classify_alert_category

log = logging.getLogger(__name__)

_SCORE_COLS = [
    "quality_score", "valuation_score", "growth_score", "trend_score",
    "momentum_score", "dividend_score", "sector_strength_score",
    "unusual_activity_score", "risk_score", "total_score",
]

_WATCHLIST_LABELS = {"STRONG_WATCH", "WATCH", "LIGHT_WATCH"}
_ALWAYS_INCLUDE_CATEGORIES = {"VALUE_TRAP_RISK", "UNUSUAL_ACTIVITY", "CAUTION_ALERT"}


def generate_alerts(df: pd.DataFrame) -> pd.DataFrame:
    """
    Assign alert_category to every row, then return the subset that warrants attention.

    Keeps rows where:
        - rating_label in (STRONG_WATCH, WATCH, LIGHT_WATCH), OR
        - alert_category in (VALUE_TRAP_RISK, UNUSUAL_ACTIVITY, CAUTION_ALERT)

    Returns DataFrame sorted by total_score descending.
    """
    if df.empty:
        return df.copy()

    result = df.copy()

    # Ensure score columns exist (default to 0 if absent)
    for col in _SCORE_COLS:
        if col not in result.columns:
            result[col] = 0

    # Ensure misc columns
    for col in ["unusual_signal", "rating_label", "total_score"]:
        if col not in result.columns:
            result[col] = None

    # Classify each row
    categories = []
    for _, row in result.iterrows():
        row_dict   = row.to_dict()
        scores     = {col: row_dict.get(col, 0) for col in _SCORE_COLS}
        categories.append(classify_alert_category(row_dict, scores))

    result["alert_category"] = categories

    # Filter
    rating_mask   = result["rating_label"].isin(_WATCHLIST_LABELS)
    category_mask = result["alert_category"].isin(_ALWAYS_INCLUDE_CATEGORIES)
    alerts = result[rating_mask | category_mask].copy()

    # Sort
    alerts["total_score"] = pd.to_numeric(alerts["total_score"], errors="coerce").fillna(0)
    alerts = alerts.sort_values("total_score", ascending=False).reset_index(drop=True)

    log.info(
        f"generate_alerts: {len(result)} rows → {len(alerts)} alerts "
        f"({alerts['alert_category'].value_counts().to_dict()})"
    )
    return alerts


def split_alert_tables(df: pd.DataFrame) -> dict:
    """
    Split the alerts DataFrame into labelled sub-tables for reporting.

    Returns dict with keys:
        strong_watch, watch, unusual_activity, quality_pullback,
        breakout, value_trap, dividend_quality, caution
    """
    if df.empty:
        return {
            "strong_watch":     pd.DataFrame(),
            "watch":            pd.DataFrame(),
            "unusual_activity": pd.DataFrame(),
            "quality_pullback": pd.DataFrame(),
            "breakout":         pd.DataFrame(),
            "value_trap":       pd.DataFrame(),
            "dividend_quality": pd.DataFrame(),
            "caution":          pd.DataFrame(),
        }

    def _safe_filter(col: str, value) -> pd.DataFrame:
        if col not in df.columns:
            return pd.DataFrame()
        return df[df[col] == value].copy()

    return {
        "strong_watch":     _safe_filter("rating_label", "STRONG_WATCH"),
        "watch":            _safe_filter("rating_label", "WATCH"),
        "unusual_activity": _safe_filter("alert_category", "UNUSUAL_ACTIVITY"),
        "quality_pullback": _safe_filter("alert_category", "QUALITY_PULLBACK"),
        "breakout":         _safe_filter("alert_category", "BREAKOUT_WATCH"),
        "value_trap":       _safe_filter("alert_category", "VALUE_TRAP_RISK"),
        "dividend_quality": _safe_filter("alert_category", "DIVIDEND_QUALITY_WATCH"),
        "caution":          _safe_filter("alert_category", "CAUTION_ALERT"),
    }
