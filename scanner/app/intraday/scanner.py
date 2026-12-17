import pandas as pd
from app.shared.parallel import parallel_map, attach_report
from app.shared.data_sources import get_daily_history, get_intraday_history
from app.shared.events import get_event_info
from app.shared.utils import safe_float, pct_change
from app.intraday.config import INTRADAY_PERIOD, INTRADAY_INTERVAL, DAILY_PERIOD, EARNINGS_SOON_DAYS
from app.intraday.indicators import get_intraday_metrics, get_daily_metrics, compute_relative_volume
from app.intraday.scoring import compute_scores
from app.intraday.strategy import classify_setup_bucket, get_strategy_mapping


def scan_symbol(symbol: str, mode: str) -> dict | None:
    try:
        daily_df = get_daily_history(symbol, period=DAILY_PERIOD)
        intraday_df = get_intraday_history(symbol, period=INTRADAY_PERIOD, interval=INTRADAY_INTERVAL)
        im = get_intraday_metrics(intraday_df, daily_df)
        dm = get_daily_metrics(daily_df)

        lp = im["last_price"]
        pc = dm["prev_close"]
        if lp <= 0 and pc <= 0:
            return None

        gap_pct = pct_change(lp, pc) if pc > 0 else 0.0
        session_return_pct = pct_change(lp, im.get("intraday_open", 0)) if im.get("intraday_open", 0) > 0 else 0.0
        volume = im["volume"]
        rv = compute_relative_volume(volume, daily_df)
        vwap = im["vwap"]
        ema_9 = im["ema_9"]

        data = {
            "symbol": symbol,
            "last_price": lp,
            "prev_close": pc,
            "intraday_open": im.get("intraday_open", 0),
            "gap_pct": round(gap_pct, 2),
            "daily_return_pct": round(session_return_pct, 2),
            "intraday_high": im["intraday_high"],
            "intraday_low": im["intraday_low"],
            "prior_day_high": dm["prior_day_high"],
            "prior_day_low": dm["prior_day_low"],
            "volume": volume,
            "relative_volume": rv,
            "vwap": round(vwap, 4),
            "ema_9": round(ema_9, 4),
            "ema_20": round(im["ema_20"], 4),
            "sma_20": round(dm["sma_20"], 4),
            "sma_50": round(dm["sma_50"], 4),
            "atr_14": dm["atr_14"],
            "rsi_14": round(dm["rsi_14"], 1),
            "pct_from_vwap": round(pct_change(lp, vwap), 2) if vwap > 0 else 0.0,
            "pct_from_ema9": round(pct_change(lp, ema_9), 2) if ema_9 > 0 else 0.0,
            "pct_from_day_high": round(pct_change(lp, im["intraday_high"]), 2) if im["intraday_high"] > 0 else 0.0,
            "pct_from_prior_day_high": round(pct_change(lp, dm["prior_day_high"]), 2) if dm["prior_day_high"] > 0 else 0.0,
        }

        event = get_event_info(symbol, soon_days=EARNINGS_SOON_DAYS)
        data.update(event)

        scores = compute_scores(data, mode)
        data.update(scores)

        bucket = classify_setup_bucket(data, mode)
        mapping = get_strategy_mapping(bucket)
        data.update({"setup_bucket": bucket, **mapping})
        return data
    except Exception as e:
        print(f"  [WARN intraday] {symbol}: {e}")
        raise  # recorded with its reason in the scan report


def run_scan(watchlist: list, mode: str, progress_cb=None) -> pd.DataFrame:
    from app.shared.marketdata import prepare_scan
    from app.shared.marketdata import prime_intraday
    watchlist = prepare_scan(list(watchlist), progress_cb=progress_cb)
    prime_intraday(watchlist, period=INTRADAY_PERIOD, interval=INTRADAY_INTERVAL, progress_cb=progress_cb)
    results, report = parallel_map(lambda sym: scan_symbol(sym, mode), watchlist, progress_cb)
    if not results:
        return attach_report(pd.DataFrame(), report)
    df = pd.DataFrame(results)
    df = df.sort_values("total_score", ascending=False).reset_index(drop=True)
    return attach_report(df, report)
