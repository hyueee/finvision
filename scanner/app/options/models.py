BUCKET_HIGH_IV_SELL = "HIGH_IV_SELL"
BUCKET_LOW_IV_BUY = "LOW_IV_BUY"
BUCKET_NEUTRAL = "NEUTRAL"

REGIME_EVENT_DRIVEN = "EVENT_DRIVEN"
REGIME_VOL_SELL = "VOL_SELL"
REGIME_VOL_BUY = "VOL_BUY"
REGIME_BALANCED = "BALANCED"

QUALITY_A = "A"
QUALITY_B = "B"
QUALITY_C = "C"
QUALITY_D = "D"

QUALITY_THRESHOLDS = {QUALITY_A: 80, QUALITY_B: 65, QUALITY_C: 50}

OUTPUT_COLUMNS = [
    "underlying", "spot_price", "expiry", "dte", "option_type", "strike",
    "last_price", "bid", "ask", "volume", "open_interest", "implied_volatility",
    "current_iv", "iv_rank", "iv_percentile",
    "moneyness_pct", "spread_pct",
    "scanner_bucket", "strategy_hint", "thesis", "trade_note", "signal_regime",
    "has_upcoming_earnings", "earnings_date", "days_to_earnings", "event_tag", "event_note",
    "iv_score", "liquidity_score", "spread_score", "dte_score", "moneyness_score", "event_score",
    "total_score", "signal_quality",
]
