MODES = ["balanced_mode", "seller_mode", "buyer_mode"]
DEFAULT_MODE = "balanced_mode"

SCAN_FILTERS = {
    "min_dte": 7,
    "max_dte": 45,
    "min_volume": 50,
    "min_open_interest": 100,
    "max_spread_pct": 0.10,
    "max_moneyness_pct": 0.07,
}

HIGH_IV_THRESHOLD = 0.50
LOW_IV_THRESHOLD = 0.25

SCORE_WEIGHTS = {
    "iv": 0.25,
    "liquidity": 0.20,
    "spread": 0.15,
    "dte": 0.15,
    "moneyness": 0.15,
    "event": 0.10,
}

IDEAL_DTE_LOW = 14
IDEAL_DTE_HIGH = 35
