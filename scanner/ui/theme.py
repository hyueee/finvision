"""App-wide CSS for Classic: the same dark tactical look as the game client, plus phone-friendly spacing."""
import streamlit as st

CSS = """
<style>
:root { --fv-accent: #3be8ff; --fv-amber: #ffb547; --fv-up: #2ee59d; --fv-down: #ff4d6a; --fv-line: rgba(120,200,255,.14); }
.block-container { padding-top: 1.6rem; max-width: 1400px; }
h1, h2, h3 { text-transform: uppercase; letter-spacing: .06em; }
[data-testid="stMetricValue"], .stDataFrame, code { font-family: "JetBrains Mono", ui-monospace, monospace !important; }
[data-testid="stMetric"] { border: 1px solid var(--fv-line); padding: 10px 12px; background: rgba(16,22,30,.6);
  clip-path: polygon(0 0, calc(100% - 10px) 0, 100% 10px, 100% 100%, 0 100%); }
.stButton button, .stFormSubmitButton button, .stDownloadButton button { text-transform: uppercase; letter-spacing: .1em; font-weight: 600;
  clip-path: polygon(0 0, calc(100% - 8px) 0, 100% 8px, 100% 100%, 8px 100%, 0 calc(100% - 8px)); }
[data-testid="stExpander"] details { border-color: var(--fv-line); }
[data-testid="stTabs"] button[aria-selected="true"] p { color: var(--fv-accent); }
.signal-A { color: #2ee59d; font-weight: 700; } .signal-B { color: #3be8ff; font-weight: 700; }
.signal-C { color: #ffb547; font-weight: 700; } .signal-D { color: #ff4d6a; font-weight: 700; }
.fv-card { border: 1px solid var(--fv-line); padding: 14px 16px; margin-bottom: 10px; background: rgba(16,22,30,.7); text-align: center; height: 100%;
  clip-path: polygon(0 0, calc(100% - 12px) 0, 100% 12px, 100% 100%, 12px 100%, 0 calc(100% - 12px)); }
.fv-card.fv-done { border-color: rgba(46,229,157,.55); background: rgba(46,229,157,.06); }
.fv-card.fv-locked { opacity: .5; }
.fv-sub { font-size: .82rem; opacity: .7; }
.fv-big { font-size: 1.6rem; font-weight: 600; font-family: "JetBrains Mono", monospace; } .fv-up { color: var(--fv-up); } .fv-down { color: var(--fv-down); }
.fv-player { display: flex; gap: 12px; align-items: center; margin: 4px 0 6px 0; }
.fv-lvl { background: #071016; color: var(--fv-accent); border: 1px solid var(--fv-accent); font-weight: 700; padding: 8px 10px;
          font-size: .85rem; min-width: 54px; text-align: center; font-family: "JetBrains Mono", monospace; }
.fv-title { font-weight: 700; text-transform: uppercase; letter-spacing: .1em; }
.fv-hero { padding: 22px 24px; margin-bottom: 14px; color: #fff; border: 1px solid rgba(59,232,255,.35);
           background: linear-gradient(135deg, rgba(59,232,255,.14) 0%, rgba(7,9,13,.9) 70%);
           clip-path: polygon(0 0, calc(100% - 16px) 0, 100% 16px, 100% 100%, 16px 100%, 0 calc(100% - 16px)); }
.fv-hero h2 { margin: 0 0 4px 0; color: #fff; } .fv-hero p { margin: 0; opacity: .85; }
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
