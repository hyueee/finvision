import pandas as pd
from app.shared.parallel import parallel_map, attach_report
from app.shared.data_sources import get_ticker_info, get_daily_history, extract_fundamentals
from app.shared.events import get_event_info
from app.longterm.config import DAILY_PERIOD, EARNINGS_SOON_DAYS
from app.longterm.fundamentals import compute_price_metrics, compute_52w_metrics, detect_caution_flags
from app.longterm.financial_health import passes_prefilter, compute_financial_health_score
from app.shared.rs_rank import rank_rs
from app.longterm.scoring import compute_scores
from app.longterm.strategy import classify_investment_bucket, get_strategy_mapping


def scan_symbol(symbol: str, mode: str) -> dict | None:
    try:
        info = get_ticker_info(symbol)
        if not info:
            return None

        fundamentals = extract_fundamentals(info)
        current_price = fundamentals.get("current_price", 0)
        daily_df = get_daily_history(symbol, period=DAILY_PERIOD)
        price_metrics = compute_price_metrics(daily_df, current_price)

        if current_price <= 0:
            current_price = price_metrics.get("prev_close", 0)
        if current_price <= 0:
            return None

        w52 = compute_52w_metrics(current_price, fundamentals.get("high_52w", 0), fundamentals.get("low_52w", 0))

        data = {"symbol": symbol, "current_price": current_price}
        data.update(fundamentals)
        data.update(price_metrics)
        data.update(w52)

        ok, reason = passes_prefilter(data)
        if not ok:
            print(f"  [SKIP longterm] {symbol}: {reason}")
            return None

        event = get_event_info(symbol, soon_days=EARNINGS_SOON_DAYS)
        data.update(event)

        scores = compute_scores(data, mode)
        data.update(scores)

        bucket = classify_investment_bucket(data, mode)
        mapping = get_strategy_mapping(bucket)
        data.update({"investment_bucket": bucket, **mapping})

        health = compute_financial_health_score(data)
        data.update(health)

        flags, note = detect_caution_flags(data)
        data["caution_flags"] = flags
        data["caution_note"]  = note
        return data
    except Exception as e:
        print(f"  [WARN longterm] {symbol}: {e}")
        raise  # recorded with its reason in the scan report


def run_scan(watchlist: list, mode: str, progress_cb=None) -> pd.DataFrame:
    from app.shared.marketdata import prepare_scan
    watchlist = prepare_scan(list(watchlist), progress_cb=progress_cb)
    results, report = parallel_map(lambda sym: scan_symbol(sym, mode), watchlist, progress_cb)
    if not results:
        return attach_report(pd.DataFrame(), report)
    df = pd.DataFrame(results)
    df = rank_rs(df)
    df = df.sort_values("total_score", ascending=False).reset_index(drop=True)
    return attach_report(df, report)
