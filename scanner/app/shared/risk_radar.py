"""Cross-scanner caution radar, daily history, alerts, and peer comparison."""

from __future__ import annotations

import os
from datetime import date

import pandas as pd


BASE_DIR = os.path.join("data", "outputs", "risk_radar")
HISTORY_PATH = os.path.join(BASE_DIR, "history.csv")

_SEVERITY_ORDER = {"WATCH": 1, "ELEVATED": 2, "HIGH": 3}


def _number(value, default=None):
    try:
        if pd.isna(value):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _text(row: pd.Series, *names: str, default: str = "") -> str:
    for name in names:
        value = row.get(name)
        if value is not None and not pd.isna(value) and str(value).strip():
            return str(value).strip()
    return default


def _evaluate_row(source: str, row: pd.Series) -> dict | None:
    ticker = _text(row, "ticker", "symbol", "underlying").upper()
    if not ticker:
        return None

    score = _number(row.get("total_options_score"), _number(row.get("total_score")))
    quality = _text(row, "signal_quality").upper()
    rating = _text(row, "rating", "rating_label").upper()
    category = _text(row, "category", "alert_category").upper()
    risk_level = _text(row, "risk_level").upper()
    trend = _text(row, "trend", "signal_regime").upper()
    sector = _text(row, "sector", "sector_label", default="Unknown")

    risk_points = 0
    reasons: list[str] = []

    if rating == "AVOID" or "AVOID" in category:
        risk_points += 55
        reasons.append("Scanner marked this name as avoid, usually because required data or liquidity is inadequate")
    value_trap_flag = str(row.get("is_value_trap_flag", "")).strip().lower() in ("true", "1", "yes")
    if category == "VALUE_TRAP_RISK" or value_trap_flag:
        risk_points += 45
        reasons.append("Value-trap pattern: inexpensive valuation is paired with weak business or price evidence")
    if risk_level == "HIGH" or "CAUTION_HIGH_RISK" in category:
        risk_points += 35
        reasons.append("High risk classification")
    low_grade = quality == "D" or rating == "IGNORE"
    if low_grade:
        risk_points += 22
        reasons.append("Low scanner grade")
    if score is not None and score < 35:
        risk_points += 10 if low_grade else 25
        reasons.append(f"Very low scanner score ({score:.0f}/100)")
    elif score is not None and score < 50:
        risk_points += 5 if low_grade else 12
        reasons.append(f"Below-threshold scanner score ({score:.0f}/100)")

    spread = _number(row.get("avg_spread_pct"))
    if spread is not None and spread > 15:
        risk_points += 35
        reasons.append(f"Options bid-ask spread is wide ({spread:.1f}%)")
    liquidity = _number(row.get("options_liquidity_score"), _number(row.get("liquidity_score")))
    if source == "Options" and liquidity is not None and liquidity < 35:
        risk_points += 25
        reasons.append(f"Weak options-chain liquidity ({liquidity:.0f}/100)")

    profit_margin = _number(row.get("profit_margin"))
    if profit_margin is not None and profit_margin < 0:
        risk_points += 18
        reasons.append("Negative profit margin")
    free_cash_flow = _number(row.get("free_cash_flow"))
    if free_cash_flow is not None and free_cash_flow < 0:
        risk_points += 15
        reasons.append("Negative free cash flow")
    debt_to_equity = _number(row.get("debt_to_equity"))
    if debt_to_equity is not None and debt_to_equity > 200 and "FINANC" not in sector.upper():
        risk_points += 12
        reasons.append(f"High debt-to-equity ({debt_to_equity:.0f}%)")

    if trend == "BEARISH":
        risk_points += 10
        reasons.append("Bearish price trend")
    days_to_earnings = _number(row.get("days_to_earnings"))
    if days_to_earnings is not None and 0 <= days_to_earnings <= 7:
        risk_points += 10
        reasons.append(f"Earnings event is within {days_to_earnings:.0f} days")

    caution = _text(row, "caution_note", "caution_flags", "what_could_go_wrong")
    if caution and caution.lower() not in ("none", "[]"):
        risk_points += 10
        reasons.append(caution[:180])

    if risk_points < 25:
        return None
    severity = "HIGH" if risk_points >= 55 else "ELEVATED" if risk_points >= 35 else "WATCH"
    return {
        "ticker": ticker,
        "company_name": _text(row, "company_name", default=ticker),
        "sector": sector,
        "risk_score": min(100, risk_points),
        "severity": severity,
        "scanner_score": score,
        "source": source,
        "reasons": reasons,
    }


def build_risk_radar(sources: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Aggregate caution evidence from latest scanner DataFrames by ticker."""
    flagged = []
    for source, df in sources.items():
        if df is None or df.empty:
            continue
        for _, row in df.iterrows():
            item = _evaluate_row(source, row)
            if item:
                flagged.append(item)
    if not flagged:
        return pd.DataFrame(columns=[
            "ticker", "company_name", "sector", "risk_score", "severity",
            "scanner_score", "sources", "reasons",
        ])

    combined = []
    for ticker, items in pd.DataFrame(flagged).groupby("ticker", sort=False):
        records = items.to_dict("records")
        sources_seen = list(dict.fromkeys(record["source"] for record in records))
        reasons = list(dict.fromkeys(reason for record in records for reason in record["reasons"]))
        highest = max(records, key=lambda record: record["risk_score"])
        corroboration = min(15, max(0, len(sources_seen) - 1) * 5)
        risk_score = min(100, highest["risk_score"] + corroboration)
        severity = "HIGH" if risk_score >= 55 else "ELEVATED" if risk_score >= 35 else "WATCH"
        combined.append({
            "ticker": ticker,
            "company_name": next((r["company_name"] for r in records if r["company_name"] != ticker), ticker),
            "sector": next((r["sector"] for r in records if r["sector"] != "Unknown"), "Unknown"),
            "risk_score": risk_score,
            "severity": severity,
            "scanner_score": highest["scanner_score"],
            "sources": ", ".join(sources_seen),
            "reasons": " • ".join(reasons),
        })
    return pd.DataFrame(combined).sort_values(["risk_score", "ticker"], ascending=[False, True]).reset_index(drop=True)


def build_peer_comparison(
    ticker: str,
    sources: dict[str, pd.DataFrame],
    radar_df: pd.DataFrame,
    limit: int = 5,
) -> pd.DataFrame:
    """Find stronger same-sector alternatives from the same saved scan data."""
    if radar_df.empty or ticker not in set(radar_df["ticker"]):
        return pd.DataFrame()
    target = radar_df[radar_df["ticker"] == ticker].iloc[0]
    sector = str(target.get("sector", "Unknown"))
    if not sector or sector == "Unknown":
        return pd.DataFrame()

    avoided = set(radar_df["ticker"])
    peers = []
    for source, df in sources.items():
        if df is None or df.empty:
            continue
        for _, row in df.iterrows():
            peer_ticker = _text(row, "ticker", "symbol", "underlying").upper()
            peer_sector = _text(row, "sector", "sector_label", default="Unknown")
            score = _number(row.get("total_options_score"), _number(row.get("total_score")))
            if peer_ticker and peer_ticker != ticker and peer_ticker not in avoided and peer_sector == sector and score is not None:
                peers.append({
                    "ticker": peer_ticker,
                    "company_name": _text(row, "company_name", default=peer_ticker),
                    "sector": peer_sector,
                    "scanner_score": score,
                    "signal_quality": _text(row, "signal_quality", "rating", "rating_label", default="—"),
                    "source": source,
                })
    if not peers:
        return pd.DataFrame()
    peer_df = pd.DataFrame(peers).sort_values("scanner_score", ascending=False)
    return peer_df.drop_duplicates("ticker").head(limit).reset_index(drop=True)


def load_risk_history() -> pd.DataFrame:
    if not os.path.exists(HISTORY_PATH):
        return pd.DataFrame()
    try:
        return pd.read_csv(HISTORY_PATH)
    except Exception:
        return pd.DataFrame()


def record_risk_snapshot(radar_df: pd.DataFrame, snapshot_date: str | None = None) -> pd.DataFrame:
    """Upsert today's radar so history changes at most once per ticker per day."""
    snapshot_date = snapshot_date or date.today().isoformat()
    history = load_risk_history()
    if not history.empty and "snapshot_date" in history.columns:
        history = history[history["snapshot_date"].astype(str) != snapshot_date]
    current = radar_df[["ticker", "risk_score", "severity", "sources", "reasons"]].copy()
    current.insert(0, "snapshot_date", snapshot_date)
    updated = pd.concat([history, current], ignore_index=True)
    os.makedirs(BASE_DIR, exist_ok=True)
    updated.to_csv(HISTORY_PATH, index=False)
    return updated


def build_risk_alerts(radar_df: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    """Compare current radar values with the most recent earlier daily snapshot."""
    if radar_df.empty or history.empty or "snapshot_date" not in history.columns:
        return pd.DataFrame()
    today = date.today().isoformat()
    previous = history[history["snapshot_date"].astype(str) < today].copy()
    if previous.empty:
        return pd.DataFrame()
    previous = previous.sort_values("snapshot_date").drop_duplicates("ticker", keep="last").set_index("ticker")
    alerts = []
    for _, row in radar_df.iterrows():
        ticker = row["ticker"]
        if ticker not in previous.index:
            if row["severity"] in ("HIGH", "ELEVATED"):
                alerts.append({"ticker": ticker, "alert": "NEW WARNING", "change": None, "severity": row["severity"]})
            continue
        prior = previous.loc[ticker]
        prior_score = _number(prior.get("risk_score"), 0)
        change = row["risk_score"] - prior_score
        prior_severity = str(prior.get("severity", "WATCH"))
        if change >= 10 or _SEVERITY_ORDER.get(row["severity"], 0) > _SEVERITY_ORDER.get(prior_severity, 0):
            alerts.append({"ticker": ticker, "alert": "RISK WORSENED", "change": change, "severity": row["severity"]})
    return pd.DataFrame(alerts)
