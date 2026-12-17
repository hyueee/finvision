"""Headless daily scan + alert digest for FinVision.

Runs the selected scanners on your watchlist (or the default universe for
your market focus), saves results exactly like the dashboard does, checks
your price alerts, and sends a digest to every channel configured in .env.

Examples (from the repo root, with the virtualenv active):

    python scanner/daily_scan.py                         # swing scan + digest
    python scanner/daily_scan.py --scanners swing,longterm --top 15
    python scanner/daily_scan.py --tickers AAPL,MSFT,NVDA --no-send
    python scanner/daily_scan.py --alerts-only           # price alerts only (fast)

Exit code is 0 on success, 1 if every scanner failed or returned nothing.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime

SCANNER_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCANNER_DIR)
os.chdir(SCANNER_DIR)  # outputs use paths relative to scanner/

import pandas as pd  # noqa: E402

from app.shared.env import load_env  # noqa: E402
from app.shared.notify import configured_channels, notify  # noqa: E402
from app.shared.parallel import get_report  # noqa: E402
from app.shared.prefs import market_focus  # noqa: E402
from app.shared.price_alerts import check_price_alerts, format_fired  # noqa: E402
from app.shared.universe import get_universe  # noqa: E402

SCANNERS = {
    # name: (module with run_scan, outputs module, config module, label column, bucket column)
    "swing": ("app.swing.scanner", "app.swing.outputs", "app.swing.config", "symbol", "setup_bucket"),
    "longterm": ("app.longterm.scanner", "app.longterm.outputs", "app.longterm.config", "symbol", "investment_bucket"),
    "intraday": ("app.intraday.scanner", "app.intraday.outputs", "app.intraday.config", "symbol", "setup_bucket"),
}


def _load_watchlist() -> list[str]:
    path = os.path.join(SCANNER_DIR, "watchlist.txt")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [ln.strip().upper() for ln in fh if ln.strip() and not ln.startswith("#")]


def run_one(name: str, tickers: list[str] | None, mode: str | None, top: int) -> tuple[str, bool]:
    import importlib

    scan_path, out_path, cfg_path, label_col, bucket_col = SCANNERS[name]
    scan_mod, out_mod, cfg_mod = (importlib.import_module(p) for p in (scan_path, out_path, cfg_path))
    symbols = tickers or get_universe(name)  # Loadout universe (watchlist is one option)
    mode = mode or cfg_mod.DEFAULT_MODE

    previous = out_mod.load_latest()
    prev_top = set(previous[label_col].head(top)) if previous is not None and label_col in previous else set()

    t0 = time.time()
    df = scan_mod.run_scan(symbols, mode)
    report = get_report(df) or {}
    took = time.time() - t0
    header = f"{name.title()} · {len(symbols)} tickers · {took:.0f}s"
    if df is None or df.empty:
        failed = len(report.get("failed", {})) + len(report.get("empty", []))
        return f"{header}\n  no results ({failed} tickers returned no data)", False

    out_mod.save_outputs(df, mode)

    missing = len(report.get("empty", [])) + len(report.get("failed", {}))
    lines = [header + (f" · {missing} with no data" if missing else "")]
    for _, row in df.head(top).iterrows():
        sym = row.get(label_col, "?")
        star = "⭐" if prev_top and sym not in prev_top else "  "
        bucket = str(row.get(bucket_col, "")).replace("_", " ").title()
        price = row.get("latest_close", row.get("current_price"))
        price_txt = f" ${price:,.2f}" if isinstance(price, (int, float)) and pd.notna(price) else ""
        earn = row.get("days_to_earnings")
        earn_txt = f" ⚠ earnings {int(earn)}d" if isinstance(earn, (int, float)) and pd.notna(earn) and 0 <= earn <= 5 else ""
        lines.append(f"{star}{sym:<7} {row.get('total_score', 0):5.1f}  {bucket}{price_txt}{earn_txt}")
    if prev_top:
        lines.append("  ⭐ = new in the top list since the last run")
    return "\n".join(lines), True


def paper_section() -> str:
    from app.paper import engine, runner

    try:
        before = len((runner.load_account() or {}).get("log", []))
        acct, msgs = runner.run_live_step()
    except Exception as exc:
        return f"Paper account: failed — {type(exc).__name__}: {exc}"
    s = engine.stats(acct)
    bench = f" · SPY {s['benchmark_return_pct']:+.1f}%" if s["benchmark_return_pct"] is not None else ""
    lines = [f"🎮 Paper account ${s['equity']:,.0f} ({s['return_pct']:+.2f}%{bench}) · "
             f"{s['open_positions']} open · {s['trades']} closed"
             + (f" · win {s['win_rate_pct']:.0f}%" if s["win_rate_pct"] is not None else "")]
    for e in acct.get("log", [])[before:][-10:]:
        lines.append(f"  {'🟢' if e['action'] == 'BUY' else '🔴'} {e['symbol']}: {e['reason']}")
    lines += [f"  {m}" for m in msgs if "stale" in m or "Could not" in m or "No saved" in m]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scanners", default="swing", help="comma list: swing,longterm,intraday (default: swing)")
    parser.add_argument("--tickers", default="", help="comma list to override watchlist/universe")
    parser.add_argument("--mode", default=None, help="scan mode (default: each scanner's default)")
    parser.add_argument("--top", type=int, default=10, help="ideas per scanner in the digest (default 10)")
    parser.add_argument("--alerts-only", action="store_true", help="only check price alerts")
    parser.add_argument("--no-send", action="store_true", help="print the digest instead of sending it")
    parser.add_argument("--paper", action="store_true",
                        help="advance Claude's paper-trading account after the scans and add its P/L to the digest")
    args = parser.parse_args(argv)

    load_env()
    tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()] or None
    sections, any_ok = [], False

    if not args.alerts_only:
        for name in [s.strip().lower() for s in args.scanners.split(",") if s.strip()]:
            if name not in SCANNERS:
                print(f"Unknown scanner '{name}'. Choose from: {', '.join(SCANNERS)}", file=sys.stderr)
                return 2
            try:
                text, ok = run_one(name, tickers, args.mode, args.top)
            except Exception as exc:  # keep going so one scanner can't kill the digest
                text, ok = f"{name.title()}: failed — {type(exc).__name__}: {exc}", False
            sections.append(text)
            any_ok |= ok

    if args.paper and not args.alerts_only:
        sections.append(paper_section())

    fired = check_price_alerts()
    if fired:
        sections.insert(0, "Price alerts\n" + format_fired(fired))

    if args.alerts_only and not fired:
        print("No price alerts triggered.")
        return 0

    stamp = datetime.now().strftime("%a %d %b %Y %H:%M")
    digest = f"📊 FinVision daily · {stamp} · {market_focus()} focus\n\n" + "\n\n".join(sections)
    digest += "\n\nResearch use only — not financial advice."

    if args.no_send or not any(configured_channels().values()):
        if not args.no_send:
            print("(No alert channel configured in .env — printing instead.)\n")
        print(digest)
    else:
        for channel, (ok, detail) in notify(digest, subject=f"FinVision daily · {stamp}").items():
            print(f"{channel}: {'ok' if ok else 'FAILED'} ({detail})")

    return 0 if (any_ok or args.alerts_only) else 1


if __name__ == "__main__":
    sys.exit(main())
