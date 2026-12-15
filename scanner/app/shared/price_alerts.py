"""Evaluate the price alerts set in Settings (stored in scanner/alerts.json).

Each alert fires at most once per day: the date it fired is written back as
``last_triggered`` so a scheduled run every 30 minutes doesn't spam you.
"""
from __future__ import annotations

import json
import os
from datetime import date

ALERTS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "alerts.json")


def load_alerts(path: str = ALERTS_FILE) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save_alerts(alerts: dict, path: str = ALERTS_FILE) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(alerts, fh, indent=2)


def is_hit(price: float, level: float, condition: str) -> bool:
    return price >= level if condition == "above" else price <= level


def check_price_alerts(price_fn=None, path: str = ALERTS_FILE, today: str | None = None) -> list[dict]:
    """Return alerts that fire now and mark them as triggered for today.

    ``price_fn(symbol) -> float | None`` defaults to the latest daily close.
    """
    if price_fn is None:
        from app.shared.data_sources import get_daily_history

        def price_fn(sym):
            hist = get_daily_history(sym, period="5d")
            return None if hist is None or hist.empty else float(hist["Close"].iloc[-1])

    today = today or date.today().isoformat()
    alerts = load_alerts(path)
    fired = []
    for sym, cfg in alerts.items():
        if cfg.get("last_triggered") == today:
            continue
        try:
            price = price_fn(sym)
        except Exception:
            price = None
        if price is None:
            continue
        level, cond = float(cfg.get("price", 0)), cfg.get("condition", "above")
        if is_hit(price, level, cond):
            cfg["last_triggered"] = today
            fired.append({"symbol": sym, "price": price, "level": level, "condition": cond})
    if fired:
        save_alerts(alerts, path)
    return fired


def format_fired(fired: list[dict]) -> str:
    return "\n".join(
        f"🔔 {a['symbol']} is {a['condition']} ${a['level']:,.2f} (now ${a['price']:,.2f})" for a in fired
    )
