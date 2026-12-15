"""
alerts.py — Research alert and notification hooks.

Stub module. Implement to add price alert triggers, score threshold notifications,
or event-based webhook calls based on CompanySnapshot and ScoreBreakdown outputs.
"""

from __future__ import annotations

from typing import Optional, List

from .models import CompanySnapshot, ScoreBreakdown


def check_score_alert(snapshot: CompanySnapshot, threshold: float = 75.0) -> bool:
    """Return True if the research score exceeds the given threshold."""
    if snapshot.total_score is None:
        return False
    return snapshot.total_score >= threshold


def check_caution_alert(snapshot: CompanySnapshot, flags: Optional[List[str]] = None) -> bool:
    """Return True if any critical caution flags are present."""
    critical = {"HIGH_DEBT", "NEGATIVE_FCF", "STRETCHED_VALUATION", "MISSING_DATA"}
    active_flags = set(flags or snapshot.caution_flags or [])
    return bool(active_flags & critical)


def check_earnings_alert(snapshot: CompanySnapshot, days_threshold: int = 7) -> bool:
    """Return True if earnings are within the specified number of days."""
    if snapshot.days_to_earnings is None:
        return False
    return 0 <= snapshot.days_to_earnings <= days_threshold


def format_alert_summary(snapshot: CompanySnapshot) -> str:
    """Return a one-line alert summary string for logging or notification dispatch."""
    ticker = snapshot.ticker or "UNKNOWN"
    score = snapshot.total_score
    grade = snapshot.signal_quality or "N/A"
    bucket = snapshot.investment_bucket or "N/A"
    score_str = f"{score:.1f}" if score is not None else "N/A"
    return f"[ALERT] {ticker} | Score: {score_str}/100 ({grade}) | Bucket: {bucket}"
