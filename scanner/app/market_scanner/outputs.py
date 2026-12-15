import os
import logging
from datetime import date
import pandas as pd

from app.market_scanner.utils import today_str, fmt_pct, fmt_num, fmt_money, safe_float
from app.market_scanner.config import BASE_DIR, LATEST_DIR, RATING_LABELS

log = logging.getLogger(__name__)

# Column sets for each output CSV
_FULL_COLS = [
    "ticker", "market", "company_name", "sector", "industry",
    "current_price", "daily_return_pct", "market_cap",
    "trailing_pe", "forward_pe", "peg_ratio", "price_to_book",
    "revenue_growth", "earnings_growth", "profit_margin", "operating_margin",
    "roe", "free_cash_flow", "debt_to_equity",
    "dividend_yield", "payout_ratio",
    "return_5d_pct", "return_20d_pct", "return_60d_pct", "return_1y_pct",
    "sma_50", "sma_200", "rsi_14", "volume_ratio",
    "pct_vs_sma50", "pct_vs_sma200", "pct_from_20d_high", "pct_from_52w_high",
    "quality_score", "valuation_score", "growth_score", "trend_score",
    "momentum_score", "dividend_score", "sector_strength_score",
    "unusual_activity_score", "risk_score", "total_score",
    "rating_label", "confidence_label", "alert_category",
    "unusual_signal", "unusual_explanation",
    "why_it_appears", "why_it_may_be_attractive",
    "what_could_go_wrong", "what_to_check_before_acting", "beginner_summary",
]

_ALERT_COLS = [
    "ticker", "market", "company_name", "sector",
    "current_price", "daily_return_pct",
    "total_score", "rating_label", "confidence_label", "alert_category",
    "trailing_pe", "revenue_growth", "profit_margin",
    "return_20d_pct", "volume_ratio", "rsi_14",
    "unusual_signal",
    "beginner_summary",
]


def _ensure_cols(df: pd.DataFrame, cols: list) -> pd.DataFrame:
    """Return df with only the specified columns (adding missing ones as None)."""
    out = df.copy()
    for col in cols:
        if col not in out.columns:
            out[col] = None
    return out[[c for c in cols if c in out.columns]]


def _dated_dir() -> str:
    return os.path.join(BASE_DIR, today_str())


def _save_csv(df: pd.DataFrame, path: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    df.to_csv(path, index=False)
    log.info(f"Saved {len(df)} rows → {path}")


def save_all_outputs(
    full_df: pd.DataFrame,
    alerts_df: pd.DataFrame,
    alert_tables: dict,
    sector_df: pd.DataFrame,
    report_md: str,
) -> str:
    """
    Save all CSV and report files to a dated directory + latest copies.
    Returns the dated directory path.
    """
    dated = _dated_dir()
    latest = LATEST_DIR
    os.makedirs(dated, exist_ok=True)
    os.makedirs(latest, exist_ok=True)

    # Full scan
    if not full_df.empty:
        slim = _ensure_cols(full_df, _FULL_COLS)
        _save_csv(slim, os.path.join(dated, "full_scan.csv"))
        _save_csv(slim, os.path.join(latest, "full_scan.csv"))

    # Alerts
    if not alerts_df.empty:
        slim = _ensure_cols(alerts_df, _ALERT_COLS)
        _save_csv(slim, os.path.join(dated, "alerts.csv"))
        _save_csv(slim, os.path.join(latest, "alerts.csv"))

    # Alert sub-tables
    table_names = {
        "strong_watch":     "strong_watch.csv",
        "watch":            "watch.csv",
        "unusual_activity": "unusual_activity.csv",
        "quality_pullback": "quality_pullback.csv",
        "breakout":         "breakout.csv",
        "value_trap":       "value_trap.csv",
        "dividend_quality": "dividend_quality.csv",
        "caution":          "caution.csv",
    }
    for key, filename in table_names.items():
        sub = alert_tables.get(key, pd.DataFrame())
        if sub is not None and not sub.empty:
            slim = _ensure_cols(sub, _ALERT_COLS)
            _save_csv(slim, os.path.join(dated, filename))
            _save_csv(slim, os.path.join(latest, filename))

    # Sector rotation
    if sector_df is not None and not sector_df.empty:
        _save_csv(sector_df, os.path.join(dated, "sector_rotation.csv"))
        _save_csv(sector_df, os.path.join(latest, "sector_rotation.csv"))

    # Markdown report
    if report_md:
        report_path = os.path.join(dated, "report.md")
        latest_report = os.path.join(latest, "report.md")
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report_md)
        with open(latest_report, "w", encoding="utf-8") as f:
            f.write(report_md)
        log.info(f"Saved report → {report_path}")

    if full_df is not None and not full_df.empty:
        try:
            from app.validation.point_in_time import capture_snapshot_best_effort
            capture_snapshot_best_effort(full_df, "market_scan")
        except Exception:
            pass

    return dated


def build_report_md(
    full_df: pd.DataFrame,
    alerts_df: pd.DataFrame,
    sector_df: pd.DataFrame,
    alert_tables: dict,
) -> str:
    """
    Generate a Markdown summary report from scan results.
    """
    today = today_str()
    total_tickers = len(full_df) if full_df is not None else 0
    total_alerts  = len(alerts_df) if alerts_df is not None else 0

    lines = [
        f"# FinVision Market Scanner — {today}",
        "",
        f"**Scan Date:** {today}  ",
        f"**Total Tickers Scanned:** {total_tickers}  ",
        f"**Total Alerts Generated:** {total_alerts}  ",
        "",
        "---",
        "",
    ]

    # -- Top 10 opportunities --
    lines.append("## Top 10 Opportunities")
    lines.append("")
    if alerts_df is not None and not alerts_df.empty:
        top10 = alerts_df.head(10)
        lines.append("| # | Ticker | Market | Company | Score | Rating | Category | Summary |")
        lines.append("|---|--------|--------|---------|-------|--------|----------|---------|")
        for i, row in enumerate(top10.itertuples(), 1):
            ticker   = getattr(row, "ticker", "?")
            market   = getattr(row, "market", "?")
            company  = str(getattr(row, "company_name", ""))[:28]
            score    = fmt_num(getattr(row, "total_score", None))
            rating   = getattr(row, "rating_label", "?")
            category = getattr(row, "alert_category", "?")
            summary  = str(getattr(row, "beginner_summary", ""))[:60]
            lines.append(f"| {i} | {ticker} | {market} | {company} | {score} | {rating} | {category} | {summary} |")
    else:
        lines.append("_No alerts generated._")
    lines.append("")
    lines.append("---")
    lines.append("")

    # -- Top 5 US / Top 5 MY --
    for mkt, label in [("US", "Top 5 US"), ("MY", "Top 5 Malaysia (Bursa)")]:
        lines.append(f"## {label}")
        lines.append("")
        if alerts_df is not None and not alerts_df.empty and "market" in alerts_df.columns:
            sub = alerts_df[alerts_df["market"] == mkt].head(5)
            if not sub.empty:
                lines.append("| Ticker | Company | Score | Rating | Alert |")
                lines.append("|--------|---------|-------|--------|-------|")
                for row in sub.itertuples():
                    ticker  = getattr(row, "ticker", "?")
                    company = str(getattr(row, "company_name", ""))[:28]
                    score   = fmt_num(getattr(row, "total_score", None))
                    rating  = getattr(row, "rating_label", "?")
                    alert   = getattr(row, "alert_category", "?")
                    lines.append(f"| {ticker} | {company} | {score} | {rating} | {alert} |")
            else:
                lines.append(f"_No {mkt} alerts._")
        else:
            lines.append(f"_No {mkt} alerts._")
        lines.append("")

    lines.append("---")
    lines.append("")

    # -- Sector Rotation --
    lines.append("## Sector Rotation Summary")
    lines.append("")
    if sector_df is not None and not sector_df.empty:
        lines.append("| Sector | Status | Score | 20d Ret% | % >SMA50 | Explanation |")
        lines.append("|--------|--------|-------|----------|----------|-------------|")
        for row in sector_df.itertuples():
            sector  = getattr(row, "sector", "?")
            status  = getattr(row, "sector_status", "?")
            score   = fmt_num(getattr(row, "sector_strength_score", None))
            ret20   = fmt_pct(getattr(row, "avg_return_20d", None))
            sma50   = fmt_pct(getattr(row, "pct_above_sma50", None))
            explain = str(getattr(row, "sector_explanation", ""))[:80]
            lines.append(f"| {sector} | {status} | {score} | {ret20} | {sma50} | {explain} |")
    else:
        lines.append("_Sector data not available._")
    lines.append("")
    lines.append("---")
    lines.append("")

    # -- Unusual Activity --
    lines.append("## Unusual Activity")
    lines.append("")
    ua = alert_tables.get("unusual_activity", pd.DataFrame()) if alert_tables else pd.DataFrame()
    if ua is not None and not ua.empty:
        lines.append("| Ticker | Signal | Daily % | Vol Ratio | Explanation |")
        lines.append("|--------|--------|---------|-----------|-------------|")
        for row in ua.head(10).itertuples():
            ticker  = getattr(row, "ticker", "?")
            signal  = getattr(row, "unusual_signal", "?")
            dr      = fmt_pct(getattr(row, "daily_return_pct", None))
            vr      = fmt_num(getattr(row, "volume_ratio", None))
            expl    = str(getattr(row, "unusual_explanation", ""))[:70] if hasattr(row, "unusual_explanation") else ""
            lines.append(f"| {ticker} | {signal} | {dr} | {vr} | {expl} |")
    else:
        lines.append("_No unusual activity detected._")
    lines.append("")
    lines.append("---")
    lines.append("")

    # -- Key Cautions --
    lines.append("## Key Cautions")
    lines.append("")
    vt = alert_tables.get("value_trap", pd.DataFrame()) if alert_tables else pd.DataFrame()
    caution = alert_tables.get("caution", pd.DataFrame()) if alert_tables else pd.DataFrame()
    combined_caution = pd.concat(
        [df for df in [vt, caution] if df is not None and not df.empty], ignore_index=True
    )
    if not combined_caution.empty:
        lines.append("| Ticker | Category | Score | Summary |")
        lines.append("|--------|----------|-------|---------|")
        for row in combined_caution.head(10).itertuples():
            ticker   = getattr(row, "ticker", "?")
            cat      = getattr(row, "alert_category", "?")
            score    = fmt_num(getattr(row, "total_score", None))
            summary  = str(getattr(row, "beginner_summary", ""))[:70]
            lines.append(f"| {ticker} | {cat} | {score} | {summary} |")
    else:
        lines.append("_No caution flags in this scan._")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(f"_Generated by FinVision Market Scanner on {today}_")
    lines.append("")

    return "\n".join(lines)


def load_latest_scan() -> dict:
    """
    Load the latest scan outputs from the LATEST_DIR.
    Returns a dict keyed by filename → DataFrame (or None if not found).
    """
    files = {
        "full_scan":         "full_scan.csv",
        "alerts":            "alerts.csv",
        "sector_rotation":   "sector_rotation.csv",
        "strong_watch":      "strong_watch.csv",
        "watch":             "watch.csv",
        "unusual_activity":  "unusual_activity.csv",
        "quality_pullback":  "quality_pullback.csv",
        "breakout":          "breakout.csv",
        "value_trap":        "value_trap.csv",
        "dividend_quality":  "dividend_quality.csv",
        "caution":           "caution.csv",
    }
    result = {}
    for key, filename in files.items():
        path = os.path.join(LATEST_DIR, filename)
        if os.path.exists(path):
            try:
                result[key] = pd.read_csv(path)
            except Exception as e:
                log.warning(f"Failed to load {path}: {e}")
                result[key] = None
        else:
            result[key] = None
    return result
