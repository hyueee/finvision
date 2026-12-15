import os
from app.shared.universe import get_universe


def load_watchlist(path: str = "watchlist.txt") -> list:
    if os.path.exists(path):
        symbols = [
            line.strip().upper()
            for line in open(path)
            if line.strip() and not line.startswith("#")
        ]
        if symbols:
            return symbols
    return []


def get_scan_list(watchlist_path: str = "watchlist.txt") -> tuple:
    """Returns (symbols, source_label)."""
    wl = load_watchlist(watchlist_path)
    if wl:
        return wl, "watchlist"
    universe = get_universe("intraday")
    return universe, "market_universe"
