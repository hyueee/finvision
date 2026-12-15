import os
import pandas as pd
from datetime import date, datetime

BASE_DIR = os.path.join("data", "outputs", "swing")

_SUMMARY_COLS = [
    "symbol", "setup_bucket", "signal_quality", "total_score",
    "latest_close", "daily_return_pct", "return_20d_pct",
    "volume_ratio", "rsi_14", "strategy_hint",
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

    # Excel export with conditional formatting
    try:
        excel_path = os.path.join(dated, "swing_results.xlsx")
        _write_excel(ranked, excel_path)
        _write_excel(ranked, os.path.join(BASE_DIR, "swing_latest.xlsx"))
    except Exception:
        pass

    _write_desk_report(ranked, mode, _today(), dated)
    try:
        from app.validation.point_in_time import capture_snapshot_best_effort
        capture_snapshot_best_effort(df, "swing_scan", {"mode": mode})
    except Exception:
        pass
    return dated


def _write_excel(df: pd.DataFrame, path: str):
    """Write formatted Excel with color-coded signal quality and scores."""
    try:
        import openpyxl
        from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        return  # openpyxl not installed — skip silently

    export_cols = [c for c in [
        "symbol", "setup_bucket", "signal_quality", "total_score", "rs_rank",
        "stage_label", "latest_close", "return_20d_pct", "return_252d",
        "volume_ratio", "rsi_14", "adx_14", "conviction_tier",
        "stop_loss", "target_1r", "target_2r",
        "has_upcoming_earnings", "earnings_date", "strategy_hint",
    ] if c in df.columns]

    sub = df[export_cols].head(100).copy()
    sub.columns = [c.replace("_", " ").title() for c in sub.columns]

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Swing Signals"

    # Header row
    header_fill = PatternFill("solid", fgColor="1E1E2E")
    header_font = Font(bold=True, color="FFFFFF")
    thin = Side(style="thin", color="444444")
    border = Border(bottom=Side(style="thin", color="555555"))

    for col_idx, col_name in enumerate(sub.columns, 1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    # Quality colors
    quality_colors = {"A": "1B5E20", "B": "0D47A1", "C": "E65100", "D": "B71C1C"}
    score_fills = {
        range(80, 101): "1B5E20",  # green
        range(65, 80):  "0D47A1",  # blue
        range(50, 65):  "E65100",  # orange
        range(0, 50):   "B71C1C",  # red
    }

    for row_idx, (_, row) in enumerate(sub.iterrows(), 2):
        for col_idx, val in enumerate(row, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.alignment = Alignment(horizontal="center")
            col_name = sub.columns[col_idx - 1].lower()

            # Color signal quality
            if "quality" in col_name and val in quality_colors:
                cell.fill = PatternFill("solid", fgColor=quality_colors[val])
                cell.font = Font(bold=True, color="FFFFFF")
            # Color score
            if "score" in col_name and isinstance(val, (int, float)):
                for rng, color in score_fills.items():
                    if int(val) in rng:
                        cell.fill = PatternFill("solid", fgColor=color)
                        cell.font = Font(color="FFFFFF")
                        break
            # Color earnings warning
            if "earnings" in col_name and val is True:
                cell.fill = PatternFill("solid", fgColor="7B1FA2")
                cell.font = Font(color="FFFFFF", bold=True)

        # Alternate row shading
        if row_idx % 2 == 0:
            for c in range(1, len(sub.columns) + 1):
                if not ws.cell(row=row_idx, column=c).fill.fgColor.rgb:
                    ws.cell(row=row_idx, column=c).fill = PatternFill("solid", fgColor="1A1A2E")

    # Auto-width
    for col_idx in range(1, len(sub.columns) + 1):
        max_len = max(len(str(ws.cell(row=r, column=col_idx).value or ""))
                      for r in range(1, min(len(sub)+2, 51)))
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 3, 35)

    ws.freeze_panes = "A2"
    wb.save(path)


def _fmt(row) -> str:
    sym = str(row.get("symbol", "?"))
    score = row.get("total_score", "?")
    quality = row.get("signal_quality", "?")
    bucket = str(row.get("setup_bucket", "?"))
    rsi = row.get("rsi_14", 0)
    vr = row.get("volume_ratio", 0)
    r20 = row.get("return_20d_pct", 0)
    hint = str(row.get("strategy_hint", ""))
    return (
        f"  {sym:<7} Score:{score:<5} {quality} | {bucket:<22} "
        f"RSI:{rsi:.0f} VR:{vr:.1f}x R20:{r20:+.1f}%\n  > {hint}"
    )


def _bucket_top(df: pd.DataFrame, bucket: str, n: int = 5) -> pd.DataFrame:
    if "setup_bucket" not in df.columns:
        return pd.DataFrame()
    return df[df["setup_bucket"] == bucket].head(n)


def _write_desk_report(df: pd.DataFrame, mode: str, today: str, output_dir: str):
    lines = [
        "=" * 65,
        "  FinVision Swing Scanner — Desk Report",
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
        ("BREAKOUT", "TOP 5 BREAKOUT"),
        ("PULLBACK", "TOP 5 PULLBACK"),
        ("MOMENTUM", "TOP 5 MOMENTUM"),
        ("REVERSAL_WATCH", "TOP 5 REVERSAL WATCH"),
        ("TREND_CONTINUATION", "TOP 5 TREND CONTINUATION"),
        ("EVENT_DRIVEN", "TOP 5 EVENT DRIVEN"),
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
