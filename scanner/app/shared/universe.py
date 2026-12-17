# Market universe for each scanner type.
# US tickers use standard symbols. Bursa Malaysia tickers use XXXXXX.KL format.
# Used as default scan list when watchlist.txt is empty or not provided.

# ── BURSA MALAYSIA ──────────────────────────────────────────────────────────
_MY_BANKING = [
    "1155.KL",  # Maybank
    "1023.KL",  # CIMB
    "1295.KL",  # Public Bank
    "5819.KL",  # Hong Leong Bank
    "1082.KL",  # Hong Leong Financial
    "1066.KL",  # RHB Bank
    "1015.KL",  # AMMB (AmBank)
    "2488.KL",  # Alliance Bank
    "5185.KL",  # Affin Bank
    "5258.KL",  # Bank Islam
    "1724.KL",  # Bursa Malaysia
]

_MY_TELECOM = [
    "6947.KL",  # CelcomDigi
    "6888.KL",  # Axiata
    "6012.KL",  # Maxis
    "4863.KL",  # Telekom Malaysia
    "5031.KL",  # Time dotCom
    "0138.KL",  # MyEG Services
]

_MY_ENERGY_UTILITIES = [
    "5347.KL",  # Tenaga Nasional
    "5183.KL",  # Petronas Chemicals
    "6033.KL",  # Petronas Gas
    "5681.KL",  # Petronas Dagangan
    "3816.KL",  # MISC
    "7277.KL",  # Dialog Group
    "1619.KL",  # Bumi Armada
    "3034.KL",  # Coastal Contracts
    "4677.KL",  # YTL Power
]

_MY_INDUSTRIALS_PLANTATIONS = [
    "4197.KL",  # Sime Darby
    "2291.KL",  # Sime Darby Plantation
    "1961.KL",  # IOI Corporation
    "2445.KL",  # KL Kepong (KLK)
    "4065.KL",  # PPB Group
    "5398.KL",  # Gamuda
    "3336.KL",  # IJM Corporation
    "2828.KL",  # Hap Seng Consolidated
    "6645.KL",  # Scientex
    "3026.KL",  # YTL Corporation
    "6742.KL",  # YTL Hospitality
    "1562.KL",  # Wah Seong
]

_MY_HEALTHCARE = [
    "5225.KL",  # IHH Healthcare
    "7113.KL",  # Top Glove
    "5168.KL",  # Hartalega
    "7084.KL",  # QL Resources
    "6139.KL",  # QL Resources (alt listing)
]

_MY_TECH_SEMICON = [
    "0166.KL",  # Inari Amertron
    "0097.KL",  # Vitrox
    "1996.KL",  # Pentamaster
    "0208.KL",  # Greatech Technology
    "3867.KL",  # MPI (Malaysian Pacific Industries)
    "5005.KL",  # Unisem
    "7204.KL",  # D&O Green Technologies
    "0127.KL",  # JHM Consolidation
    "0173.KL",  # Aemulus Holdings
    "5296.KL",  # Frontken
]

_MY_CONSUMER_RETAIL = [
    "4707.KL",  # Nestle Malaysia
    "6076.KL",  # Carlsberg Malaysia
    "2836.KL",  # Heineken Malaysia
    "5175.KL",  # MR DIY Group
    "5248.KL",  # Padini Holdings
    "0101.KL",  # AEON Co
    "7168.KL",  # Aeon Credit Service
    "1856.KL",  # DKSH Holdings
    "5350.KL",  # Bonia Corporation
]

_MY_PROPERTY_REIT = [
    "5211.KL",  # Sunway
    "8664.KL",  # SP Setia
    "5148.KL",  # UEM Sunrise
    "5216.KL",  # MRCB
    "3182.KL",  # Genting
    "4715.KL",  # Genting Malaysia
    "5109.KL",  # Pavilion REIT
    "5127.KL",  # IGB REIT
    "5235.KL",  # Sunway REIT
    "6599.KL",  # Axis REIT
    "5255.KL",  # AmFirst REIT
]

_MY_ALL = (
    _MY_BANKING + _MY_TELECOM + _MY_ENERGY_UTILITIES +
    _MY_INDUSTRIALS_PLANTATIONS + _MY_HEALTHCARE + _MY_TECH_SEMICON +
    _MY_CONSUMER_RETAIL + _MY_PROPERTY_REIT
)

# ── US STOCKS ───────────────────────────────────────────────────────────────

_US_TECH = [
    "AAPL", "MSFT", "NVDA", "GOOGL", "GOOG", "META", "AVGO", "AMD", "INTC", "QCOM",
    "TXN", "AMAT", "LRCX", "MU", "KLAC", "SNPS", "CDNS", "MRVL", "NXPI", "ON",
    "CRM", "NOW", "ADBE", "ORCL", "SAP", "IBM", "CSCO", "ACN", "CTSH", "INFY",
    "WIT", "EPAM", "GLOB", "GPN", "FIS", "FISV",
    "FTNT", "PANW", "CRWD", "ZS", "DDOG", "NET", "SNOW", "PLTR", "SPLK",
    "HUBS", "WDAY", "VEEV", "ZM", "DOCU", "TWLO", "MDB", "CFLT",
    "TTD", "ROKU", "U", "RBLX", "SNAP", "PINS", "MTCH",
    "UBER", "LYFT", "DASH", "ABNB", "BKNG", "EXPE",
    "SHOP", "MELI", "SE", "PDD", "BIDU", "JD", "NTES",
    "MSTR", "APP", "ARM", "SMCI", "DELL", "HPQ", "HPE",
]

_US_COMM_SERVICES = [
    "NFLX", "DIS", "CMCSA", "VZ", "T", "TMUS",
    "WBD", "PARA", "FOX", "NYT", "SPOT",
    "GOOGL", "META",  # also in tech but comm services per GICS
]

_US_CONSUMER_DISC = [
    "AMZN", "TSLA", "HD", "LOW", "TGT", "WMT", "COST", "TJX", "ROST",
    "MCD", "SBUX", "YUM", "QSR", "DPZ", "CMG",
    "NKE", "LULU", "PVH", "HBI", "UAA",
    "F", "GM", "RIVN", "LCID",
    "MAR", "HLT", "H", "IHG", "RCL", "CCL", "NCLH",
    "EBAY", "ETSY", "W",
]

_US_CONSUMER_STAPLES = [
    "PG", "KO", "PEP", "MDLZ", "MO", "PM", "BTI",
    "EL", "CL", "GIS", "KHC", "STZ", "BUD",
    "KR", "SYY", "CAG", "SJM", "HRL", "CPB",
    "TSN", "ADM", "BG",
]

_US_HEALTHCARE = [
    "JNJ", "UNH", "PFE", "MRK", "ABT", "TMO", "DHR", "MDT", "BMY", "AMGN",
    "GILD", "REGN", "VRTX", "LLY", "ISRG", "SYK", "BDX", "HCA", "CVS", "CI",
    "ZTS", "DXCM", "BIIB", "IQV", "A", "RMD", "IDXX", "MTD",
    "ABBV", "AZN", "NVO", "SNY", "RHHBY",
    "MRNA", "BNTX", "NVAX",
    "HUM", "MOH", "ELV", "CNC",
    "BSX", "EW", "HOLX", "ALGN", "SWAV",
    "JAZZ", "INCY", "SGEN", "ALNY", "NBIX",
]

_US_FINANCIALS = [
    "JPM", "BAC", "WFC", "GS", "MS", "C", "USB", "PNC", "TFC", "KEY",
    "BLK", "SPGI", "MCO", "CME", "ICE", "CBOE", "NDAQ",
    "V", "MA", "AXP", "COF", "SYF", "DFS",
    "SCHW", "MS", "ETFC", "IBKR",
    "BRK-B", "CB", "AON", "MMC", "TRV", "PRU", "MET", "AFL",
    "BX", "KKR", "APO", "CG", "ARES",
    "COIN", "SQ", "PYPL", "HOOD", "SOFI", "AFRM", "UPST", "LC",
    "FHN", "WAL", "SIVBQ", "ZION", "CFG",
]

_US_INDUSTRIALS = [
    "CAT", "DE", "HON", "MMM", "GE", "RTX", "LMT", "BA", "NOC", "GD",
    "UNP", "CSX", "NSC", "UPS", "FDX", "ODFL", "JBHT", "XPO",
    "WM", "RSG", "CTAS", "VRSK", "CPRT",
    "ITW", "EMR", "ROK", "PH", "XYL", "CARR", "OTIS",
    "ROP", "GNRC", "IR", "AME",
    "AXON", "TRMB", "EFX", "INFO",
    "HII", "LHX", "LDOS", "SAIC", "BAH", "CACI",
]

_US_ENERGY = [
    "XOM", "CVX", "COP", "EOG", "PSX", "VLO", "MPC", "OXY", "SLB", "HAL",
    "DVN", "PXD", "FANG", "MRO", "APA", "HES",
    "KMI", "WMB", "ET", "EPD", "MPLX",
    "NEE", "AEE",
]

_US_MATERIALS = [
    "LIN", "APD", "ECL", "SHW", "PPG", "NEM", "FCX", "NUE", "STLD",
    "CLF", "X", "AA", "CENX",
    "MOS", "CF", "NTR", "FMC",
    "LYB", "DOW", "DD", "CE", "EMN",
    "BLL", "PKG", "IP", "WRK",
    "GLD", "SLV", "GDX", "GDXJ",
]

_US_REALESTATE = [
    "AMT", "PLD", "EQIX", "SPG", "O", "PSA", "DLR", "WELL", "EXR",
    "AVB", "EQR", "ESS", "UDR", "CPT",
    "VNO", "SLG", "BXP", "CUZ",
    "VICI", "MGM", "WYNN", "LVS",
    "IRM", "SBAC", "CCI",
]

_US_UTILITIES = [
    "NEE", "DUK", "SO", "AEP", "EXC", "XEL", "PEG", "WEC", "ED", "ES",
    "PPL", "FE", "EIX", "PCG",
]

_US_ETFS = [
    "SPY", "QQQ", "IWM", "DIA", "VTI", "VOO",
    "XLK", "XLF", "XLE", "XLV", "XLI", "XLB", "XLP", "XLU", "XLRE",
    "GLD", "SLV", "TLT", "HYG", "LQD", "EMB",
    "ARKK", "ARKG", "ARKW",
    "VGT", "SOXX", "SMH",
    "EEM", "EFA", "FXI", "KWEB",
    "EWM",  # iShares MSCI Malaysia ETF
]

# ── S&P 500 ADDITIONS ───────────────────────────────────────────────────────
# Stocks missing from the sector lists above to complete S&P 500 coverage

_SP500_TECH_ADD = [
    "PAYX", "ADP", "IT", "CDW", "GDDY", "TYL", "JNPR", "ZBRA", "FFIV",
    "TDY", "AKAM", "PTC", "NTAP", "STX", "WDC", "HPE", "DELL",
    "EPAM", "CTSH", "GLOB", "GPN", "LDOS",
]

_SP500_COMM_ADD = [
    "CHTR", "FOXA", "NWSA", "NWS", "OMC", "IPG", "LYV",
    "EA", "TTWO", "MTCH", "LUMN", "ZG",
]

_SP500_DISC_ADD = [
    "BKNG", "ORLY", "AZO", "NVR", "PHM", "DHI", "LEN", "TOL",
    "GRMN", "HAS", "MAT", "VFC", "RL", "TPR", "ULTA",
    "BBY", "DG", "DLTR", "TSCO", "POOL", "CVNA", "GPS", "M", "KSS",
    "APTV", "LKQ", "BWA", "WYNN", "LVS",
]

_SP500_STAPLES_ADD = [
    "MKC", "K", "CHD", "CLX", "PRGO", "KMB", "TAP", "MNST",
    "HSY", "CAG", "SJM", "HRL", "CPB", "WBA",
]

_SP500_HEALTH_ADD = [
    "CTLT", "EXAS", "DGX", "LH", "MCK", "CAH", "ABC", "BAX", "STE",
    "XRAY", "VTRS", "OGN", "TECH", "WAT", "PODD", "NTRA", "ILMN",
    "GEHC", "DVA", "HSIC", "RMD", "ALGN", "HOLX",
]

_SP500_FIN_ADD = [
    "ALL", "PGR", "AIG", "HIG", "WRB", "GL", "LNC", "UNM",
    "CINF", "MKL", "FITB", "HBAN", "MTB", "WBS", "STT", "BK",
    "NTRS", "RJF", "TROW", "FDS", "MORN", "NDAQ",
]

_SP500_INDUST_ADD = [
    "TDG", "WAB", "FAST", "NDSN", "MAS", "SWK", "PNR", "GWW",
    "AOS", "RRX", "HEI", "CHRW", "EXPD", "KNX", "FTV",
    "PCAR", "OSK", "WSO", "VRSK", "CPRT",
]

_SP500_ENERGY_ADD = [
    "OKE", "LNG", "BKR", "NOV", "CTRA", "EQT", "TPL",
    "SU", "CVE", "WES",
]

_SP500_MATERIALS_ADD = [
    "IFF", "RPM", "AVY", "SEE", "SON", "MLM", "VMC",
    "IP", "CF", "MOS", "NTR",
]

_SP500_REIT_ADD = [
    "GLPI", "WPC", "NNN", "ARE", "BRX", "KIM", "REG",
    "HST", "RHP", "REXR", "FR", "CUBE", "LSI", "NSA",
]

_SP500_UTIL_ADD = [
    "ETR", "AEE", "AES", "LNT", "CMS", "NI", "EVRG",
    "PNW", "NRG", "AWK", "SRE", "D", "ATO", "CNP",
]

# High-liquidity growth names not in S&P 500 but widely traded
_US_GROWTH_EXTRAS = [
    "PLTR", "CRWD", "DDOG", "NET", "ZS", "SNOW", "APP",
    "COIN", "SQ", "HOOD", "SOFI", "AFRM", "UPST", "MSTR",
    "ARM", "RIVN", "LCID", "XPEV", "NIO", "LI",
    "SHOP", "MELI", "SE", "PDD", "BIDU", "JD",
    "UBER", "LYFT", "DASH", "ABNB",
    "ROKU", "SNAP", "PINS", "SPOT", "RBLX", "U",
    "FTNT", "PANW", "CYBR",
]

# ── COMPLETE S&P 500 + HIGH-LIQUIDITY US UNIVERSE ───────────────────────────
_US_ALL = list(dict.fromkeys(
    # Benchmark ETFs
    ["SPY", "QQQ", "IWM", "DIA", "VTI"] +
    # Sector ETFs
    ["XLK", "XLF", "XLE", "XLV", "XLI", "XLB", "XLP", "XLU", "XLRE", "XLC"] +
    # All sector stocks (existing)
    _US_TECH + _US_COMM_SERVICES + _US_CONSUMER_DISC + _US_CONSUMER_STAPLES +
    _US_HEALTHCARE + _US_FINANCIALS + _US_INDUSTRIALS + _US_ENERGY +
    _US_MATERIALS + _US_REALESTATE + _US_UTILITIES +
    # S&P 500 additions
    _SP500_TECH_ADD + _SP500_COMM_ADD + _SP500_DISC_ADD + _SP500_STAPLES_ADD +
    _SP500_HEALTH_ADD + _SP500_FIN_ADD + _SP500_INDUST_ADD + _SP500_ENERGY_ADD +
    _SP500_MATERIALS_ADD + _SP500_REIT_ADD + _SP500_UTIL_ADD +
    # High-liquidity growth extras
    _US_GROWTH_EXTRAS
))

# ── PER-SCANNER UNIVERSES ───────────────────────────────────────────────────

# Long-term: full US coverage + MY blue chips
_LONGTERM = list(dict.fromkeys(
    _US_ALL +
    _MY_BANKING + _MY_TELECOM + _MY_ENERGY_UTILITIES + _MY_INDUSTRIALS_PLANTATIONS +
    _MY_HEALTHCARE + _MY_TECH_SEMICON + _MY_CONSUMER_RETAIL + _MY_PROPERTY_REIT
))

# Swing: full US market + liquid MY stocks
_SWING = list(dict.fromkeys(
    _US_ALL +
    _MY_BANKING + _MY_TELECOM + _MY_ENERGY_UTILITIES +
    _MY_TECH_SEMICON + _MY_CONSUMER_RETAIL + _MY_INDUSTRIALS_PLANTATIONS +
    _MY_HEALTHCARE + _MY_PROPERTY_REIT
))

# Intraday: full US market + KLCI blue chips
# Note: intraday fetches 5m bars — scan time scales with ticker count.
# Use a custom watchlist in Settings to limit scope for faster daily scans.
_INTRADAY = list(dict.fromkeys(
    _US_ALL +
    # MY blue-chip intraday (KLCI top 30 most liquid)
    ["1155.KL", "1023.KL", "1295.KL", "5347.KL", "5183.KL",
     "6947.KL", "6888.KL", "6012.KL", "4863.KL",
     "5225.KL", "4197.KL", "3182.KL", "4715.KL",
     "1961.KL", "2445.KL", "5398.KL", "8869.KL",
     "0166.KL", "0097.KL", "5819.KL", "1066.KL",
     "1295.KL", "6076.KL", "2836.KL", "5175.KL",
     "5109.KL", "5127.KL", "5235.KL", "6599.KL"]
))

# Options: full US optionable stock universe (MY options market is not liquid enough)
_OPTIONS = list(dict.fromkeys(_US_ALL))

_UNIVERSE_MAP = {
    "longterm": _LONGTERM,
    "swing": _SWING,
    "intraday": _INTRADAY,
    "options": _OPTIONS,
}


# Bursa Malaysia fallback sector map — used when yfinance returns empty sector
MY_SECTOR_MAP: dict = {
    # Banking & Finance
    "1155.KL": "Financial Services", "1023.KL": "Financial Services",
    "1295.KL": "Financial Services", "5819.KL": "Financial Services",
    "1082.KL": "Financial Services", "1066.KL": "Financial Services",
    "1015.KL": "Financial Services", "2488.KL": "Financial Services",
    "5185.KL": "Financial Services", "5258.KL": "Financial Services",
    "1724.KL": "Financial Services",
    # Telecom
    "6947.KL": "Communication Services", "6888.KL": "Communication Services",
    "6012.KL": "Communication Services", "4863.KL": "Communication Services",
    "5031.KL": "Communication Services", "0138.KL": "Technology",
    # Energy / Utilities
    "5347.KL": "Utilities", "5183.KL": "Basic Materials",
    "6033.KL": "Utilities", "5681.KL": "Energy",
    "3816.KL": "Industrials", "7277.KL": "Energy",
    "1619.KL": "Energy", "4677.KL": "Utilities", "3034.KL": "Energy",
    # Industrials / Plantations
    "4197.KL": "Industrials", "2291.KL": "Consumer Defensive",
    "1961.KL": "Consumer Defensive", "2445.KL": "Consumer Defensive",
    "4065.KL": "Consumer Defensive", "5398.KL": "Industrials",
    "3336.KL": "Industrials", "2828.KL": "Industrials",
    "6645.KL": "Basic Materials", "3026.KL": "Industrials",
    "1562.KL": "Industrials", "8869.KL": "Basic Materials",
    # Healthcare
    "5225.KL": "Healthcare", "7113.KL": "Healthcare",
    "5168.KL": "Healthcare", "7084.KL": "Consumer Defensive",
    # Technology / Semicon
    "0166.KL": "Technology", "0097.KL": "Technology",
    "1996.KL": "Technology", "0208.KL": "Technology",
    "3867.KL": "Technology", "5005.KL": "Technology",
    "7204.KL": "Technology", "0127.KL": "Technology",
    "0173.KL": "Technology", "5296.KL": "Technology",
    # Consumer
    "4707.KL": "Consumer Defensive", "6076.KL": "Consumer Defensive",
    "2836.KL": "Consumer Defensive", "5175.KL": "Consumer Cyclical",
    "5248.KL": "Consumer Cyclical", "0101.KL": "Consumer Cyclical",
    "7168.KL": "Financial Services", "1856.KL": "Consumer Defensive",
    # Property / REIT
    "5211.KL": "Real Estate", "8664.KL": "Real Estate",
    "5148.KL": "Real Estate", "5216.KL": "Real Estate",
    "3182.KL": "Consumer Cyclical", "4715.KL": "Consumer Cyclical",
    "5109.KL": "Real Estate", "5127.KL": "Real Estate",
    "5235.KL": "Real Estate", "6599.KL": "Real Estate",
    "5255.KL": "Real Estate", "6742.KL": "Real Estate",
}

MY_INDUSTRY_MAP: dict = {
    "1155.KL": "Banks", "1023.KL": "Banks", "1295.KL": "Banks",
    "5819.KL": "Banks", "1066.KL": "Banks", "1015.KL": "Banks",
    "2488.KL": "Banks", "5185.KL": "Banks", "5258.KL": "Islamic Banking",
    "1724.KL": "Financial Exchanges", "1082.KL": "Diversified Financials",
    "6947.KL": "Telecom Services", "6888.KL": "Telecom Services",
    "6012.KL": "Telecom Services", "4863.KL": "Telecom Services",
    "5031.KL": "Telecom Services",
    "5347.KL": "Electric Utilities", "5183.KL": "Chemicals",
    "6033.KL": "Gas Utilities", "3816.KL": "Marine Shipping",
    "4197.KL": "Conglomerates", "2291.KL": "Agricultural Commodities",
    "1961.KL": "Agricultural Commodities", "2445.KL": "Agricultural Commodities",
    "5398.KL": "Construction & Engineering", "3336.KL": "Construction & Engineering",
    "8869.KL": "Aluminium", "5225.KL": "Healthcare Facilities",
    "7113.KL": "Medical Supplies", "5168.KL": "Medical Supplies",
    "0166.KL": "Semiconductors", "0097.KL": "Semiconductor Equipment",
    "1996.KL": "Semiconductor Equipment", "0208.KL": "Semiconductor Equipment",
    "3867.KL": "Semiconductors", "5005.KL": "Semiconductors",
    "7204.KL": "Semiconductors",
    "4707.KL": "Food Products", "6076.KL": "Beverages", "2836.KL": "Beverages",
    "5175.KL": "Specialty Retail", "5248.KL": "Specialty Retail",
    "3182.KL": "Casinos & Gaming", "4715.KL": "Casinos & Gaming",
    "5109.KL": "REITs", "5127.KL": "REITs", "5235.KL": "REITs",
    "6599.KL": "REITs", "5255.KL": "REITs",
}


def fill_my_sector(ticker: str, data: dict) -> dict:
    """Fill sector/industry from MY_SECTOR_MAP if yfinance returned nothing."""
    if not ticker.endswith(".KL"):
        return data
    if not data.get("sector") or data["sector"] in ("", "Unknown"):
        data["sector"] = MY_SECTOR_MAP.get(ticker, "Malaysia")
    if not data.get("industry") or data["industry"] in ("", "Unknown"):
        data["industry"] = MY_INDUSTRY_MAP.get(ticker, data.get("sector", "Malaysia"))
    return data


def get_universe(scanner_type: str, market: str | None = None) -> list:
    """Default scan universe, filtered to the user's market focus (US by default)."""
    from app.shared.prefs import in_focus, market_focus
    focus = (market or market_focus()).upper()
    if focus == "US" and scanner_type in ("swing", "intraday", "longterm", "us", "predictive"):
        from app.shared.marketdata import universe
        return universe()  # S&P 500 + ETFs by default (Loadout setting), prescreened at scan time
    return [s for s in _UNIVERSE_MAP.get(scanner_type, _SWING) if in_focus(s, focus)]


def get_us_all_universe() -> list:
    """Full US market: S&P 500 constituents + high-liquidity growth names (~550 stocks)."""
    return list(_US_ALL)


def get_universe_breakdown(scanner_type: str) -> dict:
    """Return count by market for display purposes."""
    symbols = get_universe(scanner_type, market="ALL")
    my = [s for s in symbols if s.endswith(".KL")]
    us = [s for s in symbols if not s.endswith(".KL")]
    return {"US": len(us), "MY (Bursa)": len(my), "Total": len(symbols)}
