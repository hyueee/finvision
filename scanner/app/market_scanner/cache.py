import os
import json
import pandas as pd
from datetime import date
from app.market_scanner.config import CACHE_DIR


def cache_path(ticker: str) -> str:
    return os.path.join(CACHE_DIR, f"{ticker.replace('.', '_')}.json")


def save_ticker_cache(ticker: str, data: dict):
    os.makedirs(CACHE_DIR, exist_ok=True)
    data["_cached_date"] = str(date.today())
    serialisable = {
        k: v
        for k, v in data.items()
        if isinstance(v, (str, int, float, bool, type(None)))
    }
    with open(cache_path(ticker), "w") as f:
        json.dump(serialisable, f)


def load_ticker_cache(ticker: str) -> dict:
    p = cache_path(ticker)
    if not os.path.exists(p):
        return {}
    try:
        with open(p) as f:
            d = json.load(f)
        if d.get("_cached_date") == str(date.today()):
            return d
    except Exception:
        pass
    return {}


def is_cached_today(ticker: str) -> bool:
    return bool(load_ticker_cache(ticker))
