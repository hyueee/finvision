import os

# Scan config
DEFAULT_MARKET_MODE = "BOTH"   # US | MY | BOTH
DEFAULT_BATCH_SIZE  = 50
DEFAULT_MAX_TICKERS = None      # None = no limit; set int for testing
REFRESH_UNIVERSE    = False
USE_CACHE           = True

# US filter thresholds
US_MIN_PRICE       = 2.0
US_MIN_AVG_VOL     = 200_000
US_MIN_MCAP        = 300_000_000   # 300M USD
US_MIN_HISTORY_DAYS = 250

# MY filter thresholds
MY_MIN_PRICE       = 0.20
MY_MIN_AVG_VOL     = 50_000
MY_MIN_MCAP        = 500_000_000   # 500M MYR
MY_MIN_HISTORY_DAYS = 250

# Scoring weights (sum to 100)
SCORE_WEIGHTS = {
    "quality_score":           20,
    "valuation_score":         20,
    "growth_score":            15,
    "trend_score":             15,
    "momentum_score":          10,
    "dividend_score":           5,
    "sector_strength_score":   10,
    "unusual_activity_score":   5,
    "risk_score":              10,  # independent downside penalty
}

# Paths
BASE_DIR    = os.path.join("data", "outputs", "market_scanner")
LATEST_DIR  = os.path.join(BASE_DIR, "latest")
CACHE_DIR   = os.path.join("data", "cache", "market_scanner")
US_CACHE    = os.path.join("data", "cache", "us_tickers.csv")
MY_CACHE    = os.path.join("data", "cache", "my_tickers.csv")

# Rating labels
RATING_LABELS = {
    "STRONG_WATCH": "Strong Watch — worth serious research",
    "WATCH":        "Watch — potential opportunity",
    "LIGHT_WATCH":  "Light Watch — needs confirmation",
    "IGNORE":       "Ignore for now",
}

# Alert categories
ALERT_CATEGORIES = [
    "QUALITY_COMPOUNDER_WATCH", "VALUE_WATCH", "GROWTH_WATCH",
    "QUALITY_PULLBACK", "BREAKOUT_WATCH", "MOMENTUM_WATCH",
    "DIVIDEND_QUALITY_WATCH", "UNUSUAL_ACTIVITY", "SECTOR_LEADER",
    "VALUE_TRAP_RISK", "CAUTION_ALERT",
]

SECTOR_STATUS_ORDER = ["LEADING", "IMPROVING", "NEUTRAL", "WEAKENING", "LAGGING"]
