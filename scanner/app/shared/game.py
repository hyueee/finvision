"""FinVision game layer: XP, levels, daily streak, daily quests and achievements.

Pure logic over a small JSON file (scanner/data/player.json) so it survives
restarts and can be unit-tested without Streamlit. The UI calls ``award()``
when the player does something and shows whatever ``award()`` returns
(XP gained, quests completed, achievements unlocked, level-ups).
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import date, timedelta

PLAYER_PATH = os.path.join("data", "player.json")

# XP per action. Each action pays out at most DAILY_CAP times per day so the
# score reflects regular use, not button mashing.
XP = {
    "daily_login": 10, "scan": 25, "research": 15, "paper_step": 20, "replay": 30,
    "trade": 10, "ai_summary": 5, "ai_brief": 5, "earnings": 5, "news": 5, "summon": 10,
}
DAILY_CAP = {"scan": 4, "research": 5, "trade": 10, "replay": 3, "paper_step": 1, "ai_summary": 5,
             "ai_brief": 1, "earnings": 1, "news": 1, "summon": 1}
QUEST_BONUS = 25
ALL_QUESTS_BONUS = 50

QUEST_POOL = {
    "scan": "Complete a mission (run a scanner)",
    "research": "Consult the Oracle about a stock",
    "paper_step": "Give Claude's bot its daily turn",
    "replay": "Run a time-trial replay",
    "trade": "Make a trade in the Arena",
    "summon": "Do your daily summon",
}

LEVELS = [  # (cumulative XP needed, title)
    (0, "Rookie"), (100, "Chart Reader"), (300, "Swing Scout"), (600, "Trend Rider"),
    (1000, "Risk Manager"), (1600, "Portfolio Pro"), (2500, "Market Strategist"),
    (4000, "Market Wizard"), (6000, "Legend"),
]

ACHIEVEMENTS = {
    "first_scan": ("🔭", "First Scan", "Run your first scan"),
    "analyst": ("🔬", "Analyst", "Research 10 stocks"),
    "first_trade": ("🎟️", "First Trade", "Make your first paper trade"),
    "first_win": ("💰", "In the Green", "Close a paper trade at a profit"),
    "five_wins": ("🏅", "Hot Hand", "Close 5 winning paper trades"),
    "beat_spy": ("📈", "Beat the Market", "Your paper account beats the S&P 500 (5+ days)"),
    "beat_claude": ("🤖", "Beat Claude", "Your paper account beats Claude's bot"),
    "replay_3": ("⏪", "Time Traveller", "Run 3 replays"),
    "streak_3": ("🔥", "On Fire", "Use FinVision 3 days in a row"),
    "streak_7": ("🌋", "Unstoppable", "7-day streak"),
    "quests_all": ("✅", "Quest Master", "Finish all 3 daily quests in one day"),
    "level_5": ("👑", "Risk Manager", "Reach level 5"),
    "lucky_star": ("🌟", "Lucky Star", "Summon an SSR card"),
    "collector": ("📚", "Collector", "Collect 20 different cards"),
}


# ── persistence ─────────────────────────────────────────────────────────────

def new_player() -> dict:
    return {"xp": 0, "streak": 0, "best_streak": 0, "last_day": None, "achievements": {},
            "counts": {}, "today": {"date": None, "actions": {}, "quests_done": [], "all_bonus": False}}


def load_player(path: str | None = None) -> dict:
    try:
        with open(path or PLAYER_PATH, encoding="utf-8") as fh:
            data = json.load(fh)
        base = new_player()
        base.update(data)
        return base
    except (OSError, ValueError):
        return new_player()


def save_player(player: dict, path: str | None = None) -> None:
    path = path or PLAYER_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(player, fh, indent=1)
    os.replace(tmp, path)


# ── levels and quests ───────────────────────────────────────────────────────

def level_info(xp: int) -> dict:
    idx = max(i for i, (need, _) in enumerate(LEVELS) if xp >= need)
    need, title = LEVELS[idx]
    nxt = LEVELS[idx + 1][0] if idx + 1 < len(LEVELS) else None
    span = (nxt - need) if nxt else 1
    return {"level": idx + 1, "title": title, "xp": xp, "level_start": need, "next_at": nxt,
            "progress": 1.0 if nxt is None else (xp - need) / span}


def daily_quests(day: str) -> list[str]:
    """Three quests per day, the same for everyone on that date, rotating through the pool."""
    keys = sorted(QUEST_POOL)
    seed = int(hashlib.sha256(day.encode()).hexdigest(), 16)
    picks = []
    while len(picks) < 3:
        k = keys[seed % len(keys)]
        if k not in picks:
            picks.append(k)
        seed //= 7
        if seed == 0:
            seed = int(hashlib.sha256((day + str(len(picks))).encode()).hexdigest(), 16)
    return picks


def _roll_day(player: dict, today: str) -> list[dict]:
    """Start a new day: update the streak and pay the daily login XP."""
    events = []
    if player["today"].get("date") == today:
        return events
    last = player.get("last_day")
    yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    player["streak"] = player["streak"] + 1 if last == yesterday else 1
    player["best_streak"] = max(player.get("best_streak", 0), player["streak"])
    player["last_day"] = today
    player["today"] = {"date": today, "actions": {}, "quests_done": [], "all_bonus": False}
    player["xp"] += XP["daily_login"]
    events.append({"kind": "xp", "amount": XP["daily_login"],
                   "text": f"Daily check-in · {player['streak']}-day streak 🔥"})
    for days, ach in ((3, "streak_3"), (7, "streak_7")):
        if player["streak"] >= days:
            events += _unlock(player, ach, today)
    return events


def _unlock(player: dict, ach: str, today: str) -> list[dict]:
    if ach in player["achievements"] or ach not in ACHIEVEMENTS:
        return []
    player["achievements"][ach] = today
    icon, name, desc = ACHIEVEMENTS[ach]
    return [{"kind": "achievement", "id": ach, "text": f"{icon} Achievement unlocked: {name}", "desc": desc}]


# ── public API ──────────────────────────────────────────────────────────────

def award(action: str, player: dict | None = None, today: str | None = None,
          save: bool = True, path: str | None = None, **ctx) -> list[dict]:
    """Record an action. Returns events: xp, quest, achievement, level_up.

    ctx can carry facts for achievements, e.g. wins=3, beat_spy=True, beat_claude=True.
    """
    own = player is None
    player = player if player is not None else load_player(path)
    today = today or date.today().isoformat()
    level_before = level_info(player["xp"])["level"]
    events = _roll_day(player, today)

    if action != "daily_login":
        done_today = player["today"]["actions"].get(action, 0)
        player["today"]["actions"][action] = done_today + 1
        player["counts"][action] = player["counts"].get(action, 0) + 1
        if action in XP and done_today < DAILY_CAP.get(action, 1):
            player["xp"] += XP[action]
            events.append({"kind": "xp", "amount": XP[action], "text": f"+{XP[action]} XP"})

        quests = daily_quests(today)
        if action in quests and action not in player["today"]["quests_done"]:
            player["today"]["quests_done"].append(action)
            player["xp"] += QUEST_BONUS
            events.append({"kind": "quest", "amount": QUEST_BONUS, "text": f"Quest complete: {QUEST_POOL[action]} (+{QUEST_BONUS} XP)"})
            if len(player["today"]["quests_done"]) == 3 and not player["today"]["all_bonus"]:
                player["today"]["all_bonus"] = True
                player["xp"] += ALL_QUESTS_BONUS
                events.append({"kind": "quest", "amount": ALL_QUESTS_BONUS, "text": f"All daily quests done! (+{ALL_QUESTS_BONUS} XP)"})
                events += _unlock(player, "quests_all", today)

        counts = player["counts"]
        if action == "scan":
            events += _unlock(player, "first_scan", today)
        if action == "research" and counts.get("research", 0) >= 10:
            events += _unlock(player, "analyst", today)
        if action == "trade":
            events += _unlock(player, "first_trade", today)
        if action == "replay" and counts.get("replay", 0) >= 3:
            events += _unlock(player, "replay_3", today)

    wins = ctx.get("wins") or 0
    if wins >= 1:
        events += _unlock(player, "first_win", today)
    if wins >= 5:
        events += _unlock(player, "five_wins", today)
    if ctx.get("beat_spy"):
        events += _unlock(player, "beat_spy", today)
    if ctx.get("ssr"):
        events += _unlock(player, "lucky_star", today)
    if (ctx.get("collection_size") or 0) >= 20:
        events += _unlock(player, "collector", today)
    if ctx.get("beat_claude"):
        events += _unlock(player, "beat_claude", today)

    lvl = level_info(player["xp"])
    if lvl["level"] > level_before:
        events.append({"kind": "level_up", "text": f"Level up! You're now level {lvl['level']} · {lvl['title']}"})
    if lvl["level"] >= 5:
        events += _unlock(player, "level_5", today)

    if own and save:
        save_player(player, path)
    return events
