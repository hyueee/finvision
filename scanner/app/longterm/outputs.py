import os
import pandas as pd
from datetime import date, datetime
from app.shared.utils import format_large_number

BASE_DIR = os.path.join("data", "outputs", "longterm")
_LEGACY_DIR = os.path.join("data", "outputs")

_SUMMARY_COLS = [
    "symbol", "company_name", "sector", "investment_bucket", "signal_quality",
    "total_score", "trailing_pe", "dividend_yield", "roe", "revenue_growth",
    "strategy_hint",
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

    summary_cols = [c for c in _SUMMARY_COLS if c in ranked.columns]
    summary = ranked[summary_cols].head(50)
    summary.to_csv(os.path.join(dated, "summary.csv"), index=False)

    ranked["scanned_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    ranked.to_csv(os.path.join(BASE_DIR, "ranked_latest.csv"), index=False)
    df.to_csv(os.path.join(BASE_DIR, "raw_latest.csv"), index=False)
    summary.to_csv(os.path.join(BASE_DIR, "summary_latest.csv"), index=False)

    _write_desk_report(ranked, mode, _today(), dated)
    try:
        from app.validation.point_in_time import capture_snapshot_best_effort
        capture_snapshot_best_effort(df, "longterm_scan", {"mode": mode})
    except Exception:
        pass
    return dated


def _bucket_top(df: pd.DataFrame, bucket: str, n: int = 5) -> pd.DataFrame:
    if "investment_bucket" not in df.columns:
        return pd.DataFrame()
    return df[df["investment_bucket"] == bucket].head(n)


def _fmt_row(row) -> str:
    sym = row.get("symbol", "?")
    name = str(row.get("company_name", ""))[:22]
    score = row.get("total_score", "?")
    quality = row.get("signal_quality", "?")
    bucket = row.get("investment_bucket", "?")
    pe = row.get("trailing_pe", 0)
    dy = row.get("dividend_yield", 0)
    pe_str = f"PE:{pe:.1f}" if pe and pe > 0 else "PE:—"
    dy_str = f"Div:{dy:.1f}%" if dy and dy > 0 else ""
    note = row.get("investment_note", "")[:60]
    return f"  {sym:<6} {name:<23} Score:{score:<5} {quality} | {bucket:<28} {pe_str} {dy_str}\n  > {note}"


def _write_desk_report(df: pd.DataFrame, mode: str, today: str, output_dir: str):
    lines = [
        "=" * 70,
        "  FinVision Long-Term Investing Scanner — Desk Report",
        f"  Date: {today}  |  Mode: {mode}  |  Names Scanned: {len(df)}",
        "=" * 70, "",
    ]

    lines += ["TOP 10 BY TOTAL SCORE:", "-" * 70]
    for _, r in df.head(10).iterrows():
        lines.append(_fmt_row(r))
    lines.append("")

    for bucket, label in [
        ("VALUE", "TOP 5 VALUE CANDIDATES"),
        ("QUALITY", "TOP 5 QUALITY BUSINESSES"),
        ("GROWTH_AT_REASONABLE_PRICE", "TOP 5 GROWTH AT REASONABLE PRICE"),
        ("DIVIDEND_INCOME", "TOP 5 DIVIDEND / INCOME"),
        ("COMPOUNDER", "TOP 5 LONG-TERM COMPOUNDERS"),
        ("OVERVALUED_CAUTION", "TOP 5 CAUTION / OVERVALUED"),
    ]:
        sub = _bucket_top(df, bucket)
        if sub.empty:
            continue
        lines += [label, "-" * 70]
        for _, r in sub.iterrows():
            lines.append(_fmt_row(r))
        lines.append("")

    lines += [
        "=" * 70,
        "  Research use only. Not financial advice.",
        "  Data: Yahoo Finance (may be delayed). Verify before acting.",
        "=" * 70,
    ]

    with open(os.path.join(output_dir, "desk_report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def load_latest() -> pd.DataFrame:
    for path in [
        os.path.join(BASE_DIR, "ranked_latest.csv"),
        os.path.join(_LEGACY_DIR, "ranked_latest.csv"),
    ]:
        if os.path.exists(path):
            try:
                return pd.read_csv(path)
            except Exception:
                pass
    return pd.DataFrame()
