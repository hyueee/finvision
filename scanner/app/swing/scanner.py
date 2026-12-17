import pandas as pd
from app.shared.parallel import parallel_map, attach_report
from app.shared.data_sources import get_daily_history, get_short_interest
from app.shared.events import get_event_info
from app.shared.stage_analysis import classify_stage, get_stage_info
from app.shared.chart_patterns import detect_all_patterns
from app.shared.candlestick_patterns import detect_candlestick_patterns
from app.shared.rs_rank import rank_rs
from app.swing.config import DAILY_PERIOD, EARNINGS_SOON_DAYS
from app.swing.indicators import compute_swing_metrics, compute_signal_confluence
from app.swing.scoring import compute_scores
from app.swing.strategy import classify_setup_bucket, get_strategy_mapping


def scan_symbol(symbol: str, mode: str, daily_df: pd.DataFrame | None = None,
                event: dict | None = None) -> dict | None:
    """Score one symbol. Pass ``daily_df``/``event`` to score a historical slice
    (used by the paper-trading replay) instead of fetching live data."""
    try:
        if daily_df is None:
            daily_df = get_daily_history(symbol, period=DAILY_PERIOD)
        if daily_df.empty or len(daily_df) < 20:
            return None

        metrics = compute_swing_metrics(daily_df)
        if metrics["latest_close"] <= 0:
            return None

        data = {"symbol": symbol}
        data.update(metrics)

        # Stage Analysis
        stage = classify_stage(daily_df["Close"])
        stage_info = get_stage_info(stage)
        data.update({
            "stage":             stage,
            "stage_label":       stage_info["label"],
            "stage_description": stage_info["description"],
        })

        # Chart Patterns (VCP, Flat Base, Double Bottom, Cup)
        patterns_found = detect_all_patterns(daily_df)
        data["chart_patterns"]     = [p["pattern"] for p in patterns_found]
        data["chart_pattern_desc"] = [p["description"] for p in patterns_found]
        data["has_chart_pattern"]  = len(patterns_found) > 0

        # Candlestick Patterns
        candle_patterns = detect_candlestick_patterns(daily_df)
        bullish_candles = [p["name"] for p in candle_patterns if p["bias"] == "bullish"]
        bearish_candles = [p["name"] for p in candle_patterns if p["bias"] == "bearish"]
        data["candle_patterns"]         = [p["name"] for p in candle_patterns]
        data["candle_patterns_bullish"]  = bullish_candles
        data["candle_patterns_bearish"]  = bearish_candles

        # Compute extended returns for RS Rank (added in post-processing)
        n = len(daily_df["Close"])
        close = daily_df["Close"]
        last  = float(close.iloc[-1])
        def _ret(bars):
            return round((last / float(close.iloc[-(bars+1)]) - 1) * 100, 2) if n >= bars + 1 else 0.0
        data["return_63d"]  = _ret(63)
        data["return_126d"] = _ret(126)
        data["return_189d"] = _ret(189)
        data["return_252d"] = _ret(252)

        if event is None:
            event = get_event_info(symbol, soon_days=EARNINGS_SOON_DAYS)
        data.update(event)

        scores = compute_scores(data, mode)
        data.update(scores)

        confluence = compute_signal_confluence(data)
        data.update(confluence)

        bucket = classify_setup_bucket(data, mode)
        mapping = get_strategy_mapping(bucket)
        data.update({"setup_bucket": bucket, **mapping})

        # Short interest (lightweight — only for high-score candidates to save time)
        data.update({"short_pct_float": 0.0, "short_days_cover": 0.0, "squeeze_candidate": False})

        return data
    except Exception as e:
        print(f"  [WARN swing] {symbol}: {e}")
        raise  # recorded with its reason in the scan report


NO_EVENT = {"has_upcoming_earnings": False, "earnings_date": None, "days_to_earnings": None,
            "event_tag": "UNKNOWN", "event_note": ""}
EVENT_CHECK_TOP = 80  # earnings can only lower a score, so only the leaders need the lookup


def run_scan(watchlist: list, mode: str, progress_cb=None) -> pd.DataFrame:
    from app.shared.marketdata import prepare_scan
    watchlist = prepare_scan(list(watchlist), progress_cb=progress_cb)
    results, report = parallel_map(lambda sym: scan_symbol(sym, mode, event=NO_EVENT), watchlist, progress_cb)
    if not results:
        return attach_report(pd.DataFrame(), report)

    results.sort(key=lambda r: r.get("total_score", 0), reverse=True)
    top = [r["symbol"] for r in results[:EVENT_CHECK_TOP] if r.get("symbol")]
    rescored, _ = parallel_map(lambda sym: scan_symbol(sym, mode), top)
    by_sym = {r["symbol"]: r for r in rescored if r}
    results = [by_sym.get(r.get("symbol"), r) for r in results]

    df = pd.DataFrame(results)

    # Post-processing: compute RS Rank across the scanned universe
    df = rank_rs(df)

    df = df.sort_values("total_score", ascending=False).reset_index(drop=True)
    return attach_report(df, report)
