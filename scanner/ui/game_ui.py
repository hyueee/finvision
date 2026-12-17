"""Streamlit side of the game layer: sidebar player card, celebrations, Achievements page."""
from __future__ import annotations

import streamlit as st

from app.shared import game


def track(action: str, **ctx) -> None:
    """Record an action and celebrate whatever it unlocked. Never breaks the page."""
    try:
        events = game.award(action, **ctx)
    except Exception:
        return
    celebrate(events)


def celebrate(events: list[dict]) -> None:
    big = False
    for e in events:
        if e["kind"] == "xp" and e.get("amount", 0) <= 10 and "check-in" not in e["text"]:
            continue  # tiny XP: shown in the sidebar bar, no toast spam
        icon = {"xp": "✨", "quest": "🎯", "achievement": "🏆", "level_up": "⬆️"}.get(e["kind"], "✨")
        st.toast(e["text"], icon=icon)
        big |= e["kind"] in ("achievement", "level_up")
    if big:
        st.balloons()


def daily_checkin() -> None:
    if not st.session_state.get("_game_checked_in"):
        st.session_state["_game_checked_in"] = True
        track("daily_login")


def player_card() -> None:
    p = game.load_player()
    info = game.level_info(p["xp"])
    st.markdown(
        f"<div class='fv-player'><div class='fv-lvl'>LV {info['level']}</div>"
        f"<div><div class='fv-title'>{info['title']}</div>"
        f"<div class='fv-sub'>{p['xp']:,} XP · 🔥 {p.get('streak', 0)}-day streak</div></div></div>",
        unsafe_allow_html=True,
    )
    nxt = f"{info['next_at'] - p['xp']:,} XP to level {info['level'] + 1}" if info["next_at"] else "Max level"
    st.progress(min(max(info["progress"], 0.0), 1.0), text=nxt)
    today = p["today"] if p["today"].get("date") else {"quests_done": []}
    with st.expander("🎯 Today's quests", expanded=False):
        from datetime import date
        for q in game.daily_quests(date.today().isoformat()):
            done = q in today.get("quests_done", [])
            st.markdown(f"{'✅' if done else '⬜'} {game.QUEST_POOL[q]}")
        st.caption(f"+{game.QUEST_BONUS} XP each · +{game.ALL_QUESTS_BONUS} XP for all three")


def achievements_page() -> None:
    from datetime import date

    p = game.load_player()
    info = game.level_info(p["xp"])
    st.subheader("🏆 Your progress")
    c = st.columns(4)
    c[0].metric("Level", f"{info['level']} · {info['title']}")
    c[1].metric("Total XP", f"{p['xp']:,}")
    c[2].metric("Streak", f"🔥 {p.get('streak', 0)} days", f"best {p.get('best_streak', 0)}", delta_color="off")
    c[3].metric("Badges", f"{len(p['achievements'])} / {len(game.ACHIEVEMENTS)}")
    nxt = f"{info['next_at'] - p['xp']:,} XP to level {info['level'] + 1}" if info["next_at"] else "Max level reached"
    st.progress(min(max(info["progress"], 0.0), 1.0), text=nxt)

    st.markdown("#### 🎯 Today's quests")
    qcols = st.columns(3)
    done = p["today"].get("quests_done", []) if p["today"].get("date") == date.today().isoformat() else []
    for col, q in zip(qcols, game.daily_quests(date.today().isoformat())):
        ok = q in done
        col.markdown(
            f"<div class='fv-card {'fv-done' if ok else ''}'><div style='font-size:28px'>{'✅' if ok else '🎯'}</div>"
            f"<div><b>{game.QUEST_POOL[q]}</b></div><div class='fv-sub'>+{game.QUEST_BONUS} XP</div></div>",
            unsafe_allow_html=True)

    st.markdown("#### 🏅 Badges")
    items = list(game.ACHIEVEMENTS.items())
    for row in range(0, len(items), 4):
        cols = st.columns(4)
        for col, (key, (icon, name, desc)) in zip(cols, items[row:row + 4]):
            got = p["achievements"].get(key)
            col.markdown(
                f"<div class='fv-card {'fv-done' if got else 'fv-locked'}'><div style='font-size:34px'>{icon if got else '🔒'}</div>"
                f"<div><b>{name}</b></div><div class='fv-sub'>{desc}</div>"
                f"<div class='fv-sub'>{'Unlocked ' + got if got else ''}</div></div>",
                unsafe_allow_html=True)

    st.markdown("#### How to earn XP")
    rows = [f"- **{game.QUEST_POOL.get(k, k.replace('_', ' ').capitalize())}** · +{v} XP" +
            (f" (up to {game.DAILY_CAP[k]}× a day)" if game.DAILY_CAP.get(k, 1) > 1 else " (once a day)")
            for k, v in game.XP.items() if k != "daily_login"]
    st.markdown(f"- **Open FinVision** · +{game.XP['daily_login']} XP a day, keeps your streak\n" + "\n".join(rows))
