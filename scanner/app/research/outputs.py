import os
import pandas as pd
from datetime import date

BASE_DIR = os.path.join("data", "outputs", "research")
LATEST_DIR = os.path.join(BASE_DIR, "latest")


def save_outputs(
    ticker: str,
    markdown: str,
    txt: str,
    snapshot_data: dict,
    peers_df: pd.DataFrame = None,
) -> str:
    dated = os.path.join(BASE_DIR, date.today().strftime("%Y-%m-%d"), ticker.upper())
    os.makedirs(dated, exist_ok=True)
    os.makedirs(LATEST_DIR, exist_ok=True)

    # Dated copies
    with open(os.path.join(dated, "report.md"), "w", encoding="utf-8") as f:
        f.write(markdown)
    with open(os.path.join(dated, "report.txt"), "w", encoding="utf-8") as f:
        f.write(txt)
    pd.DataFrame([snapshot_data]).to_csv(os.path.join(dated, "snapshot.csv"), index=False)
    if peers_df is not None and not peers_df.empty:
        peers_df.to_csv(os.path.join(dated, "peers.csv"), index=False)

    # Latest copies
    t = ticker.upper()
    with open(os.path.join(LATEST_DIR, f"{t}_report.md"), "w", encoding="utf-8") as f:
        f.write(markdown)
    with open(os.path.join(LATEST_DIR, f"{t}_report.txt"), "w", encoding="utf-8") as f:
        f.write(txt)
    pd.DataFrame([snapshot_data]).to_csv(
        os.path.join(LATEST_DIR, f"{t}_snapshot.csv"), index=False
    )

    return dated


def load_latest_report(ticker: str) -> dict:
    t = ticker.upper()
    result = {}
    md_path = os.path.join(LATEST_DIR, f"{t}_report.md")
    txt_path = os.path.join(LATEST_DIR, f"{t}_report.txt")
    csv_path = os.path.join(LATEST_DIR, f"{t}_snapshot.csv")

    if os.path.exists(md_path):
        result["markdown"] = open(md_path, encoding="utf-8").read()
    if os.path.exists(txt_path):
        result["txt"] = open(txt_path, encoding="utf-8").read()
    if os.path.exists(csv_path):
        try:
            result["snapshot"] = pd.read_csv(csv_path).to_dict("records")[0]
        except Exception:
            pass

    return result
