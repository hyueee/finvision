import os

MODES = ["balanced_mode", "value_mode", "quality_mode", "growth_mode", "research_mode"]
DEFAULT_MODE = "balanced_mode"

MODE_DESCRIPTIONS = {
    "balanced_mode":  "Neutral scoring across all dimensions.",
    "value_mode":     "Emphasises valuation + balance sheet + downside caution.",
    "quality_mode":   "Emphasises profitability + resilience + business quality.",
    "growth_mode":    "Emphasises revenue growth + trend + scalability.",
    "research_mode":  "Most narrative-heavy and balanced — for deep-dive notes.",
}

MODE_WEIGHTS = {
    "balanced_mode": {"quality_score": 20, "growth_score": 20, "valuation_score": 20, "balance_sheet_score": 15, "profitability_score": 15, "event_score": 10},
    "value_mode":    {"quality_score": 10, "growth_score": 10, "valuation_score": 35, "balance_sheet_score": 25, "profitability_score": 10, "event_score": 10},
    "quality_mode":  {"quality_score": 30, "growth_score": 15, "valuation_score": 15, "balance_sheet_score": 10, "profitability_score": 25, "event_score": 5},
    "growth_mode":   {"quality_score": 20, "growth_score": 35, "valuation_score": 10, "balance_sheet_score": 10, "profitability_score": 15, "event_score": 10},
    "research_mode": {"quality_score": 20, "growth_score": 20, "valuation_score": 20, "balance_sheet_score": 15, "profitability_score": 15, "event_score": 10},
}

BASE_DIR = os.path.join("data", "outputs", "research")
LATEST_DIR = os.path.join("data", "outputs", "research", "latest")
CACHE_DIR = os.path.join("data", "cache", "research")

INVESTMENT_BUCKETS = [
    "VALUE", "QUALITY", "GROWTH_AT_REASONABLE_PRICE", "DIVIDEND_INCOME",
    "COMPOUNDER", "TURNAROUND_WATCH", "OVERVALUED_CAUTION", "EVENT_DRIVEN_RESEARCH",
]

SIGNAL_REGIMES = ["VALUE", "QUALITY", "GROWTH", "INCOME", "COMPOUNDER", "TURNAROUND", "CAUTION", "EVENT", "BALANCED"]

# Configurable peer map — ticker -> [peer tickers]
PEER_MAP = {
    "AAPL": ["MSFT", "GOOGL", "META", "AMZN", "NVDA"],
    "MSFT": ["AAPL", "GOOGL", "ORCL", "CRM", "SAP"],
    "NVDA": ["AMD", "INTC", "AVGO", "QCOM", "TXN"],
    "GOOGL": ["META", "MSFT", "AMZN", "SNAP", "PINS"],
    "META": ["GOOGL", "SNAP", "PINS", "TWTR", "RDDT"],
    "AMZN": ["MSFT", "GOOGL", "WMT", "BABA", "SHOP"],
    "TSLA": ["RIVN", "GM", "F", "LCID", "NIO"],
    "JPM": ["BAC", "WFC", "GS", "MS", "C"],
    "BAC": ["JPM", "WFC", "C", "USB", "PNC"],
    "XOM": ["CVX", "COP", "BP", "SHEL", "TTE"],
    "CVX": ["XOM", "COP", "EOG", "PSX", "MPC"],
    "JNJ": ["PFE", "MRK", "ABT", "BMY", "LLY"],
    "PFE": ["JNJ", "MRK", "ABBV", "AZN", "BMY"],
    "LLY": ["PFE", "JNJ", "AMGN", "REGN", "VRTX"],
    "V": ["MA", "AXP", "PYPL", "SQ", "COF"],
    "MA": ["V", "AXP", "PYPL", "SQ", "DFS"],
    "WMT": ["COST", "TGT", "AMZN", "KR", "DLTR"],
    "HD": ["LOW", "COST", "WMT", "TGT", "ORLY"],
    "DIS": ["CMCSA", "NFLX", "WBD", "PARA", "AMC"],
    "NFLX": ["DIS", "WBD", "AMZN", "AAPL", "PARA"],
    "AMD": ["NVDA", "INTC", "QCOM", "TXN", "AVGO"],
    "CRM": ["NOW", "ORCL", "MSFT", "SAP", "WDAY"],
    "ADBE": ["CRM", "MSFT", "ORCL", "INTU", "NOW"],
    "PYPL": ["V", "MA", "SQ", "AXP", "AFRM"],
    "COIN": ["HOOD", "MSTR", "CME", "ICE", "NDAQ"],
    "# default by sector - used as fallback": [],
}

SECTOR_PEERS = {
    "Technology":             ["AAPL", "MSFT", "NVDA", "GOOGL", "META", "AMD", "AVGO", "INTC"],
    "Consumer Cyclical":      ["AMZN", "TSLA", "HD", "WMT", "COST", "NKE", "MCD", "SBUX"],
    "Financial Services":     ["JPM", "BAC", "WFC", "GS", "MS", "V", "MA", "BRK-B"],
    "Healthcare":             ["JNJ", "UNH", "PFE", "MRK", "LLY", "ABBV", "ABT", "TMO"],
    "Communication Services": ["GOOGL", "META", "NFLX", "DIS", "CMCSA", "VZ", "T", "TMUS"],
    "Energy":                 ["XOM", "CVX", "COP", "EOG", "SLB", "OXY", "PSX", "VLO"],
    "Industrials":            ["CAT", "HON", "BA", "GE", "RTX", "UPS", "LMT", "DE"],
    "Consumer Defensive":     ["PG", "KO", "PEP", "WMT", "COST", "MO", "PM", "CL"],
    "Basic Materials":        ["LIN", "APD", "NEM", "FCX", "SHW", "ECL", "PPG", "NUE"],
    "Real Estate":            ["AMT", "PLD", "EQIX", "SPG", "O", "PSA", "DLR", "WELL"],
    "Utilities":              ["NEE", "DUK", "SO", "AEP", "EXC", "XEL", "PEG", "WEC"],
}
