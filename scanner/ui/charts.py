"""Reusable Plotly visuals so tabs show pictures first and tables second."""
from __future__ import annotations

import math

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

GREEN, RED, AMBER, BLUE, GREY = "#16a34a", "#dc2626", "#f59e0b", "#2563eb", "#94a3b8"
SCANNER_COLORS = {
    "Intraday": "#8b5cf6", "Swing": "#2563eb", "Long-Term": "#16a34a",
    "Options": "#f59e0b", "Options Workstation": "#f97316", "Market": "#0ea5e9",
}
SEVERITY_COLORS = {"HIGH": "#ef4444", "ELEVATED": "#f59e0b", "WATCH": "#60a5fa"}
MARKET_STRIP = [("SPY", "S&P 500"), ("QQQ", "Nasdaq 100"), ("IWM", "Russell 2000"),
                ("DIA", "Dow 30"), ("^VIX", "VIX")]


def _layout(fig, height=320, legend=True, margin=None):
    fig.update_layout(
        height=height,
        margin=margin or dict(l=10, r=10, t=80 if legend else 45, b=10),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, title_text=""),
        font=dict(size=12),
    )
    if fig.layout.title.text:
        fig.update_layout(title_y=0.98, title_yanchor="top")
    return fig


def show(fig, key: str):
    st.plotly_chart(fig, use_container_width=True, key=key, config={"displayModeBar": False})


# ── Market strip ────────────────────────────────────────────────────────────

def market_strip(symbols=MARKET_STRIP, key: str = "mkt_strip", days: int = 60):
    """Price, day change and a sparkline for each index ETF."""
    from app.shared.data_sources import get_daily_history

    cols = st.columns(len(symbols))
    loaded = 0
    for col, (sym, label) in zip(cols, symbols):
        with col:
            hist = get_daily_history(sym, period="6mo")
            if hist is None or hist.empty or len(hist) < 2:
                st.metric(label, "—")
                continue
            loaded += 1
            close = hist["Close"].dropna().tail(days)
            last, prev = float(close.iloc[-1]), float(close.iloc[-2])
            chg = (last / prev - 1) * 100 if prev else 0.0
            # VIX rising is bad news, so invert its colour
            inverse = sym == "^VIX"
            st.metric(label, f"{last:,.2f}", f"{chg:+.2f}%", delta_color="inverse" if inverse else "normal")
            up_today = chg >= 0  # colour matches the day change shown above the line
            color = (RED if up_today else GREEN) if inverse else (GREEN if up_today else RED)
            fig = go.Figure(go.Scatter(x=close.index, y=close.values, mode="lines",
                                       line=dict(color=color, width=2), fill="tozeroy",
                                       fillcolor=_rgba(color, 0.12), hoverinfo="x+y"))
            fig.update_yaxes(visible=False, range=[close.min() * 0.995, close.max() * 1.005])
            fig.update_xaxes(visible=False)
            show(_layout(fig, height=80, legend=False, margin=dict(l=0, r=0, t=0, b=0)), f"{key}_{sym}")
    if loaded == 0:
        st.caption("Market snapshot unavailable — Yahoo Finance did not respond.")
    else:
        st.caption(f"Today's change · line = last {days} sessions, green when today is up (VIX: green when fear falls)")


# ── Scanner result visuals ──────────────────────────────────────────────────

def top_ideas_bar(df: pd.DataFrame, label_col: str, score_col: str, color_col: str | None,
                  key: str, n: int = 15, title: str = "Top ideas by score", color_map=None):
    if df is None or df.empty or label_col not in df or score_col not in df:
        return
    # one bar per label (options scans have many contracts per ticker)
    view = (df.dropna(subset=[score_col]).sort_values(score_col, ascending=False)
              .drop_duplicates(subset=[label_col]).head(n))
    fig = px.bar(view, x=score_col, y=label_col, orientation="h",
                 color=color_col if color_col in view else None,
                 color_discrete_map=color_map, text=view[score_col].round(1), title=title)
    fig.update_traces(textposition="outside", cliponaxis=False)
    fig.update_layout(yaxis_title=None, xaxis_title="Score", xaxis_range=[0, 105],
                      yaxis=dict(categoryorder="total ascending"))
    show(_layout(fig, height=max(300, 28 * len(view) + 110)), key)


def setup_sunburst(frames: dict, key: str, title: str = "Where the ideas come from"):
    """frames: {scanner_label: (df, bucket_col)}"""
    rows = []
    for label, (df, bucket_col) in frames.items():
        if df is None or df.empty or bucket_col not in df:
            continue
        counts = df[bucket_col].fillna("OTHER").astype(str).value_counts()
        rows += [{"scanner": label, "bucket": b.replace("_", " ").title(), "n": int(c)} for b, c in counts.items()]
    if not rows:
        return
    fig = px.sunburst(pd.DataFrame(rows), path=["scanner", "bucket"], values="n", title=title,
                      color="scanner", color_discrete_map=SCANNER_COLORS)
    fig.update_traces(insidetextorientation="radial")
    show(_layout(fig, height=380, legend=False), key)


def sector_treemap(df: pd.DataFrame, key: str, sector_col="sector", label_col="ticker",
                   score_col="total_score", title="Sector map — size = ideas, colour = avg score"):
    if df is None or df.empty or sector_col not in df or score_col not in df or label_col not in df:
        return
    view = df.dropna(subset=[sector_col, score_col]).copy()
    if view.empty:
        return
    view[sector_col] = view[sector_col].astype(str)
    view["count"] = 1
    fig = px.treemap(view, path=[sector_col, label_col], values="count", color=score_col,
                     color_continuous_scale="RdYlGn", range_color=[20, 80], title=title)
    fig.update_traces(hovertemplate="%{label}<br>score %{color:.1f}<extra></extra>")
    show(_layout(fig, height=420, legend=False), key)


def score_boxes(sources: dict, key: str, title="Score spread by scanner"):
    """sources: {label: (df, score_col)} — box plot per scanner."""
    rows = []
    for label, (df, col) in sources.items():
        if df is not None and col in df:
            s = pd.to_numeric(df[col], errors="coerce").dropna()
            rows.append(pd.DataFrame({"scanner": label, "score": s}))
    if not rows:
        return
    data = pd.concat(rows, ignore_index=True)
    fig = px.box(data, x="scanner", y="score", color="scanner", points="outliers",
                 color_discrete_map=SCANNER_COLORS, title=title)
    fig.update_layout(xaxis_title=None)
    show(_layout(fig, height=320, legend=False), key)


def severity_donut(radar_df: pd.DataFrame, key: str):
    if radar_df is None or radar_df.empty or "severity" not in radar_df:
        return
    counts = radar_df["severity"].value_counts().reindex(["HIGH", "ELEVATED", "WATCH"]).fillna(0)
    fig = go.Figure(go.Pie(labels=counts.index, values=counts.values, hole=0.6,
                           marker=dict(colors=[SEVERITY_COLORS[s] for s in counts.index]),
                           sort=False, textinfo="value"))
    fig.update_layout(title="Flagged stocks by severity",
                      annotations=[dict(text=f"<b>{int(counts.sum())}</b><br>flagged", showarrow=False, font_size=16)])
    show(_layout(fig, height=300), key)


def risk_bars(radar_df: pd.DataFrame, key: str, n: int = 15):
    if radar_df is None or radar_df.empty:
        return
    view = radar_df.drop_duplicates(subset=["ticker"]).nlargest(n, "risk_score")
    fig = px.bar(view, x="risk_score", y="ticker", orientation="h", color="severity",
                 color_discrete_map=SEVERITY_COLORS, hover_data=[c for c in ("sector", "reasons") if c in view],
                 title="Highest caution scores")
    fig.update_layout(yaxis_title=None, xaxis_title="Caution index (0-100)", xaxis_range=[0, 100],
                      yaxis=dict(categoryorder="total ascending"))
    show(_layout(fig, height=max(280, 24 * len(view) + 80)), key)


# ── Single-stock visuals ────────────────────────────────────────────────────

def gauge(value, title: str, key: str, max_value: float = 100, bands=(40, 60), height: int = 230):
    try:
        v = float(value)
    except (TypeError, ValueError):
        st.metric(title, "—")
        return
    if math.isnan(v):
        st.metric(title, "—")
        return
    lo, hi = bands
    color = GREEN if v >= hi else AMBER if v >= lo else RED
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=v, title={"text": title, "font": {"size": 14}},
        number={"font": {"size": 34}, "valueformat": ".0f"},
        gauge={"axis": {"range": [0, max_value]}, "bar": {"color": color, "thickness": 0.3},
               "steps": [{"range": [0, lo], "color": "#fee2e2"},
                         {"range": [lo, hi], "color": "#fef3c7"},
                         {"range": [hi, max_value], "color": "#dcfce7"}]},
    ))
    show(_layout(fig, height=height, legend=False, margin=dict(l=40, r=40, t=50, b=0)), key)


def factor_radar(scores: dict, key: str, title="Score breakdown", max_value: float = 100):
    clean = {k.replace("_", " ").title(): float(v) for k, v in scores.items()
             if v is not None and not (isinstance(v, float) and math.isnan(v))}
    if len(clean) < 3:
        return factor_bars(scores, key, title)
    labels = list(clean) + [list(clean)[0]]
    values = list(clean.values()) + [list(clean.values())[0]]
    fig = go.Figure(go.Scatterpolar(r=values, theta=labels, fill="toself",
                                    line=dict(color=BLUE), fillcolor=_rgba(BLUE, 0.25)))
    fig.update_layout(title=title, polar=dict(radialaxis=dict(range=[0, max_value], showticklabels=False)))
    show(_layout(fig, height=360, legend=False), key)


def factor_bars(scores: dict, key: str, title="Score breakdown", max_value: float = 100):
    clean = {k.replace("_", " ").title(): float(v) for k, v in scores.items() if v is not None}
    if not clean:
        return
    df = pd.DataFrame({"factor": list(clean), "score": list(clean.values())}).sort_values("score")
    df["band"] = pd.cut(df["score"], [-1, 40, 60, 1e9], labels=["weak", "neutral", "strong"])
    fig = px.bar(df, x="score", y="factor", orientation="h", color="band", text=df["score"].round(0),
                 color_discrete_map={"weak": RED, "neutral": AMBER, "strong": GREEN}, title=title)
    fig.update_layout(xaxis_range=[0, max_value], yaxis_title=None, xaxis_title=None)
    show(_layout(fig, height=max(240, 34 * len(df) + 80)), key)


def range_bar(low, high, current, key: str, title="52-week range"):
    try:
        low, high, current = float(low), float(high), float(current)
    except (TypeError, ValueError):
        return
    if not high > low:
        return
    pct = (current - low) / (high - low) * 100
    fig = go.Figure()
    fig.add_trace(go.Bar(x=[high - low], y=[""], base=[low], orientation="h",
                         marker_color="#e2e8f0", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=[current], y=[""], mode="markers+text", text=[f"{current:,.2f}"],
                             textposition="top center", marker=dict(size=16, color=BLUE, symbol="diamond")))
    fig.update_layout(title=f"{title} — {pct:.0f}% of range", xaxis=dict(range=[low, high], tickformat=",.2f"),
                      bargap=0.6)
    show(_layout(fig, height=150, legend=False), key)


def _rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


def price_levels_chart(hist: pd.DataFrame, key: str, levels: dict | None = None,
                       zone: tuple | None = None, title: str = "Price, trend and key levels", days: int = 180):
    """Candles + SMA20/50/200 + volume, with optional horizontal levels and a shaded zone."""
    from plotly.subplots import make_subplots

    if hist is None or hist.empty or "Close" not in hist:
        return
    df = hist.copy()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [c[0] for c in df.columns]
    close = df["Close"]
    smas = {n: close.rolling(n).mean() for n in (20, 50, 200)}
    df = df.tail(days)
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.78, 0.22], vertical_spacing=0.03)
    fig.add_trace(go.Candlestick(x=df.index, open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"],
                                 name="Price", increasing_line_color=GREEN, decreasing_line_color=RED), row=1, col=1)
    for n, color in ((20, BLUE), (50, AMBER), (200, "#7c3aed")):
        fig.add_trace(go.Scatter(x=df.index, y=smas[n].reindex(df.index), name=f"SMA{n}",
                                 line=dict(color=color, width=1.3)), row=1, col=1)
    if zone and all(v is not None for v in zone):
        fig.add_hrect(y0=min(zone), y1=max(zone), fillcolor=_rgba(GREEN, 0.12), line_width=0,
                      annotation_text="research zone", annotation_position="top left", row=1, col=1)
    for label, (value, color) in (levels or {}).items():
        if value:
            fig.add_hline(y=value, line_dash="dash", line_color=color, line_width=1.2,
                          annotation_text=label, annotation_position="top right", row=1, col=1)
    if "Volume" in df:
        colors = [GREEN if c >= o else RED for c, o in zip(df["Close"], df["Open"])]
        fig.add_trace(go.Bar(x=df.index, y=df["Volume"], marker_color=colors, name="Volume",
                             showlegend=False), row=2, col=1)
    fig.update_layout(title=title, xaxis_rangeslider_visible=False)
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    show(_layout(fig, height=520), key)


def timeframe_bars(rows: list, key: str):
    """Research 'timeframes' rows: price vs its trend average per timeframe, as % bars."""
    if not rows:
        return
    df = pd.DataFrame(rows)
    name_col = df.columns[0]
    if {"Current", "Trend average"} <= set(df.columns):
        df["Price vs trend %"] = (df["Current"] / df["Trend average"] - 1) * 100
        val_col = "Price vs trend %"
    else:
        val_col = next((c for c in df.columns[1:] if df[c].dtype.kind in "fi"), None)
    if val_col is None:
        return
    df["dir"] = df[val_col].apply(lambda v: "up" if v >= 0 else "down")
    fig = px.bar(df, x=name_col, y=val_col, color="dir", text=df[val_col].round(1),
                 color_discrete_map={"up": GREEN, "down": RED}, title="Multi-timeframe check")
    fig.update_layout(xaxis_title=None, yaxis_title=val_col)
    show(_layout(fig, height=300, legend=False), key)
