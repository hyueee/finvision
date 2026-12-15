import os
import pandas as pd
from datetime import date, datetime

BASE_DIR = os.path.join("data", "outputs", "intraday")

_SUMMARY_COLS = [
    "symbol", "setup_bucket", "signal_quality", "total_score",
    "last_price", "gap_pct", "daily_return_pct",
    "relative_volume", "rsi_14", "strategy_hint",
]


def _today() -> str:
    return date.today().strftime("%Y-%m-%d")


def save_outputs(df: pd.DataFrame, mode: str) -> str:
    if df.empty:
        return ""

    dated = os.path.join(BASE_DIR, _today())
    os.makedirs(dated, exist_ok=True)
    os.makedirs(BASE_DIR, exist_ok=True)

    ranked = df.sort_values("total_score", ascending=False)
    ranked.to_csv(os.path.join(dated, "ranked.csv"), index=False)
    df.to_csv(os.path.join(dated, "raw.csv"), index=False)

    summary = ranked[[c for c in _SUMMARY_COLS if c in ranked.columns]].head(50)
    summary.to_csv(os.path.join(dated, "summary.csv"), index=False)

    ranked["scanned_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    ranked.to_csv(os.path.join(BASE_DIR, "ranked_latest.csv"), index=False)
    df.to_csv(os.path.join(BASE_DIR, "raw_latest.csv"), index=False)
    summary.to_csv(os.path.join(BASE_DIR, "summary_latest.csv"), index=False)

    _write_desk_report(ranked, mode, _today(), dated)
    try:
        from app.validation.point_in_time import capture_snapshot_best_effort
        capture_snapshot_best_effort(df, "intraday_scan", {"mode": mode})
    except Exception:
        pass
    return dated


def _fmt(row) -> str:
    sym = str(row.get("symbol", "?"))
    score = row.get("total_score", "?")
    quality = row.get("signal_quality", "?")
    bucket = str(row.get("setup_bucket", "?"))
    gap = row.get("gap_pct", 0)
    rv = row.get("relative_volume", 0)
    rsi = row.get("rsi_14", 0)
    hint = str(row.get("strategy_hint", ""))
    return (
        f"  {sym:<7} Score:{score:<5} {quality} | {bucket:<20} "
        f"Gap:{gap:+.1f}% RV:{rv:.1f}x RSI:{rsi:.0f}\n  > {hint}"
    )


def _bucket_top(df: pd.DataFrame, bucket: str, n: int = 5) -> pd.DataFrame:
    if "setup_bucket" not in df.columns:
        return pd.DataFrame()
    return df[df["setup_bucket"] == bucket].head(n)


def _write_desk_report(df: pd.DataFrame, mode: str, today: str, output_dir: str):
    lines = [
        "=" * 65,
        "  FinVision Intraday Scanner — Desk Report",
        f"  Date: {today}  |  Mode: {mode}  |  Signals: {len(df)}",
        "=" * 65, "",
    ]

    lines += ["TOP 20 RANKED SIGNALS:", "-" * 65]
    for _, r in df.head(20).iterrows():
        lines.append(_fmt(r))
    lines.append("")

    lines += ["TOP 10 A-RATED:", "-" * 65]
    a_df = df[df["signal_quality"] == "A"].head(10) if "signal_quality" in df.columns else pd.DataFrame()
    for _, r in a_df.iterrows():
        lines.append(_fmt(r))
    lines.append("")

    for bucket, label in [
        ("OPENING_MOMENTUM",  "TOP 5 OPENING MOMENTUM"),
        ("INTRADAY_BREAKOUT", "TOP 5 INTRADAY BREAKOUT"),
        ("GAP_AND_GO",        "TOP 5 GAP AND GO"),
        ("VWAP_RECLAIM",      "TOP 5 VWAP RECLAIM"),
        ("UNUSUAL_VOLUME",    "TOP 5 UNUSUAL VOLUME"),
        ("EVENT_DRIVEN",      "TOP 5 EVENT DRIVEN"),
    ]:
        sub = _bucket_top(df, bucket)
        if sub.empty:
            continue
        lines += [label, "-" * 65]
        for _, r in sub.iterrows():
            lines.append(_fmt(r))
        lines.append("")

    lines += [
        "=" * 65,
        "  Research use only. Not financial advice.",
        "  yfinance data may be delayed — verify with live feed before acting.",
        "=" * 65,
    ]

    with open(os.path.join(output_dir, "desk_report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def load_latest() -> pd.DataFrame:
    path = os.path.join(BASE_DIR, "ranked_latest.csv")
    if not os.path.exists(path):
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()
