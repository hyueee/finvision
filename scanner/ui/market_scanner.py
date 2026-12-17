"""FinVision UI — market_scanner (split from app.py)."""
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
from ui.common import show_scan_report
from ui.filters import filters_market_my, filters_market_us


def _market_scanner_tab(market: str = "US"):
    """
    market: "US" or "MY"
    Each market gets its own session-state namespace (ms_us_* / ms_my_*)
    so scans are independent and don't overwrite each other.
    """
    from app.market_scanner.config import RATING_LABELS, ALERT_CATEGORIES
    from app.market_scanner.universes import get_universe
    from app.market_scanner.data_sources import batch_fetch
    from app.market_scanner.scoring import compute_all_scores
    from app.market_scanner.detectors import (
        classify_alert_category, is_quality_pullback, is_breakout,
        is_value_trap, is_dividend_quality, is_momentum,
    )
    from app.market_scanner.unusual_activity import detect_unusual_activity
    from app.market_scanner.sector_rotation import compute_sector_rotation
    from app.market_scanner.alert_rules import generate_alerts, split_alert_tables
    from app.market_scanner.message_builder import add_messages_to_df
    from app.market_scanner.outputs import save_all_outputs, build_report_md, load_latest_scan

    mk = market.lower()          # "us" or "my"
    flag = "🇺🇸" if market == "US" else "🇲🇾"
    label = "US Market" if market == "US" else "Bursa Malaysia"

    st.subheader(f"{flag} {label} — Hedge Fund Style Scanner")
    st.caption(f"Scans {label} stocks, ranks opportunities, detects sector rotation and unusual activity.")
    st.warning("⚠️ All alerts are research references only — not buy/sell signals. Always do your own research.")

    (filters_market_us() if market == "US" else filters_market_my())
    sel_sector   = st.session_state.get(f"ms_{mk}_sector",      "")
    sel_alert    = st.session_state.get(f"ms_{mk}_alert_cat",   "All")
    sel_rating   = st.session_state.get(f"ms_{mk}_rating",      "All")
    sel_risk     = st.session_state.get(f"ms_{mk}_risk",        "All")
    min_score    = st.session_state.get(f"ms_{mk}_min_score",   40)
    min_vr       = st.session_state.get(f"ms_{mk}_min_vr",      0.0)
    max_pe       = st.session_state.get(f"ms_{mk}_max_pe",      0.0)
    min_div      = st.session_state.get(f"ms_{mk}_min_div",     0.0)
    show_all     = st.session_state.get(f"ms_{mk}_show_all",    False)
    max_tickers  = st.session_state.get(f"ms_{mk}_max_t",       0)
    refresh_univ = st.session_state.get(f"ms_{mk}_refresh_univ",False)

    col1, col2 = st.columns([3, 1])
    with col2:
        run_scan = st.button(f"▶ Run {label} Scan", type="primary", key=f"ms_{mk}_run")
    with col1:
        scope_text = "the full available universe" if max_tickers == 0 else f"the first {max_tickers} tickers"
        st.info(
            f"Click **Run {label} Scan** to start. "
            f"The scan will cover {scope_text}; a full-universe run can take considerably longer."
        )

    if run_scan:
        st.session_state[f"_ms_{mk}_trigger"] = True
        st.session_state[f"_ms_{mk}_max"]     = int(max_tickers) if max_tickers > 0 else None
        st.session_state[f"_ms_{mk}_refresh"] = refresh_univ

    if st.session_state.get(f"_ms_{mk}_trigger", False):
        st.session_state[f"_ms_{mk}_trigger"] = False
        max_t      = st.session_state.get(f"_ms_{mk}_max")
        do_refresh = st.session_state.get(f"_ms_{mk}_refresh", False)

        progress_bar = st.progress(0, text=f"Loading {label} ticker universe...")
        status = st.empty()

        try:
            univ_df = get_universe(market_mode=market, refresh=do_refresh)
            tickers = univ_df["ticker"].tolist()
            if max_t:
                tickers = tickers[:max_t]

            progress_bar.progress(5, text=f"Universe: {len(tickers)} {label} tickers. Starting data fetch...")

            def _cb(i, total, sym):
                pct = 5 + int((i / total) * 80)
                progress_bar.progress(pct, text=f"Fetching {sym} ({i+1}/{total})")
                status.text(f"Processing: {sym}")

            raw_df = batch_fetch(tickers, market=market, progress_cb=_cb, use_cache=True)
            show_scan_report(raw_df if hasattr(raw_df, "attrs") else None, "Market scan")

            if raw_df.empty:
                st.error("No data returned. Check your internet connection or ticker universe.")
                progress_bar.empty(); status.empty()
            else:
                progress_bar.progress(85, text="Scoring and detecting alerts...")

                # Score each row
                score_rows = []
                for _, row in raw_df.iterrows():
                    d = row.to_dict()
                    scores = compute_all_scores(d)
                    d.update(scores)
                    d["alert_category"] = classify_alert_category(d, scores)
                    # detector flags
                    d["is_quality_pullback_flag"] = is_quality_pullback(d)
                    d["is_breakout_flag"]         = is_breakout(d)
                    d["is_value_trap_flag"]       = is_value_trap(d)
                    d["is_dividend_flag"]         = is_dividend_quality(d)
                    d["is_momentum_flag"]         = is_momentum(d)
                    score_rows.append(d)

                full_df = pd.DataFrame(score_rows)

                # Unusual activity
                try:
                    full_df = detect_unusual_activity(full_df)
                except Exception:
                    pass

                # Sector rotation
                try:
                    sector_df = compute_sector_rotation(full_df)
                    # Merge sector scores back
                    if not sector_df.empty and "sector" in sector_df.columns:
                        merge_cols = ["sector", "sector_strength_score", "sector_rank", "sector_status"]
                        avail = [c for c in merge_cols if c in sector_df.columns]
                        full_df = full_df.merge(sector_df[avail], on="sector", how="left", suffixes=("", "_sec"))

                        # The first pass is required to build sector rotation. Once
                        # peer strength exists, replace the neutral placeholder and
                        # recompute every dependent score/rating/alert.
                        if "sector_strength_score_sec" in full_df.columns:
                            full_df["sector_strength_score"] = full_df["sector_strength_score_sec"].fillna(
                                full_df["sector_strength_score"]
                            )
                            full_df = full_df.drop(columns=["sector_strength_score_sec"])

                        rescored = []
                        for _, scored_row in full_df.iterrows():
                            d = scored_row.to_dict()
                            scores = compute_all_scores(d)
                            d.update(scores)
                            d["alert_category"] = classify_alert_category(d, scores)
                            d["is_quality_pullback_flag"] = is_quality_pullback(d)
                            d["is_breakout_flag"] = is_breakout(d)
                            d["is_value_trap_flag"] = is_value_trap(d)
                            d["is_dividend_flag"] = is_dividend_quality(d)
                            d["is_momentum_flag"] = is_momentum(d)
                            rescored.append(d)
                        full_df = pd.DataFrame(rescored)
                except Exception:
                    sector_df = pd.DataFrame()

                # Messages
                try:
                    full_df = add_messages_to_df(full_df)
                except Exception:
                    pass

                alerts_df = generate_alerts(full_df)
                alert_tables = split_alert_tables(alerts_df)

                # Save
                try:
                    report_md = build_report_md(full_df, alerts_df, sector_df if 'sector_df' in dir() else pd.DataFrame(), alert_tables)
                    save_all_outputs(full_df, alerts_df, alert_tables, sector_df if 'sector_df' in dir() else pd.DataFrame(), report_md)
                except Exception:
                    pass

                st.session_state[f"_ms_{mk}_result"] = {
                    "full_df": full_df, "alerts_df": alerts_df,
                    "alert_tables": alert_tables,
                    "sector_df": sector_df if 'sector_df' in dir() else pd.DataFrame(),
                }
                progress_bar.progress(100, text="Scan complete!")
                status.empty()
                st.success(
                    f"✅ {label}: **{len(full_df)}** tickers scanned | "
                    f"**{len(alerts_df)}** alerts | "
                    f"**{len(alert_tables.get('strong_watch', pd.DataFrame()))}** Strong Watch"
                )
        except Exception as e:
            st.error(f"Scan failed: {e}")
            progress_bar.empty(); status.empty()

    # ── Load result (from session or latest save) ──────────────────────────
    ms_result = st.session_state.get(f"_ms_{mk}_result")
    if ms_result is None:
        try:
            latest = load_latest_scan()
            if latest:
                ms_result = latest
                st.caption(f"Showing last saved {label} scan results.")
        except Exception:
            pass

    if ms_result is None:
        st.info(f"No {label} scan results yet. Set filters in the sidebar and click **Run {label} Scan**.")
        return

    full_df    = ms_result.get("full_df", pd.DataFrame())
    alerts_df  = ms_result.get("alerts_df", pd.DataFrame())
    alert_tables = ms_result.get("alert_tables", {})
    sector_df  = ms_result.get("sector_df", pd.DataFrame())

    # ── Apply sidebar filters to display ──────────────────────────────────
    def _apply_filters(df: pd.DataFrame) -> pd.DataFrame:
        if df.empty: return df
        fdf = df.copy()
        if sel_sector and "sector" in fdf.columns:
            fdf = fdf[fdf["sector"].str.contains(sel_sector, case=False, na=False)]
        if sel_alert != "All" and "alert_category" in fdf.columns:
            fdf = fdf[fdf["alert_category"] == sel_alert]
        if sel_rating != "All" and "rating_label" in fdf.columns:
            fdf = fdf[fdf["rating_label"] == sel_rating]
        if sel_risk != "All" and "risk_level" in fdf.columns:
            fdf = fdf[fdf["risk_level"] == sel_risk]
        if "total_score" in fdf.columns:
            fdf = fdf[fdf["total_score"] >= min_score]
        if min_vr > 0 and "volume_ratio" in fdf.columns:
            fdf = fdf[fdf["volume_ratio"] >= min_vr]
        if max_pe > 0 and "trailing_pe" in fdf.columns:
            fdf = fdf[(fdf["trailing_pe"] <= max_pe) | fdf["trailing_pe"].isna()]
        if min_div > 0 and "dividend_yield" in fdf.columns:
            fdf = fdf[fdf["dividend_yield"] >= min_div]
        if not show_all and "rating_label" in fdf.columns:
            fdf = fdf[fdf["rating_label"].isin(["STRONG_WATCH", "WATCH", "LIGHT_WATCH"])]
        return fdf.sort_values("total_score", ascending=False) if "total_score" in fdf.columns else fdf

    ms_tabs = st.tabs([
        "🎯 Opportunity Alerts", "🌀 Sector Rotation", "⚡ Unusual Activity",
        "📉 Quality Pullbacks", "🚀 Breakouts", "⚠️ Value Trap Risk",
        "💰 Dividend Quality", "📊 Full Market", "ℹ️ About",
    ])

    def _signal_card(row: dict, key_suffix: str):
        ticker  = row.get("ticker", "?")
        name    = row.get("company_name", ticker)
        score   = row.get("total_score", 0)
        rating  = row.get("rating_label", "—")
        cat     = row.get("alert_category", "—")
        sector  = row.get("sector", "—")
        price   = row.get("current_price")
        why     = row.get("why_it_appears", "")
        attract = row.get("why_it_may_be_attractive", "")
        wrong   = row.get("what_could_go_wrong", "")
        check   = row.get("what_to_check_before_acting", "")
        summary = row.get("beginner_summary", "")
        title = f"**{ticker}** — {name[:40]} | Score: {score:.0f} | {rating} | {cat}"
        with st.expander(title, expanded=False):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Price", f"${price:.2f}" if price else "N/A")
            c2.metric("Score", f"{score:.0f}/100")
            c3.metric("Rating", rating)
            c4.metric("Sector", sector[:20] if sector else "—")
            if why:      st.markdown(f"**Why it appears:** {why}")
            if attract:  st.markdown(f"**Why it may be attractive:** {attract}")
            if wrong:    st.warning(f"**What could go wrong:** {wrong}")
            if check:
                st.markdown("**What to check before acting:**")
                for line in check.split("\n"):
                    if line.strip():
                        st.markdown(f"- {line.strip().lstrip('-•')}")
            if summary:  st.info(f"💡 {summary}")

    # ── Tab 0: Opportunity Alerts ─────────────────────────────────────────
    with ms_tabs[0]:
        filtered = _apply_filters(alerts_df)
        strong  = filtered[filtered["rating_label"] == "STRONG_WATCH"] if "rating_label" in filtered.columns else pd.DataFrame()
        watch   = filtered[filtered["rating_label"] == "WATCH"] if "rating_label" in filtered.columns else pd.DataFrame()

        c1, c2, c3 = st.columns(3)
        c1.metric("Total Alerts", len(filtered))
        c2.metric("Strong Watch", len(strong))
        c3.metric("Watch", len(watch))

        if not filtered.empty and "rating_label" in filtered.columns:
            fig = px.bar(
                filtered["rating_label"].value_counts().reset_index(),
                x="rating_label", y="count", title="Alert Breakdown",
                color="rating_label",
                color_discrete_map={"STRONG_WATCH": "#00e676", "WATCH": "#40c4ff",
                                    "LIGHT_WATCH": "#ffab40", "IGNORE": "#ff5252"},
            )
            st.plotly_chart(fig, use_container_width=True, key=f"ms_{mk}_alert_bar")

        st.subheader("🟢 Strong Watch")
        for _, row in strong.head(10).iterrows():
            _signal_card(row.to_dict(), f"{mk}_sw_{row.get('ticker','')}")

        st.subheader("🔵 Watch")
        for _, row in watch.head(10).iterrows():
            _signal_card(row.to_dict(), f"{mk}_w_{row.get('ticker','')}")

    # ── Tab 1: Sector Rotation ────────────────────────────────────────────
    with ms_tabs[1]:
        if sector_df is not None and not sector_df.empty:
            disp_cols = [c for c in ["sector", "sector_status", "sector_strength_score", "sector_rank",
                                      "avg_return_5d", "avg_return_20d", "avg_return_60d",
                                      "pct_above_sma50", "avg_volume_ratio", "strong_watch_count", "stock_count"]
                         if c in sector_df.columns]
            st.dataframe(sector_df[disp_cols].reset_index(drop=True), use_container_width=True)

            if "sector_strength_score" in sector_df.columns and "sector" in sector_df.columns:
                fig = px.bar(
                    sector_df.sort_values("sector_strength_score", ascending=True).head(15),
                    x="sector_strength_score", y="sector", orientation="h",
                    title="Sector Strength Ranking",
                    color="sector_strength_score", color_continuous_scale="RdYlGn",
                )
                st.plotly_chart(fig, use_container_width=True, key=f"ms_{mk}_sector_bar")

            for status in ["LEADING", "IMPROVING"]:
                sub = sector_df[sector_df.get("sector_status", pd.Series()) == status] if "sector_status" in sector_df.columns else pd.DataFrame()
                if not sub.empty:
                    st.markdown(f"**{status} sectors:** {', '.join(sub['sector'].tolist())}")
        else:
            st.info("Sector rotation data not yet available. Run a scan first.")

    # ── Tab 2: Unusual Activity ───────────────────────────────────────────
    with ms_tabs[2]:
        ua_df = _apply_filters(alert_tables.get("unusual_activity", pd.DataFrame()))
        if not ua_df.empty:
            disp = [c for c in ["ticker", "company_name", "sector", "unusual_signal",
                                  "daily_return_pct", "volume_ratio", "total_score",
                                  "rating_label", "unusual_explanation"] if c in ua_df.columns]
            st.dataframe(ua_df[disp].reset_index(drop=True), use_container_width=True)
            for _, row in ua_df.head(8).iterrows():
                _signal_card(row.to_dict(), f"{mk}_ua_{row.get('ticker','')}")
        else:
            st.info("No unusual activity detected in the current scan.")

    # ── Tab 3: Quality Pullbacks ──────────────────────────────────────────
    with ms_tabs[3]:
        qp_df = _apply_filters(alert_tables.get("quality_pullback", pd.DataFrame()))
        if not qp_df.empty:
            disp = [c for c in ["ticker", "company_name", "sector", "total_score",
                                  "pct_from_20d_high", "rsi_14", "pct_vs_sma200",
                                  "rating_label", "beginner_summary"] if c in qp_df.columns]
            st.dataframe(qp_df[disp].reset_index(drop=True), use_container_width=True)
            for _, row in qp_df.head(8).iterrows():
                _signal_card(row.to_dict(), f"{mk}_qp_{row.get('ticker','')}")
        else:
            st.info("No quality pullbacks detected.")
        st.caption("Quality pullbacks: stocks in an uptrend that have pulled back to a potentially better entry area.")

    # ── Tab 4: Breakouts ──────────────────────────────────────────────────
    with ms_tabs[4]:
        bo_df = _apply_filters(alert_tables.get("breakout", pd.DataFrame()))
        if not bo_df.empty:
            disp = [c for c in ["ticker", "company_name", "sector", "total_score",
                                  "pct_from_20d_high", "volume_ratio", "daily_return_pct",
                                  "rating_label", "beginner_summary"] if c in bo_df.columns]
            st.dataframe(bo_df[disp].reset_index(drop=True), use_container_width=True)
            for _, row in bo_df.head(8).iterrows():
                _signal_card(row.to_dict(), f"{mk}_bo_{row.get('ticker','')}")
        else:
            st.info("No breakout setups detected.")
        st.caption("⚠️ Breakouts can fail. Always check volume follow-through and business fundamentals.")

    # ── Tab 5: Value Trap Risk ────────────────────────────────────────────
    with ms_tabs[5]:
        vt_df = _apply_filters(alert_tables.get("value_trap", pd.DataFrame()))
        if not vt_df.empty:
            st.warning("These stocks look cheap by P/E, but may have fundamental problems. Study carefully before acting.")
            disp = [c for c in ["ticker", "company_name", "sector", "trailing_pe",
                                  "revenue_growth", "profit_margin", "debt_to_equity",
                                  "total_score", "what_could_go_wrong"] if c in vt_df.columns]
            st.dataframe(vt_df[disp].reset_index(drop=True), use_container_width=True)
        else:
            st.success("No clear value trap signals detected in the current scan.")

    # ── Tab 6: Dividend Quality ───────────────────────────────────────────
    with ms_tabs[6]:
        dv_df = _apply_filters(alert_tables.get("dividend_quality", pd.DataFrame()))
        if not dv_df.empty:
            disp = [c for c in ["ticker", "company_name", "sector", "dividend_yield",
                                  "payout_ratio", "profit_margin", "debt_to_equity",
                                  "total_score", "rating_label", "beginner_summary"] if c in dv_df.columns]
            st.dataframe(dv_df[disp].reset_index(drop=True), use_container_width=True)
            if "dividend_yield" in dv_df.columns:
                fig = px.bar(dv_df.head(15), x="ticker" if "ticker" in dv_df else dv_df.index,
                             y="dividend_yield", title="Dividend Yield Comparison",
                             color="dividend_yield", color_continuous_scale="Greens")
                st.plotly_chart(fig, use_container_width=True, key=f"ms_{mk}_div_bar")
        else:
            st.info("No dividend quality candidates found in current scan.")

    # ── Tab 7: Full Market ────────────────────────────────────────────────
    with ms_tabs[7]:
        fdf = _apply_filters(full_df)
        st.caption(f"{len(fdf)} stocks match current filters")

        search = st.text_input("Search ticker or company name", key=f"ms_{mk}_search", placeholder="AAPL or Apple")
        if search:
            mask = pd.Series([False] * len(fdf))
            if "ticker" in fdf.columns:
                mask |= fdf["ticker"].str.contains(search.upper(), na=False)
            if "company_name" in fdf.columns:
                mask |= fdf["company_name"].str.contains(search, case=False, na=False)
            fdf = fdf[mask]

        show_cols = [c for c in [
            "ticker", "market", "company_name", "sector", "current_price",
            "daily_return_pct", "return_20d_pct", "volume_ratio",
            "rsi_14", "trailing_pe", "dividend_yield",
            "total_score", "rating_label", "alert_category",
        ] if c in fdf.columns]
        st.dataframe(fdf[show_cols].reset_index(drop=True), use_container_width=True)

        if not fdf.empty:
            csv = fdf.to_csv(index=False).encode("utf-8")
            st.download_button("⬇️ Download Full Scan CSV", csv, "full_market_scan.csv", "text/csv", key=f"ms_{mk}_dl_csv")

    # ── Tab 8: About ──────────────────────────────────────────────────────
    with ms_tabs[8]:
        st.markdown("""
### How This Scanner Works

This scanner automatically discovers and analyses US and Bursa Malaysia stocks.

**Scoring dimensions (each 0–100):**
| Dimension | What it measures |
|---|---|
| Quality | Profitability, ROE, free cash flow |
| Valuation | P/E, PEG, P/B multiples |
| Growth | Revenue + earnings growth, 1Y return |
| Trend | Price vs SMA50/200, RSI position |
| Momentum | Short-term return, volume ratio |
| Dividend | Yield, payout sustainability |
| Sector Strength | How strong the sector is right now |
| Unusual Activity | Volume spikes, gap moves |
| Risk (penalty) | High debt, overvaluation, overbought RSI |

**Alert categories explained:**
- 🟢 **STRONG_WATCH / WATCH** — high scoring, worth researching further
- 📉 **QUALITY_PULLBACK** — quality business pulling back to a potentially better level
- 🚀 **BREAKOUT_WATCH** — moving above a recent range with volume
- ⚡ **UNUSUAL_ACTIVITY** — volume spike or large gap move detected
- ⚠️ **VALUE_TRAP_RISK** — looks cheap, but may have fundamental problems
- 💰 **DIVIDEND_QUALITY_WATCH** — meaningful yield with reasonable payout health

**Important:** All alerts are research starting points. Not buy/sell signals.

**Data source:** Yahoo Finance (free, may be delayed). For live/professional use, consider Polygon.io or Alpaca.
        """)
