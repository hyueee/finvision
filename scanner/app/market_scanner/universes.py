import os
import requests
import pandas as pd
import logging
from app.market_scanner.config import US_CACHE, MY_CACHE, CACHE_DIR

log = logging.getLogger(__name__)


# --- US Universe ---
def fetch_us_universe() -> pd.DataFrame:
    """
    Try to download US tickers from NASDAQ FTP.
    Returns DataFrame with columns: ticker, name, market_cap_approx, exchange, type
    Falls back to cache if download fails.
    Falls back to a curated seed list if no cache exists.
    """
    url = "https://ftp.nasdaqtrader.com/dynamic/SymDir/nasdaqtraded.txt"
    try:
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        lines = resp.text.splitlines()
        # Format: fields separated by |
        # Header line first, then data, then trailing file-creation line
        header = [h.strip() for h in lines[0].split("|")]
        records = []
        for line in lines[1:]:
            parts = line.split("|")
            if len(parts) < len(header):
                continue
            row = dict(zip(header, parts))
            sym = row.get("NASDAQ Symbol", "").strip()
            # exclude test symbols, ETFs optionally, warrant symbols
            if not sym or len(sym) > 5 or any(c in sym for c in ["$", "^", "."]):
                continue
            listed = row.get("Listing Exchange", "").strip()
            if listed not in ("Q", "N", "A", "P", "Z", ""):
                continue
            records.append({
                "ticker": sym,
                "name":   row.get("Security Name", "").strip(),
                "exchange": listed,
                "is_etf": row.get("ETF", "N").strip() == "Y",
                "market": "US",
            })
        df = pd.DataFrame(records)
        _save_cache(df, US_CACHE)
        log.info(f"Fetched {len(df)} US tickers from NASDAQ FTP.")
        return df
    except Exception as e:
        log.warning(f"US universe fetch failed: {e}. Falling back to cache.")
        return _load_cache(US_CACHE, _us_seed())


def _us_seed() -> pd.DataFrame:
    """Curated 400-ticker US seed list when all fetches fail."""
    tickers = [
        "AAPL","MSFT","NVDA","GOOGL","META","AMZN","TSLA","AVGO","AMD","INTC",
        "QCOM","MU","TXN","AMAT","LRCX","KLAC","SNPS","CDNS","MRVL","ON",
        "CRM","NOW","ADBE","ORCL","IBM","CSCO","ACN","FTNT","PANW","CRWD",
        "ZS","DDOG","NET","SNOW","PLTR","HUBS","WDAY","VEEV","MDB","CFLT",
        "TTD","SHOP","MELI","SE","UBER","DASH","ABNB","BKNG","LYFT","RBLX",
        "SNAP","PINS","NFLX","DIS","CMCSA","VZ","T","TMUS","WBD","SPOT",
        "JPM","BAC","WFC","GS","MS","C","USB","PNC","TFC","BLK",
        "SPGI","MCO","CME","ICE","V","MA","AXP","COF","SYF","SCHW",
        "COIN","SQ","PYPL","HOOD","SOFI","AFRM","UPST","BRK-B",
        "BX","KKR","APO","CG","ARES",
        "JNJ","UNH","PFE","MRK","ABT","TMO","DHR","LLY","ABBV","AMGN",
        "GILD","REGN","VRTX","ISRG","SYK","MDT","BMY","HCA","CVS","CI",
        "ZTS","DXCM","BIIB","MRNA","BNTX",
        "WMT","COST","TGT","HD","LOW","NKE","SBUX","MCD","YUM",
        "CMG","DPZ","LULU","TJX","ROST","F","GM","RIVN",
        "PG","KO","PEP","MO","PM","EL","CL","GIS","KHC","STZ",
        "XOM","CVX","COP","EOG","OXY","SLB","HAL","PSX","VLO","MPC",
        "CAT","DE","HON","GE","RTX","LMT","BA","NOC","GD","UPS",
        "FDX","ODFL","WM","CTAS","VRSK","EMR","ROK","PH",
        "LIN","APD","ECL","SHW","NEM","FCX","NUE","STLD",
        "AMT","PLD","EQIX","SPG","O","PSA","DLR","WELL","EXR",
        "NEE","DUK","SO","AEP","EXC","XEL","PEG","WEC",
        "SPY","QQQ","IWM","DIA","GLD","SLV","TLT","HYG","XLK","XLF",
        "XLE","XLV","XLI","XLB","XLP","XLU","XLRE","ARKK","SOXX","SMH",
    ]
    return pd.DataFrame({
        "ticker": tickers,
        "name": tickers,
        "exchange": "US",
        "is_etf": False,
        "market": "US",
    })


# --- MY Universe ---
def fetch_my_universe() -> pd.DataFrame:
    """
    Bursa Malaysia tickers use XXXXXX.KL suffix in yfinance.
    No reliable free API; use comprehensive hardcoded list + cache.
    """
    try:
        cached = _load_cache(MY_CACHE, None)
        if cached is not None and not cached.empty:
            return cached
    except Exception:
        pass
    df = _my_seed()
    _save_cache(df, MY_CACHE)
    return df


def _my_seed() -> pd.DataFrame:
    tickers = [
        # Banking
        "1155.KL","1023.KL","1295.KL","5819.KL","1082.KL","1066.KL","1015.KL",
        "2488.KL","5185.KL","5258.KL","1724.KL",
        # Telecom
        "6947.KL","6888.KL","6012.KL","4863.KL","5031.KL","0138.KL",
        # Energy / Utilities
        "5347.KL","5183.KL","6033.KL","5681.KL","3816.KL","7277.KL",
        "1619.KL","4677.KL","3034.KL",
        # Plantations / Industrials
        "4197.KL","2291.KL","1961.KL","2445.KL","4065.KL","5398.KL",
        "3336.KL","2828.KL","6645.KL","3026.KL","1562.KL",
        # Healthcare / Gloves
        "5225.KL","7113.KL","5168.KL","7084.KL",
        # Technology / Semicon
        "0166.KL","0097.KL","1996.KL","0208.KL","3867.KL","5005.KL",
        "7204.KL","0127.KL","0173.KL","5296.KL",
        # Consumer / Retail
        "4707.KL","6076.KL","2836.KL","5175.KL","5248.KL","0101.KL",
        "7168.KL","1856.KL",
        # Property / REIT
        "5211.KL","8664.KL","5148.KL","5216.KL","3182.KL","4715.KL",
        "5109.KL","5127.KL","5235.KL","6599.KL","5255.KL",
        # Genting / Others
        "8869.KL","6742.KL",
    ]
    return pd.DataFrame({
        "ticker": tickers,
        "name": tickers,
        "exchange": "KLSE",
        "is_etf": False,
        "market": "MY",
    })


def get_universe(market_mode: str = "BOTH", refresh: bool = False) -> pd.DataFrame:
    """Return combined universe DataFrame."""
    dfs = []
    if market_mode in ("US", "BOTH"):
        if refresh or not os.path.exists(US_CACHE):
            dfs.append(fetch_us_universe())
        else:
            dfs.append(_load_cache(US_CACHE, _us_seed()))
    if market_mode in ("MY", "BOTH"):
        if refresh or not os.path.exists(MY_CACHE):
            dfs.append(fetch_my_universe())
        else:
            dfs.append(_load_cache(MY_CACHE, _my_seed()))
    if not dfs:
        return pd.DataFrame()
    result = pd.concat(dfs, ignore_index=True)
    result = result.drop_duplicates(subset=["ticker"])
    return result


def _save_cache(df: pd.DataFrame, path: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    df.to_csv(path, index=False)


def _load_cache(path: str, fallback) -> pd.DataFrame:
    if path and os.path.exists(path):
        try:
            return pd.read_csv(path)
        except Exception:
            pass
    return fallback if fallback is not None else pd.DataFrame()
