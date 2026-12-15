"""
outputs.py — File I/O for scanner and analyzer outputs.

Saves CSV, Markdown, and text reports to dated directories.
Also maintains a 'latest' copy for quick access.
"""
import os
import shutil
from .config import BASE_DIR, LATEST_DIR
from .utils import today_str

try:
    import pandas as pd
except ImportError:
    pd = None


# ---------------------------------------------------------------------------
# Directory helpers
# ---------------------------------------------------------------------------

def _ensure_dir(path: str) -> str:
    """Create directory (and parents) if it does not exist. Returns path."""
    os.makedirs(path, exist_ok=True)
    return path


def _dated_dir() -> str:
    """Return a dated output directory path, creating it if needed."""
    dated = os.path.join(BASE_DIR, today_str())
    return _ensure_dir(dated)


def _copy_to_latest(src_path: str, filename: str) -> None:
    """Copy a file to the latest directory."""
    try:
        _ensure_dir(LATEST_DIR)
        dst = os.path.join(LATEST_DIR, filename)
        shutil.copy2(src_path, dst)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Scanner outputs
# ---------------------------------------------------------------------------

def save_scanner_outputs(df: "pd.DataFrame") -> str:
    """
    Save scanner results to a dated directory.

    Files saved:
    - options_candidates.csv          — all candidates including avoided
    - options_candidates_ranked.csv   — scored candidates only (not skipped/avoided)
    - avoid_low_liquidity.csv         — explicitly avoided tickers
    - options_scanner_report.md       — markdown summary report

    Returns the dated output directory path.
    """
    from .report_builder import build_scanner_report

    dated_path = _dated_dir()

    if pd is None or df is None:
        return dated_path

    try:
        # All candidates
        all_path = os.path.join(dated_path, "options_candidates.csv")
        df.to_csv(all_path, index=False)
        _copy_to_latest(all_path, "options_candidates.csv")

        # Ranked (exclude skipped)
        if "skipped" in df.columns:
            ranked_df = df[~df["skipped"].astype(bool)].copy()
        else:
            ranked_df = df.copy()

        ranked_path = os.path.join(dated_path, "options_candidates_ranked.csv")
        ranked_df.to_csv(ranked_path, index=False)
        _copy_to_latest(ranked_path, "options_candidates_ranked.csv")

        # Avoid list
        if "category" in df.columns:
            avoid_df = df[df["category"] == "AVOID_LOW_LIQUIDITY"].copy()
        else:
            avoid_df = pd.DataFrame()
        avoid_path = os.path.join(dated_path, "avoid_low_liquidity.csv")
        avoid_df.to_csv(avoid_path, index=False)
        _copy_to_latest(avoid_path, "avoid_low_liquidity.csv")

        # Markdown report
        try:
            report_md = build_scanner_report(df)
        except Exception as e:
            report_md = f"# Options Scanner Report\n\nReport generation error: {e}\n"

        report_path = os.path.join(dated_path, "options_scanner_report.md")
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report_md)
        _copy_to_latest(report_path, "options_scanner_report.md")

        from app.validation.point_in_time import capture_snapshot_best_effort
        capture_snapshot_best_effort(df, "options_workstation_scan")

    except Exception:
        pass

    return dated_path


# ---------------------------------------------------------------------------
# Analyzer outputs
# ---------------------------------------------------------------------------

def save_analyzer_outputs(
    ticker: str,
    analysis: dict,
    chain_df: "pd.DataFrame",
    ranked_strategies: list,
) -> str:
    """
    Save single-stock analysis outputs to a dated directory.

    Files saved:
    - <TICKER>_options_analysis.md
    - <TICKER>_options_analysis.txt
    - <TICKER>_option_chain_snapshot.csv
    - <TICKER>_strategy_ranking.csv

    Returns the dated output directory path.
    """
    from .report_builder import build_analyzer_report, build_txt_report

    dated_path = _dated_dir()
    t = ticker.upper()

    try:
        # Markdown report
        try:
            md = build_analyzer_report(t, analysis)
        except Exception as e:
            md = f"# {t} Options Analysis\n\nReport generation error: {e}\n"

        md_path = os.path.join(dated_path, f"{t}_options_analysis.md")
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md)
        _copy_to_latest(md_path, f"{t}_options_analysis.md")

        # Plain text report
        txt = build_txt_report(md)
        txt_path = os.path.join(dated_path, f"{t}_options_analysis.txt")
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(txt)
        _copy_to_latest(txt_path, f"{t}_options_analysis.txt")

        # Option chain snapshot
        if pd is not None and chain_df is not None and not chain_df.empty:
            chain_path = os.path.join(dated_path, f"{t}_option_chain_snapshot.csv")
            chain_df.to_csv(chain_path, index=False)
            _copy_to_latest(chain_path, f"{t}_option_chain_snapshot.csv")
            from app.validation.point_in_time import capture_snapshot_best_effort
            capture_snapshot_best_effort(
                chain_df, "option_chain", {"symbol": t, "ephemeral_chain": True}
            )

        # Strategy ranking
        if ranked_strategies and pd is not None:
            strat_df = pd.DataFrame(ranked_strategies)
            strat_path = os.path.join(dated_path, f"{t}_strategy_ranking.csv")
            strat_df.to_csv(strat_path, index=False)
            _copy_to_latest(strat_path, f"{t}_strategy_ranking.csv")

    except Exception:
        pass

    return dated_path


# ---------------------------------------------------------------------------
# Load functions
# ---------------------------------------------------------------------------

def load_latest_scanner() -> "pd.DataFrame":
    """
    Load the latest ranked scanner output from the latest directory.

    Returns an empty DataFrame if the file is not found or unreadable.
    """
    if pd is None:
        return None

    path = os.path.join(LATEST_DIR, "options_candidates_ranked.csv")
    try:
        if os.path.exists(path):
            return pd.read_csv(path)
    except Exception:
        pass
    return pd.DataFrame()


def load_latest_analysis(ticker: str) -> dict:
    """
    Load the latest markdown and text analysis for a ticker from the latest directory.

    Returns a dict with keys 'md' and 'txt'. Values are empty strings if not found.
    """
    t = ticker.upper()
    result = {"md": "", "txt": ""}

    md_path = os.path.join(LATEST_DIR, f"{t}_options_analysis.md")
    txt_path = os.path.join(LATEST_DIR, f"{t}_options_analysis.txt")

    try:
        if os.path.exists(md_path):
            with open(md_path, "r", encoding="utf-8") as f:
                result["md"] = f.read()
    except Exception:
        pass

    try:
        if os.path.exists(txt_path):
            with open(txt_path, "r", encoding="utf-8") as f:
                result["txt"] = f.read()
    except Exception:
        pass

    return result
