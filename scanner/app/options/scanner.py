import pandas as pd

from app.shared.utils import safe_float
from app.options.config import MODES, DEFAULT_MODE, SCAN_FILTERS, HIGH_IV_THRESHOLD, LOW_IV_THRESHOLD
from app.options.models import (
    BUCKET_HIGH_IV_SELL, BUCKET_LOW_IV_BUY, BUCKET_NEUTRAL, OUTPUT_COLUMNS,
)
from app.options.data_sources import fetch_option_chain
from app.options.events import get_options_event_info
from app.options.volatility import get_iv_stats
from app.options.scoring import (
    score_iv, score_liquidity, score_spread, score_dte,
    score_moneyness, score_event, compute_total_score, classify_quality,
)
from app.options.strategy import get_strategy


def run_scan(watchlist: list, mode: str = DEFAULT_MODE, progress_cb=None) -> pd.DataFrame:
    results = []
    total = len(watchlist)

    for i, symbol in enumerate(watchlist):
        if progress_cb:
            progress_cb(i, total, symbol)
        try:
            df = _scan_symbol(symbol, mode)
            if not df.empty:
                results.append(df)
        except Exception:
            continue

    if not results:
        return pd.DataFrame()

    combined = pd.concat(results, ignore_index=True)
    combined = _apply_mode_sort(combined, mode)
    return _ensure_columns(combined)


def _scan_symbol(symbol: str, mode: str) -> pd.DataFrame:
    contracts = fetch_option_chain(symbol, SCAN_FILTERS)
    if contracts.empty:
        return pd.DataFrame()

    events = get_options_event_info(symbol)
    iv_stats = get_iv_stats(symbol)
    rows = []

    for _, row in contracts.iterrows():
        iv = safe_float(row.get("implied_volatility", 0))
        bucket = _bucket(iv)
        oi = safe_float(row.get("open_interest", 0))
        vol = safe_float(row.get("volume", 0))
        spread = safe_float(row.get("spread_pct", 1))
        dte = int(safe_float(row.get("dte", 0)))
        mono = safe_float(row.get("moneyness_pct", 1))
        has_earn = events["has_upcoming_earnings"]
        days_earn = events.get("days_to_earnings")
        opt_type = str(row.get("option_type", ""))

        iv_s = score_iv(iv, bucket)
        liq_s = score_liquidity(vol, oi)
        spread_s = score_spread(spread)
        dte_s = score_dte(dte)
        mono_s = score_moneyness(mono)
        event_s = score_event(has_earn, bucket, days_earn)
        total = compute_total_score(iv_s, liq_s, spread_s, dte_s, mono_s, event_s)
        quality = classify_quality(total)
        strat = get_strategy(bucket, opt_type, has_earn, days_earn)

        rows.append({
            "underlying": symbol,
            "spot_price": safe_float(row.get("spot_price", 0)),
            "expiry": row.get("expiry", ""),
            "dte": dte,
            "option_type": opt_type,
            "strike": safe_float(row.get("strike", 0)),
            "last_price": safe_float(row.get("last_price", 0)),
            "bid": safe_float(row.get("bid", 0)),
            "ask": safe_float(row.get("ask", 0)),
            "volume": vol,
            "open_interest": oi,
            "implied_volatility": iv,
            "current_iv": safe_float(row.get("current_iv", iv)),
            "iv_rank": iv_stats.get("iv_rank"),
            "iv_percentile": iv_stats.get("iv_percentile"),
            "moneyness_pct": mono,
            "spread_pct": spread,
            "scanner_bucket": bucket,
            "has_upcoming_earnings": has_earn,
            "earnings_date": events.get("earnings_date"),
            "days_to_earnings": days_earn,
            "event_tag": events["event_tag"],
            "event_note": events["event_note"],
            "iv_score": round(iv_s, 2),
            "liquidity_score": round(liq_s, 2),
            "spread_score": round(spread_s, 2),
            "dte_score": round(dte_s, 2),
            "moneyness_score": round(mono_s, 2),
            "event_score": round(event_s, 2),
            "total_score": total,
            "signal_quality": quality,
            **strat,
        })

    return pd.DataFrame(rows)


def _bucket(iv: float) -> str:
    if iv >= HIGH_IV_THRESHOLD:
        return BUCKET_HIGH_IV_SELL
    if 0 < iv <= LOW_IV_THRESHOLD:
        return BUCKET_LOW_IV_BUY
    return BUCKET_NEUTRAL


def _apply_mode_sort(df: pd.DataFrame, mode: str) -> pd.DataFrame:
    if "total_score" not in df.columns:
        return df
    if mode == "seller_mode":
        sell = df[df["scanner_bucket"] == BUCKET_HIGH_IV_SELL].sort_values("total_score", ascending=False)
        rest = df[df["scanner_bucket"] != BUCKET_HIGH_IV_SELL].sort_values("total_score", ascending=False)
        return pd.concat([sell, rest], ignore_index=True)
    if mode == "buyer_mode":
        buy = df[df["scanner_bucket"] == BUCKET_LOW_IV_BUY].sort_values("total_score", ascending=False)
        rest = df[df["scanner_bucket"] != BUCKET_LOW_IV_BUY].sort_values("total_score", ascending=False)
        return pd.concat([buy, rest], ignore_index=True)
    return df.sort_values("total_score", ascending=False).reset_index(drop=True)


def _ensure_columns(df: pd.DataFrame) -> pd.DataFrame:
    for col in OUTPUT_COLUMNS:
        if col not in df.columns:
            df[col] = None
    return df[OUTPUT_COLUMNS].reset_index(drop=True)
