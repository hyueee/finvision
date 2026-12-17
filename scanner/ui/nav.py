"""Page registry so any page can send the user to another (st.switch_page needs the page object)."""
import streamlit as st

PAGES: dict = {}


def go(name: str) -> None:
    page = PAGES.get(name)
    if page is not None:
        st.switch_page(page)


def open_research(ticker: str) -> None:
    """Jump to Stock Analysis and generate a Professional Research report for ``ticker``."""
    from app.research.config import DEFAULT_MODE

    t = ticker.strip().upper()
    if not t:
        return
    st.session_state["sa_mode"] = "📑 Professional Research"
    st.session_state["rr_ticker"] = t
    st.session_state["_rr_ticker"] = t
    st.session_state["_rr_mode"] = DEFAULT_MODE
    st.session_state["_rr_run_trigger"] = True
    go("Stock Analysis")
