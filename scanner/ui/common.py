"""FinVision UI — common (split from app.py)."""
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import json
import os
import sys
from datetime import datetime
from app.shared.outputs import save_scanner_outputs, load_latest
from app.shared.universe import get_universe, get_universe_breakdown
from app.intraday.config import MODES as INTRADAY_MODES, DEFAULT_MODE as INTRADAY_DEFAULT, MODE_DESCRIPTIONS as INTRADAY_MODE_DESC
from app.intraday.outputs import save_outputs as save_intraday_outputs, load_latest as load_intraday_latest
from app.swing.config import MODES as SWING_MODES, DEFAULT_MODE as SWING_DEFAULT, MODE_DESCRIPTIONS as SWING_MODE_DESC
from app.swing.outputs import save_outputs as save_swing_outputs, load_latest as load_swing_latest
from app.longterm.config import MODES as LONGTERM_MODES, DEFAULT_MODE as LONGTERM_DEFAULT, MODE_DESCRIPTIONS as LONGTERM_MODE_DESC
from app.options.config import MODES as OPTIONS_MODES, DEFAULT_MODE as OPTIONS_DEFAULT
from app.options.outputs import save_outputs as save_options_outputs, load_latest as load_options_latest
from app.longterm.outputs import save_outputs as save_longterm_outputs, load_latest as load_longterm_latest

SCANNER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_watchlist() -> list:
    """Return user watchlist symbols, or empty list if file is missing/empty."""
    wl_path = os.path.join(SCANNER_DIR, "watchlist.txt")
    if not os.path.exists(wl_path):
        return []
    symbols = [line.strip().upper() for line in open(wl_path) if line.strip() and not line.startswith("#")]
    return symbols


def get_scan_list(scanner_type: str) -> tuple:
    """
    Returns (symbols, source_label).
    Uses watchlist.txt if it has content, otherwise falls back to market universe.
    """
    from app.shared.marketdata import filters
    f = filters()
    universe = get_universe(scanner_type)
    label = {"sp500_etf": "S&P 500 + ETFs", "sp500": "S&P 500", "etf": "ETFs", "watchlist": "watchlist"}.get(f["universe"], "universe")
    return universe, (f"{label} ({len(universe)} symbols) · liquidity filter: price ≥ ${f['min_price']:g}, "
                      f"avg $ volume ≥ ${f['min_dollar_vol_m']:g}M" + (f", rel volume ≥ {f['min_rel_vol']:g}×" if f["min_rel_vol"] else ""))


def save_watchlist(symbols: list):
    wl_path = os.path.join(SCANNER_DIR, "watchlist.txt")
    with open(wl_path, "w") as f:
        for s in symbols:
            f.write(s.strip().upper() + "\n")


def _signal_color(sig):
    colors = {"A": "#00e676", "B": "#40c4ff", "C": "#ffab40", "D": "#ff5252"}
    return colors.get(str(sig).strip(), "#aaaaaa")


def _run_scan_with_progress(scanner_fn, watchlist, mode, label):
    progress_bar = st.progress(0, text=f"Starting {label} scan...")
    status_text = st.empty()

    def cb(i, total, sym):
        pct = int((i / total) * 100)
        progress_bar.progress(pct, text=f"Scanning {sym} ({i+1}/{total})")
        status_text.text(f"Processing: {sym}")

    with st.spinner(f"Running {label} scan on {len(watchlist)} symbols..."):
        df = scanner_fn(watchlist, mode, progress_cb=cb)

    progress_bar.progress(100, text="Scan complete.")
    status_text.empty()
    return df


def _overview_tab(df: pd.DataFrame, score_col: str = "total_score", bucket_col: str = "setup_bucket", tab_key: str = "default"):
    if df.empty:
        st.info("No results. Run a scan to populate this tab.")
        return

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Symbols Scanned", len(df))
    c2.metric("Avg Score", f"{df[score_col].mean():.1f}" if score_col in df else "—")
    if "signal_quality" in df.columns:
        top = df[df["signal_quality"] == "A"]
        c3.metric("Signal A Count", len(top))
    if bucket_col in df.columns:
        c4.metric("Unique Buckets", df[bucket_col].nunique())

    col_left, col_right = st.columns(2)
    with col_left:
        if "signal_quality" in df.columns:
            counts = df["signal_quality"].value_counts().reset_index()
            counts.columns = ["Signal", "Count"]
            fig = px.pie(counts, names="Signal", values="Count", title="Signal Quality Distribution",
                         color="Signal", color_discrete_map={"A": "#00e676", "B": "#40c4ff", "C": "#ffab40", "D": "#ff5252"})
            st.plotly_chart(fig, use_container_width=True, key=f"overview_pie_{tab_key}")

    with col_right:
        if bucket_col in df.columns and score_col in df.columns:
            bucket_avg = df.groupby(bucket_col)[score_col].mean().reset_index()
            bucket_avg.columns = ["Bucket", "Avg Score"]
            fig2 = px.bar(bucket_avg.sort_values("Avg Score", ascending=False),
                          x="Bucket", y="Avg Score", title="Avg Score by Bucket",
                          color="Avg Score", color_continuous_scale="Teal")
            fig2.update_xaxes(tickangle=30)
            st.plotly_chart(fig2, use_container_width=True, key=f"overview_bar_{tab_key}")


def _signal_explorer_tab(df: pd.DataFrame, score_col: str = "total_score", bucket_col: str = "setup_bucket", tab_key: str = "default"):
    if df.empty:
        st.info("No results yet.")
        return

    filters = st.columns(3)
    with filters[0]:
        if "signal_quality" in df.columns:
            sigs = ["All"] + sorted(df["signal_quality"].dropna().unique().tolist())
            sel_sig = st.selectbox("Signal Quality", sigs, key=f"sig_{tab_key}")
        else:
            sel_sig = "All"
    with filters[1]:
        if bucket_col in df.columns:
            buckets = ["All"] + sorted(df[bucket_col].dropna().unique().tolist())
            sel_bucket = st.selectbox("Bucket", buckets, key=f"bkt_{tab_key}")
        else:
            sel_bucket = "All"
    with filters[2]:
        min_score = st.slider("Min Score", 0, 100, 0, key=f"minscore_{tab_key}")

    fdf = df.copy()
    if sel_sig != "All" and "signal_quality" in fdf.columns:
        fdf = fdf[fdf["signal_quality"] == sel_sig]
    if sel_bucket != "All" and bucket_col in fdf.columns:
        fdf = fdf[fdf[bucket_col] == sel_bucket]
    if score_col in fdf.columns:
        fdf = fdf[fdf[score_col] >= min_score]

    st.caption(f"{len(fdf)} symbols match filters")

    display_cols = ["symbol", score_col]
    for c in ["signal_quality", bucket_col, "current_price", "daily_return_pct"]:
        if c in fdf.columns:
            display_cols.append(c)

    st.dataframe(fdf[display_cols].reset_index(drop=True), use_container_width=True)

    if score_col in fdf.columns and len(fdf) > 1:
        fig = px.histogram(fdf, x=score_col, nbins=20, title="Score Distribution",
                           color_discrete_sequence=["#40c4ff"])
        st.plotly_chart(fig, use_container_width=True, key=f"explorer_hist_{tab_key}")


def _top_setups_tab(df: pd.DataFrame, score_col: str = "total_score", bucket_col: str = "setup_bucket",
                    hint_col: str = "strategy_hint", thesis_col: str = "thesis", tab_key: str = "default"):
    if df.empty:
        st.info("No results yet.")
        return

    top_n = st.slider("Show top N", 5, min(50, len(df)), min(10, len(df)), key=f"topn_{tab_key}")
    top = df.head(top_n)

    for _, row in top.iterrows():
        score = row.get(score_col, 0)
        sig = row.get("signal_quality", "—")
        bucket = row.get(bucket_col, "—")
        hint = row.get(hint_col, "")
        thesis = row.get(thesis_col, "")
        price = row.get("current_price", 0)
        sig_color = _signal_color(sig)

        with st.expander(f"**{row['symbol']}** — Score: {score} | Signal: {sig} | {bucket}", expanded=False):
            cols = st.columns(3)
            cols[0].markdown(f"**Price:** ${price:.2f}" if price else "**Price:** —")
            cols[1].markdown(f"**Signal:** <span style='color:{sig_color}'>{sig}</span>", unsafe_allow_html=True)
            cols[2].markdown(f"**Score:** {score}")
            if hint:
                st.markdown(f"**Strategy:** {hint}")
            if thesis:
                st.markdown(f"**Thesis:** {thesis}")

            detail_cols = []
            for c in ["investment_note", "trade_note", "caution_note", "investment_bucket"]:
                if c in row and row[c]:
                    detail_cols.append((c.replace("_", " ").title(), row[c]))
            for label, val in detail_cols:
                st.markdown(f"**{label}:** {val}")


def _events_tab(df: pd.DataFrame):
    if df.empty:
        st.info("No results yet.")
        return

    if "has_upcoming_earnings" not in df.columns:
        st.info("No event data available.")
        return

    ev_df = df[df["has_upcoming_earnings"] == True].copy()
    if ev_df.empty:
        st.success("No upcoming earnings in current watchlist results.")
        return

    st.warning(f"{len(ev_df)} symbols have upcoming earnings.")
    display = ["symbol", "current_price", "days_to_earnings", "earnings_date_str", "total_score", "signal_quality"]
    display = [c for c in display if c in ev_df.columns]
    st.dataframe(ev_df[display].reset_index(drop=True), use_container_width=True)


def _bucket_color(bucket: str) -> str:
    return {"HIGH_IV_SELL": "#ff5252", "LOW_IV_BUY": "#00e676", "NEUTRAL": "#aaaaaa"}.get(bucket, "#aaaaaa")


def _render_inline_chart(symbol: str, period: str = "6mo"):
    """Candlestick chart with SMA20/50/200, BB, MACD and volume — rendered in Streamlit."""
    from app.shared.data_sources import get_daily_history
    import numpy as np

    with st.spinner(f"Loading chart for {symbol}..."):
        df = get_daily_history(symbol, period=period)

    if df is None or df.empty:
        st.warning(f"No chart data for {symbol}")
        return

    close = df["Close"]
    sma20 = close.rolling(20).mean()
    sma50 = close.rolling(50).mean()
    sma200 = close.rolling(200).mean()
    std   = close.rolling(20).std(ddof=0)
    bb_u  = sma20 + 2 * std
    bb_l  = sma20 - 2 * std
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd  = ema12 - ema26
    macd_sig = macd.ewm(span=9, adjust=False).mean()
    macd_hist = macd - macd_sig

    vol_colors = ["#ef4444" if df["Close"].iloc[i] < df["Open"].iloc[i] else "#22c55e"
                  for i in range(len(df))]
    hist_colors = ["#22c55e" if v >= 0 else "#ef4444" for v in macd_hist]

    fig = make_subplots(rows=3, cols=1, shared_xaxes=True,
                        row_heights=[0.60, 0.20, 0.20], vertical_spacing=0.03)

    # Candlestick
    fig.add_trace(go.Candlestick(x=df.index, open=df["Open"], high=df["High"],
                                  low=df["Low"], close=df["Close"], name="Price",
                                  increasing_line_color="#22c55e", decreasing_line_color="#ef4444"),
                  row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=sma20, name="SMA20", line=dict(color="#3b82f6", width=1.2)), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=sma50, name="SMA50", line=dict(color="#f59e0b", width=1.2)), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=sma200, name="SMA200", line=dict(color="#ef4444", width=1.2)), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=bb_u, name="BB Upper",
                              line=dict(color="rgba(150,150,150,0.5)", width=1, dash="dot")), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=bb_l, name="BB Lower",
                              line=dict(color="rgba(150,150,150,0.5)", width=1, dash="dot"),
                              fill="tonexty", fillcolor="rgba(150,150,150,0.07)"), row=1, col=1)
    # Fibonacci retracement levels (auto-detected swing high/low)
    try:
        hi = float(df["High"].max())
        lo = float(df["Low"].min())
        x_vals = [df.index[0], df.index[-1]]
        fib_data = [
            (0.236, "#c084fc", "Fib 23.6%"),
            (0.382, "#818cf8", "Fib 38.2% ★"),
            (0.500, "#f59e0b", "Fib 50.0%"),
            (0.618, "#818cf8", "Fib 61.8% ★"),
            (0.786, "#c084fc", "Fib 78.6%"),
        ]
        for pct, col, lbl in fib_data:
            level = hi - pct * (hi - lo)
            fig.add_trace(go.Scatter(
                x=x_vals, y=[level, level], name=lbl,
                line=dict(color=col, width=0.9, dash="dot"),
                showlegend=False,
                hovertemplate=f"{lbl}: ${level:.2f}<extra></extra>",
            ), row=1, col=1)
    except Exception:
        pass
    # Volume
    fig.add_trace(go.Bar(x=df.index, y=df["Volume"], name="Vol",
                          marker_color=vol_colors, opacity=0.6), row=2, col=1)
    # MACD
    fig.add_trace(go.Scatter(x=df.index, y=macd, name="MACD", line=dict(color="#3b82f6", width=1)), row=3, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=macd_sig, name="Signal", line=dict(color="#f59e0b", width=1)), row=3, col=1)
    fig.add_trace(go.Bar(x=df.index, y=macd_hist, name="Histogram", marker_color=hist_colors, opacity=0.7), row=3, col=1)

    fig.update_layout(
        title=f"{symbol} — {period} Daily",
        template="plotly_dark",
        height=580,
        showlegend=True,
        xaxis_rangeslider_visible=False,
        margin=dict(l=40, r=20, t=40, b=20),
        paper_bgcolor="#0f1117",
        plot_bgcolor="#161b27",
        font=dict(color="#cccccc", size=11),
        legend=dict(orientation="h", y=1.02, bgcolor="rgba(0,0,0,0)", font=dict(size=10)),
    )
    for axis in ["xaxis", "xaxis2", "xaxis3", "yaxis", "yaxis2", "yaxis3"]:
        fig.update_layout(**{axis: dict(showgrid=True, gridwidth=1, gridcolor="rgba(80,80,80,0.3)")})

    st.plotly_chart(fig, use_container_width=True)


def _df_to_excel_bytes(sheets: dict) -> bytes | None:
    """Convert {sheet_name: DataFrame} to Excel bytes. Returns None if openpyxl not installed."""
    import io
    try:
        import openpyxl  # noqa: F401
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as w:
            for name, df in sheets.items():
                if df is not None and not df.empty:
                    df.to_excel(w, sheet_name=str(name)[:31], index=False)
        return buf.getvalue()
    except ImportError:
        return None
    except Exception:
        return None


def show_scan_report(df, label: str = "Scan"):
    """One-line summary of a scan, plus which tickers had no data or failed and why."""
    from app.shared.parallel import get_report

    rep = get_report(df) if df is not None else None
    if not rep:
        return
    ok, empty, failed = len(rep.get("ok", [])), rep.get("empty", []), rep.get("failed", {})
    total = ok + len(empty) + len(failed)
    if total == 0:
        return
    if ok:
        from ui.game_ui import track
        track("scan")
    msg = f"{label}: {ok}/{total} tickers scanned in {rep.get('seconds', 0):.0f}s"
    if empty or failed:
        msg += f" · {len(empty)} no data · {len(failed)} errors"
    if failed and len(failed) >= max(5, 0.3 * total):
        st.warning(msg + " — Yahoo Finance may be rate-limiting or unreachable. "
                   "Retry in a few minutes, or lower FINVISION_WORKERS in .env.")
    else:
        st.caption(msg)
    if empty or failed:
        with st.expander("Tickers without results", expanded=False):
            if failed:
                st.dataframe(pd.DataFrame({"ticker": list(failed), "error": list(failed.values())}),
                             use_container_width=True, hide_index=True)
            if empty:
                st.caption("No usable data (too little history, delisted, or filtered out): " + ", ".join(sorted(empty)))
