"""AI summary cards (Stock Analysis verdict and the Today page)."""
from __future__ import annotations

import streamlit as st

STANCE_STYLE = {
    "constructive": ("🟢", "#16a34a"), "risk-on": ("🟢", "#16a34a"),
    "neutral": ("🟡", "#f59e0b"), "mixed": ("🟡", "#f59e0b"),
    "cautious": ("🔴", "#dc2626"), "risk-off": ("🔴", "#dc2626"),
}


def _header(headline: str, stance: str, provider: str):
    icon, color = STANCE_STYLE.get(str(stance).lower(), ("⚪", "#64748b"))
    st.markdown(
        f"<div style='border-left:5px solid {color};padding:8px 14px;margin:4px 0 10px 0;"
        f"background:rgba(100,116,139,0.06);border-radius:6px'>"
        f"<div style='font-size:12px;color:#64748b'>🤖 AI summary · {provider}</div>"
        f"<div style='font-size:20px;font-weight:600'>{icon} {headline}</div>"
        f"<div style='font-size:13px;color:{color};font-weight:600'>{str(stance).upper()}</div></div>",
        unsafe_allow_html=True,
    )


def _bullets(title: str, items, empty="—"):
    st.markdown(f"**{title}**")
    items = [i for i in (items or []) if i]
    st.markdown("\n".join(f"- {i}" for i in items) if items else empty)


def _setup_hint():
    st.caption("🤖 AI summaries are off. Add `ANTHROPIC_API_KEY` or `GEMINI_API_KEY` to `.env` and restart to enable.")


def stock_ai_card(raw: dict, scores, confidence: dict, key: str):
    from app.shared import ai

    if ai.provider() is None:
        _setup_hint()
        return
    state_key = f"_ai_stock_{key}"
    if st.session_state.get(state_key) is None:
        if not st.button("🤖 Generate AI summary", key=f"btn_{state_key}"):
            st.caption(f"Uses {ai.model_name()} on the numbers above. Results are cached for an hour.")
            return
        with st.spinner("Writing summary..."):
            try:
                st.session_state[state_key] = ai.summarize_stock(ai.stock_facts(raw, scores, confidence))
                from ui.game_ui import track
                track("ai_summary")
            except ai.AIError as exc:
                st.error(f"AI summary failed: {exc}")
                return
    out = st.session_state[state_key]
    _header(out.get("headline", "Summary"), out.get("stance", "neutral"), out.get("_provider", ""))
    st.write(out.get("summary", ""))
    c1, c2, c3 = st.columns(3)
    with c1:
        _bullets("✅ Supporting evidence", out.get("bull_points"))
    with c2:
        _bullets("⚠️ Against / risks", out.get("bear_points"))
    with c3:
        _bullets("👀 What to watch", out.get("watch"))
    st.caption("AI-written from FinVision's data; can be wrong. Not financial advice.")


def market_ai_card(facts: dict, key: str = "today"):
    from app.shared import ai

    if ai.provider() is None:
        _setup_hint()
        return
    state_key = f"_ai_market_{key}"
    if st.session_state.get(state_key) is None:
        if not st.button("🤖 AI market brief", key=f"btn_{state_key}"):
            return
        with st.spinner("Writing brief..."):
            try:
                st.session_state[state_key] = ai.summarize_market(facts)
                from ui.game_ui import track
                track("ai_brief")
            except ai.AIError as exc:
                st.error(f"AI brief failed: {exc}")
                return
    out = st.session_state[state_key]
    _header(out.get("headline", "Market brief"), out.get("tone", "mixed"), out.get("_provider", ""))
    st.write(out.get("summary", ""))
    c1, c2 = st.columns(2)
    with c1:
        _bullets("Themes", out.get("themes"))
    with c2:
        _bullets("Risks", out.get("risks"))
