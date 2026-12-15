MODES = ["balanced_mode", "scalp_mode", "momentum_mode", "breakout_mode"]
DEFAULT_MODE = "balanced_mode"

INTRADAY_PERIOD = "1d"
INTRADAY_INTERVAL = "5m"
DAILY_PERIOD = "60d"
EARNINGS_SOON_DAYS = 7

MODE_WEIGHTS = {
    "scalp_mode":    {"momentum_score": 25, "volume_score": 25, "intraday_structure_score": 25, "trend_score": 10, "execution_score": 10, "event_score": 5},
    "momentum_mode": {"momentum_score": 30, "volume_score": 25, "intraday_structure_score": 15, "trend_score": 15, "execution_score": 10, "event_score": 5},
    "breakout_mode": {"momentum_score": 15, "volume_score": 20, "intraday_structure_score": 30, "trend_score": 20, "execution_score": 10, "event_score": 5},
    "balanced_mode": {"momentum_score": 20, "volume_score": 20, "intraday_structure_score": 20, "trend_score": 15, "execution_score": 15, "event_score": 10},
}

SETUP_BUCKETS = ["OPENING_MOMENTUM", "INTRADAY_BREAKOUT", "VWAP_RECLAIM",
                 "PULLBACK_BUY", "UNUSUAL_VOLUME", "GAP_AND_GO", "GAP_FADE_WATCH", "EVENT_DRIVEN"]

MODE_DESCRIPTIONS = {
    "balanced_mode":  "Neutral scoring across all intraday dimensions.",
    "scalp_mode":     "VWAP focus, quick momentum, relative volume priority.",
    "momentum_mode":  "Strong intraday trend and high relative volume.",
    "breakout_mode":  "Intraday highs, prior-day breakout, gap continuation.",
}
