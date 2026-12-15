from __future__ import annotations
import os
import pandas as pd
from datetime import date

BASE_DIR = os.path.join("data", "outputs", "coach")
LATEST_DIR = os.path.join(BASE_DIR, "latest")


def save_outputs(
    ticker: str,
    markdown: str,
    txt: str,
    snapshot: dict,
    peers_df: pd.DataFrame = None,
) -> str:
    dated = os.path.join(BASE_DIR, date.today().strftime("%Y-%m-%d"), ticker.upper())
    os.makedirs(dated, exist_ok=True)
    os.makedirs(LATEST_DIR, exist_ok=True)

    with open(os.path.join(dated, "report.md"),  "w", encoding="utf-8") as f: f.write(markdown)
    with open(os.path.join(dated, "report.txt"), "w", encoding="utf-8") as f: f.write(txt)

    flat = {k: v for k, v in snapshot.items() if not isinstance(v, (list, dict))}
    pd.DataFrame([flat]).to_csv(os.path.join(dated, "snapshot.csv"), index=False)

    if peers_df is not None and not peers_df.empty:
        peers_df.to_csv(os.path.join(dated, "peers.csv"), index=False)

    t = ticker.upper()
    with open(os.path.join(LATEST_DIR, f"{t}_report.md"),  "w", encoding="utf-8") as f: f.write(markdown)
    with open(os.path.join(LATEST_DIR, f"{t}_report.txt"), "w", encoding="utf-8") as f: f.write(txt)
    pd.DataFrame([flat]).to_csv(os.path.join(LATEST_DIR, f"{t}_snapshot.csv"), index=False)

    return dated


def load_latest(ticker: str) -> dict:
    t = ticker.upper()
    result = {}
    for key, fname in [("markdown", f"{t}_report.md"), ("txt", f"{t}_report.txt")]:
        path = os.path.join(LATEST_DIR, fname)
        if os.path.exists(path):
            result[key] = open(path, encoding="utf-8").read()
    csv_path = os.path.join(LATEST_DIR, f"{t}_snapshot.csv")
    if os.path.exists(csv_path):
        try:
            result["snapshot"] = pd.read_csv(csv_path).to_dict("records")[0]
        except Exception:
            pass
    return result
