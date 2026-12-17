"""Gacha layer: turn scanner scores into hero-card rarities, daily summons and a card album.

Rarity is purely a presentation of FinVision's 0-100 scores:
  SSR ★★★★★  score >= 85   (rare, gold)
  SR  ★★★★   75-84         (purple)
  R   ★★★    65-74         (blue)
  N   ★★     50-64         (green)
  C   ★      < 50          (grey)
"""
from __future__ import annotations

import json
import math
import os
import random
from datetime import date

COLLECTION_PATH = os.path.join("data", "collection.json")

RARITIES = [  # (code, min score, stars, colour, summon weight)
    ("SSR", 85, 5, "#f6cf6a", 3),
    ("SR", 75, 4, "#c084fc", 12),
    ("R", 65, 3, "#60a5fa", 30),
    ("N", 50, 2, "#4ade80", 35),
    ("C", -1, 1, "#94a3b8", 20),
]

# Setup buckets become RPG classes, so cards read like heroes.
CLASSES = {  # checked in order; first substring match wins
    "BREAKOUT": "Vanguard", "MOMENTUM": "Berserker", "PULLBACK": "Ranger",
    "TREND_CONTINUATION": "Paladin", "REVERSAL": "Rogue", "EVENT": "Oracle",
    "UNUSUAL_VOLUME": "Scout", "GAP": "Lancer", "COMPOUNDER": "Sage", "QUALITY": "Sage",
    "GROWTH_AT_REASONABLE": "Summoner", "GROWTH": "Summoner", "OVERVALUED": "Cursed Knight",
    "TURNAROUND": "Phoenix", "DIVIDEND": "Cleric", "INCOME": "Cleric", "VALUE": "Merchant",
}


def rarity(score) -> dict:
    try:
        s = float(score)
    except (TypeError, ValueError):
        s = 0.0
    if math.isnan(s):
        s = 0.0
    for code, floor, stars, colour, _ in RARITIES:
        if s >= floor:
            return {"code": code, "stars": stars, "colour": colour}
    return {"code": "C", "stars": 1, "colour": "#94a3b8"}


def hero_class(setup) -> str:
    key = str(setup or "").upper()
    for k, v in CLASSES.items():
        if k in key:
            return v
    return "Adventurer"


def card(symbol: str, score, setup=None, scanner: str = "", price=None, extra: dict | None = None) -> dict:
    r = rarity(score)
    try:
        sc = round(float(score), 1)
    except (TypeError, ValueError):
        sc = None
    out = {"symbol": symbol, "score": sc, "rarity": r["code"], "stars": r["stars"], "colour": r["colour"],
           "class": hero_class(setup), "setup": str(setup or "").replace("_", " ").title(),
           "scanner": scanner, "price": price}
    if extra:
        out.update(extra)
    return out


# ── album ───────────────────────────────────────────────────────────────────

def load_collection(path: str | None = None) -> dict:
    try:
        with open(path or COLLECTION_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {"cards": {}, "last_free": None, "pulls": 0}


def save_collection(col: dict, path: str | None = None) -> None:
    path = path or COLLECTION_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(col, fh, indent=1)
    os.replace(tmp, path)


def summon(pool: list[dict], col: dict, today: str | None = None, rng: random.Random | None = None) -> dict:
    """Pull one card from ``pool`` (cards from the latest scans), weighted by rarity.

    The first pull each day is free and counts for XP; later pulls still work but
    are marked ``free: False``. Raises ValueError when the pool is empty.
    """
    if not pool:
        raise ValueError("No cards to summon yet. Run a scan first (Missions) to fill the summon pool.")
    today = today or date.today().isoformat()
    rng = rng or random.Random()
    weights = {code: w for code, _, _, _, w in RARITIES}
    by_rarity: dict[str, list[dict]] = {}
    for c in pool:
        by_rarity.setdefault(c["rarity"], []).append(c)
    codes = [c for c in by_rarity]
    pick_code = rng.choices(codes, weights=[weights.get(c, 1) for c in codes])[0]
    got = dict(rng.choice(by_rarity[pick_code]))
    free = col.get("last_free") != today
    if free:
        col["last_free"] = today
    col["pulls"] = col.get("pulls", 0) + 1
    prev = col["cards"].get(got["symbol"])
    got["new"] = prev is None
    if prev is None or (got.get("score") or 0) > (prev.get("score") or 0):
        col["cards"][got["symbol"]] = {**got, "first_seen": (prev or {}).get("first_seen", today)}
    got["free"] = free
    return got
