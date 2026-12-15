"""User preferences persisted to scanner/settings.json (gitignored).

market_focus: "US" (default), "MY" or "ALL". Controls the default scan
universe and whether the Malaysia-only tabs are shown.
Override for one run with the FINVISION_MARKET env var.
"""
from __future__ import annotations

import json
import os

_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "settings.json")
MARKETS = ("US", "MY", "ALL")
DEFAULTS = {"market_focus": "US"}


def load_prefs() -> dict:
    prefs = dict(DEFAULTS)
    try:
        with open(_PATH, encoding="utf-8") as fh:
            prefs.update(json.load(fh))
    except (OSError, ValueError):
        pass
    return prefs


def save_prefs(**updates) -> dict:
    prefs = load_prefs()
    prefs.update(updates)
    with open(_PATH, "w", encoding="utf-8") as fh:
        json.dump(prefs, fh, indent=2)
    return prefs


def market_focus() -> str:
    env = os.environ.get("FINVISION_MARKET", "").upper()
    if env in MARKETS:
        return env
    focus = str(load_prefs().get("market_focus", "US")).upper()
    return focus if focus in MARKETS else "US"


def is_malaysia(symbol: str) -> bool:
    return str(symbol).upper().endswith(".KL")


def in_focus(symbol: str, focus: str | None = None) -> bool:
    focus = focus or market_focus()
    if focus == "ALL":
        return True
    return is_malaysia(symbol) == (focus == "MY")
