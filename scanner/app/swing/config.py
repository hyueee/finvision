MODES = ["balanced_mode", "breakout_mode", "swing_mode", "momentum_mode", "reversal_mode"]
DEFAULT_MODE = "balanced_mode"
DAILY_PERIOD = "400d"
EARNINGS_SOON_DAYS = 14

MODE_WEIGHTS = {
    "breakout_mode":  {"trend_score": 20, "momentum_score": 15, "volume_score": 25, "structure_score": 30, "risk_reward_score": 5,  "event_score": 5},
    "swing_mode":     {"trend_score": 25, "momentum_score": 15, "volume_score": 15, "structure_score": 25, "risk_reward_score": 15, "event_score": 5},
    "momentum_mode":  {"trend_score": 20, "momentum_score": 30, "volume_score": 20, "structure_score": 15, "risk_reward_score": 10, "event_score": 5},
    "reversal_mode":  {"trend_score": 10, "momentum_score": 15, "volume_score": 15, "structure_score": 20, "risk_reward_score": 30, "event_score": 10},
    "balanced_mode":  {"trend_score": 20, "momentum_score": 20, "volume_score": 15, "structure_score": 20, "risk_reward_score": 15, "event_score": 10},
}

SETUP_BUCKETS = ["BREAKOUT", "PULLBACK", "TREND_CONTINUATION", "MOMENTUM", "REVERSAL_WATCH", "EVENT_DRIVEN"]

MODE_DESCRIPTIONS = {
    "balanced_mode":  "Neutral scoring across all swing dimensions.",
    "breakout_mode":  "Fresh highs, strong volume, clean breaks above resistance.",
    "swing_mode":     "Pullbacks and trend continuation with better risk/reward.",
    "momentum_mode":  "Strongest 20D / 60D price leaders.",
    "reversal_mode":  "Stabilization and early recovery candidates.",
}
