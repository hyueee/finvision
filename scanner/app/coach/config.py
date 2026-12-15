import os

APP_TITLE = "AI Stock Learning Coach"

SCORE_WEIGHTS = {
    "business_quality_score": 20,
    "growth_score": 20,
    "valuation_score": 20,
    "financial_strength_score": 15,
    "profitability_score": 15,
    "event_risk_score": 10,
}

BASE_DIR = os.path.join("data", "outputs", "coach")
LATEST_DIR = os.path.join(BASE_DIR, "latest")
CACHE_DIR = os.path.join("data", "cache", "coach")

RATING_LABELS = {
    "A": "Strong across most dimensions — worth serious study",
    "B": "Solid with some areas to watch",
    "C": "Mixed signals — needs more research",
    "D": "Weak or unclear — approach carefully",
}

STOCK_CATEGORIES = [
    "Strong company, but maybe expensive",
    "Good growth company to watch",
    "Looks weak for now",
    "Interesting but risky",
    "Good for long-term study",
    "Needs more data before deciding",
    "Dividend / income type stock",
    "Turnaround watch",
]

PEER_MAP = {
    "AAPL": ["MSFT", "GOOGL", "META", "AMZN", "NVDA"],
    "MSFT": ["AAPL", "GOOGL", "ORCL", "CRM", "SAP"],
    "NVDA": ["AMD", "INTC", "AVGO", "QCOM", "TXN"],
    "GOOGL": ["META", "MSFT", "AMZN", "SNAP", "PINS"],
    "META": ["GOOGL", "SNAP", "PINS", "NFLX", "DIS"],
    "AMZN": ["MSFT", "GOOGL", "WMT", "BABA", "SHOP"],
    "TSLA": ["RIVN", "GM", "F", "LCID", "NIO"],
    "JPM": ["BAC", "WFC", "GS", "MS", "C"],
    "XOM": ["CVX", "COP", "BP", "OXY", "SLB"],
    "JNJ": ["PFE", "MRK", "ABT", "BMY", "LLY"],
    "V": ["MA", "AXP", "PYPL", "SQ", "COF"],
    "WMT": ["COST", "TGT", "AMZN", "KR", "DLTR"],
    "HD": ["LOW", "COST", "WMT", "TGT", "ORLY"],
    "NFLX": ["DIS", "WBD", "AMZN", "AAPL", "PARA"],
    "AMD": ["NVDA", "INTC", "QCOM", "TXN", "AVGO"],
    "CRM": ["NOW", "ORCL", "MSFT", "SAP", "WDAY"],
    "PYPL": ["V", "MA", "SQ", "AXP", "AFRM"],
}

SECTOR_PEERS = {
    "Technology":             ["AAPL", "MSFT", "NVDA", "GOOGL", "META", "AMD"],
    "Consumer Cyclical":      ["AMZN", "TSLA", "HD", "WMT", "COST", "NKE"],
    "Financial Services":     ["JPM", "BAC", "WFC", "GS", "MS", "V"],
    "Healthcare":             ["JNJ", "UNH", "PFE", "MRK", "LLY", "ABBV"],
    "Communication Services": ["GOOGL", "META", "NFLX", "DIS", "CMCSA", "VZ"],
    "Energy":                 ["XOM", "CVX", "COP", "EOG", "SLB", "OXY"],
    "Industrials":            ["CAT", "HON", "BA", "GE", "RTX", "UPS"],
    "Consumer Defensive":     ["PG", "KO", "PEP", "WMT", "COST", "MO"],
    "Basic Materials":        ["LIN", "APD", "NEM", "FCX", "SHW", "ECL"],
    "Real Estate":            ["AMT", "PLD", "EQIX", "SPG", "O", "PSA"],
    "Utilities":              ["NEE", "DUK", "SO", "AEP", "EXC", "XEL"],
}
