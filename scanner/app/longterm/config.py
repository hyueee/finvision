MODES = ["balanced_mode", "value_mode", "quality_mode", "growth_mode", "dividend_mode"]
DEFAULT_MODE = "balanced_mode"
DAILY_PERIOD = "400d"
EARNINGS_SOON_DAYS = 21

MODE_WEIGHTS = {
    "value_mode":    {"valuation_score": 30, "quality_score": 20, "growth_score": 10, "balance_sheet_score": 25, "shareholder_return_score": 10, "event_score": 5},
    "quality_mode":  {"valuation_score": 15, "quality_score": 35, "growth_score": 15, "balance_sheet_score": 25, "shareholder_return_score": 5,  "event_score": 5},
    "growth_mode":   {"valuation_score": 20, "quality_score": 20, "growth_score": 35, "balance_sheet_score": 10, "shareholder_return_score": 10, "event_score": 5},
    "dividend_mode": {"valuation_score": 15, "quality_score": 20, "growth_score": 10, "balance_sheet_score": 20, "shareholder_return_score": 30, "event_score": 5},
    "balanced_mode": {"valuation_score": 20, "quality_score": 20, "growth_score": 20, "balance_sheet_score": 15, "shareholder_return_score": 15, "event_score": 10},
}

INVESTMENT_BUCKETS = ["VALUE", "QUALITY", "GROWTH_AT_REASONABLE_PRICE", "DIVIDEND_INCOME",
                      "COMPOUNDER", "TURNAROUND_WATCH", "OVERVALUED_CAUTION", "EVENT_DRIVEN_RESEARCH"]

MODE_DESCRIPTIONS = {
    "balanced_mode":  "Neutral mix of valuation, quality, growth, and stability.",
    "value_mode":     "Low valuation multiples, strong cash flow, balance sheet safety.",
    "quality_mode":   "High margins, strong ROE/ROA, consistent profitability.",
    "growth_mode":    "Revenue/earnings growth with reasonable valuation.",
    "dividend_mode":  "Sustainable dividend yield, payout safety, defensive profile.",
}
