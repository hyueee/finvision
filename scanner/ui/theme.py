"""App-wide CSS: cards, game widgets and phone-friendly spacing. Works in light and dark themes."""
import streamlit as st

CSS = """
<style>
:root { --fv-accent: #7c3aed; --fv-up: #16a34a; --fv-down: #dc2626; }
.block-container { padding-top: 1.6rem; max-width: 1400px; }
.signal-A { color: #16a34a; font-weight: 700; } .signal-B { color: #2563eb; font-weight: 700; }
.signal-C { color: #d97706; font-weight: 700; } .signal-D { color: #dc2626; font-weight: 700; }
.fv-card { border: 1px solid rgba(128,128,128,.25); border-radius: 14px; padding: 14px 16px; margin-bottom: 10px;
           background: rgba(124,58,237,.05); text-align: center; height: 100%; }
.fv-card.fv-done { border-color: rgba(22,163,74,.55); background: rgba(22,163,74,.08); }
.fv-card.fv-locked { opacity: .55; }
.fv-sub { font-size: .82rem; opacity: .72; }
.fv-big { font-size: 1.6rem; font-weight: 700; } .fv-up { color: var(--fv-up); } .fv-down { color: var(--fv-down); }
.fv-player { display: flex; gap: 12px; align-items: center; margin: 4px 0 6px 0; }
.fv-lvl { background: var(--fv-accent); color: #fff; font-weight: 800; border-radius: 12px; padding: 8px 10px;
          font-size: .85rem; min-width: 54px; text-align: center; }
.fv-title { font-weight: 700; } 
.fv-hero { border-radius: 18px; padding: 22px 24px; margin-bottom: 14px; color: #fff;
           background: linear-gradient(135deg, #7c3aed 0%, #2563eb 100%); }
.fv-hero h2 { margin: 0 0 4px 0; color: #fff; } .fv-hero p { margin: 0; opacity: .9; }
.fv-step { font-size: 1.8rem; }
@media (max-width: 640px) {
  .block-container { padding: 3.6rem .6rem 3rem .6rem; }
  h1 { font-size: 1.6rem !important; } h2 { font-size: 1.3rem !important; } h3 { font-size: 1.1rem !important; }
  [data-testid="stMetricValue"] { font-size: 1.25rem !important; }
  .fv-big { font-size: 1.25rem; } .fv-hero { padding: 16px; }
  [data-testid="stTabs"] button p { font-size: .8rem; }
}
</style>
"""


def apply() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
