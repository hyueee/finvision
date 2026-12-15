import os

# Stock pre-filter thresholds
MIN_PRICE = 5.0
MIN_AVG_VOL = 500_000
MIN_MARKET_CAP = 1_000_000_000

# Option chain filters
MIN_DTE = 7
MAX_DTE = 45
MIN_OPTION_VOLUME = 50
MIN_OPEN_INTEREST = 100
MAX_SPREAD_PCT = 0.15
MAX_MONEYNESS_PCT = 0.10   # within 10% of ATM

# Scoring weights (sum=100)
SCORE_WEIGHTS = {
    "stock_liquidity_score":   15,
    "options_liquidity_score": 30,
    "spread_quality_score":    20,
    "iv_score":                10,
    "trend_score":             15,
    "event_score":              5,
    "risk_score":               5,
}

# Rating thresholds
RATING_EXCELLENT = 80
RATING_GOOD      = 65
RATING_WATCHLIST = 50

# Alert categories
ALERT_CATEGORIES = [
    "HIGH_IV_PREMIUM_SELLING_WATCH",
    "LOW_IV_LONG_PREMIUM_WATCH",
    "TRENDING_DIRECTIONAL_OPTIONS_WATCH",
    "RANGE_BOUND_INCOME_WATCH",
    "EVENT_IV_WATCH",
    "HIGH_LIQUIDITY_OPTIONS_WATCH",
    "AVOID_LOW_LIQUIDITY",
    "CAUTION_HIGH_RISK",
]

# IV thresholds
IV_HIGH = 0.50
IV_LOW  = 0.20
IV_NORMAL_LOW  = 0.25
IV_NORMAL_HIGH = 0.45

# Trend classifications
TREND_BULLISH   = "BULLISH"
TREND_BEARISH   = "BEARISH"
TREND_NEUTRAL   = "NEUTRAL"
TREND_RANGE     = "RANGE_BOUND"
TREND_EXTENDED  = "EXTENDED"

# Strategy names
STRATEGIES = [
    "Long Call",
    "Long Put",
    "Bull Call Debit Spread",
    "Bear Put Debit Spread",
    "Bull Put Credit Spread",
    "Bear Call Credit Spread",
    "Iron Condor",
    "Iron Butterfly",
    "Calendar Spread",
    "Long Straddle",
    "Long Strangle",
]

# File paths
BASE_DIR   = os.path.join("data", "outputs", "options_workstation")
LATEST_DIR = os.path.join(BASE_DIR, "latest")
CACHE_DIR  = os.path.join("data", "cache", "options_workstation")

# US optionable universe fallback (used only when the full US universe cannot load)
US_OPTIONS_UNIVERSE = [
    "SPY","QQQ","IWM","DIA","GLD","SLV","TLT","GDX",
    "AAPL","MSFT","NVDA","AMZN","META","GOOGL","TSLA","AMD","AVGO",
    "INTC","MU","QCOM","CRM","NFLX","UBER","SNAP","CRWD","PLTR",
    "JPM","BAC","GS","MS","C","WFC","V","MA","AXP","PYPL","COIN",
    "XOM","CVX","COP","OXY","SLB",
    "JNJ","PFE","MRK","LLY","ABBV","AMGN","GILD","MRNA","BNTX",
    "HD","WMT","COST","NKE","SBUX","MCD","TGT",
    "CAT","BA","GE","HON","RTX","LMT","NOC",
    "DIS","CMCSA","VZ","T","TMUS",
    "NVDA","AMD","INTC","TSM","AMAT","LRCX",
    "RIVN","GM","F","LCID",
    "SHOP","MELI","SE","BIDU","JD",
    "SQ","HOOD","SOFI","UPST","AFRM",
    "ARKK","SOXX","SMH","XLK","XLF","XLE","XLV",
]


def get_options_universe() -> list[str]:
    """Return every locally available US-listed symbol without forcing a network refresh."""
    symbols = []
    try:
        from app.shared.universe import get_us_all_universe

        symbols.extend(get_us_all_universe())
    except Exception:
        pass

    try:
        from app.market_scanner.config import US_CACHE
        if os.path.exists(US_CACHE):
            from app.market_scanner.universes import get_universe

            universe_df = get_universe(market_mode="US")
            symbols.extend(universe_df.get("ticker", []).tolist())
    except Exception:
        pass

    symbols.extend(US_OPTIONS_UNIVERSE)
    cleaned = [str(symbol).strip().upper() for symbol in symbols if str(symbol).strip()]
    return list(dict.fromkeys(cleaned))
