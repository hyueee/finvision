import os
import pandas as pd
from datetime import date, datetime

BASE_DIR = os.path.join("data", "outputs", "options")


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

    summary_cols = [
        "underlying", "option_type", "strike", "expiry", "dte",
        "scanner_bucket", "total_score", "signal_quality", "strategy_hint",
        "implied_volatility", "volume", "open_interest",
    ]
    summary = ranked[[c for c in summary_cols if c in ranked.columns]].head(50)
    summary.to_csv(os.path.join(dated, "summary.csv"), index=False)

    ranked["scanned_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    ranked.to_csv(os.path.join(BASE_DIR, "ranked_latest.csv"), index=False)
    df.to_csv(os.path.join(BASE_DIR, "raw_latest.csv"), index=False)
    summary.to_csv(os.path.join(BASE_DIR, "summary_latest.csv"), index=False)

    _write_desk_report(ranked, mode, _today(), dated)
    try:
        from app.validation.point_in_time import capture_snapshot_best_effort
        capture_snapshot_best_effort(df, "options_contract_scan", {"mode": mode})
    except Exception:
        pass
    return dated


def _write_desk_report(df: pd.DataFrame, mode: str, today: str, output_dir: str):
    lines = [
        "=" * 60,
        "  FinVision Options Scanner — Desk Report",
        f"  Date: {today}  |  Mode: {mode}  |  Total Signals: {len(df)}",
        "=" * 60, "",
    ]

    lines += ["TOP 5 TICKERS BY SIGNAL COUNT:"]
    if "underlying" in df.columns:
        for sym, cnt in df.groupby("underlying").size().sort_values(ascending=False).head(5).items():
            lines.append(f"  {sym}: {cnt} signals")

    lines += ["", "TOP 5 BY TOTAL SCORE:"]
    for _, r in df.head(5).iterrows():
        lines.append(
            f"  {r.get('underlying','?')} | {r.get('option_type','?')} "
            f"${r.get('strike',0):.1f} exp:{r.get('expiry','?')} | "
            f"Score:{r.get('total_score','?')} {r.get('signal_quality','?')} | "
            f"{r.get('scanner_bucket','?')} | IV:{r.get('implied_volatility',0):.2f}"
        )

    lines += ["", "TOP 5 BY OPEN INTEREST:"]
    if "open_interest" in df.columns:
        for _, r in df.nlargest(5, "open_interest").iterrows():
            lines.append(
                f"  {r.get('underlying','?')} | OI:{int(r.get('open_interest',0))} "
                f"Vol:{int(r.get('volume',0))} | Score:{r.get('total_score','?')}"
            )

    lines += ["", "TOP 5 EVENT SETUPS (Upcoming Earnings):"]
    event_df = df[df["has_upcoming_earnings"] == True].head(5) if "has_upcoming_earnings" in df.columns else pd.DataFrame()
    if not event_df.empty:
        for _, r in event_df.iterrows():
            lines.append(
                f"  {r.get('underlying','?')} | Earnings in {r.get('days_to_earnings','?')}d | "
                f"{r.get('event_tag','?')} | Score:{r.get('total_score','?')}"
            )
    else:
        lines.append("  No upcoming earnings events in current results.")

    lines += ["", "TRADE NOTES (Top 10):"]
    for _, r in df.head(10).iterrows():
        note = str(r.get("trade_note", "") or "")
        if note:
            tag = f"[{r.get('underlying','?')} {r.get('option_type','?')} ${r.get('strike',0):.0f}]"
            lines.append(f"  {tag} {note[:120]}")

    lines += [
        "", "=" * 60,
        "  Research use only. Not financial advice.",
        "=" * 60,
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
