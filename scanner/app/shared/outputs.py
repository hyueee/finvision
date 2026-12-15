import os
import pandas as pd
from app.shared.utils import today_str, now_str

BASE_OUTPUT_DIR = "data/outputs"


def ensure_dir(path: str):
    os.makedirs(path, exist_ok=True)


def save_scanner_outputs(df: pd.DataFrame, scanner_type: str, mode: str) -> str:
    """Save raw, ranked, summary CSVs and desk report for a scanner type."""
    if df.empty:
        return ""

    scanner_dir = os.path.join(BASE_OUTPUT_DIR, scanner_type)
    dated_dir = os.path.join(scanner_dir, today_str())
    ensure_dir(dated_dir)
    ensure_dir(scanner_dir)

    ranked = df.sort_values("total_score", ascending=False)

    ranked.to_csv(os.path.join(dated_dir, "ranked.csv"), index=False)
    df.to_csv(os.path.join(dated_dir, "raw.csv"), index=False)
    ranked.to_csv(os.path.join(scanner_dir, "ranked_latest.csv"), index=False)
    df.to_csv(os.path.join(scanner_dir, "raw_latest.csv"), index=False)

    try:
        from app.validation.point_in_time import capture_snapshot_best_effort
        capture_snapshot_best_effort(
            df, f"{scanner_type}_scan", {"mode": mode, "legacy_output_path": True}
        )
    except Exception:
        pass

    return dated_dir


def load_latest(scanner_type: str) -> pd.DataFrame:
    path = os.path.join(BASE_OUTPUT_DIR, scanner_type, "ranked_latest.csv")
    if not os.path.exists(path):
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()
