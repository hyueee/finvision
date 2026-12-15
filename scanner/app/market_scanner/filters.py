import pandas as pd
import logging
from app.market_scanner.utils import safe_float
from app.market_scanner.config import (
    US_MIN_PRICE, US_MIN_AVG_VOL, US_MIN_MCAP, US_MIN_HISTORY_DAYS,
    MY_MIN_PRICE, MY_MIN_AVG_VOL, MY_MIN_MCAP, MY_MIN_HISTORY_DAYS,
)

log = logging.getLogger(__name__)


def is_valid_ticker(data: dict, market: str) -> bool:
    """
    Return True if a ticker's data passes all minimum filters for its market.
    """
    market = str(market).upper()
    if market == "US":
        min_price   = US_MIN_PRICE
        min_vol     = US_MIN_AVG_VOL
        min_mcap    = US_MIN_MCAP
    elif market == "MY":
        min_price   = MY_MIN_PRICE
        min_vol     = MY_MIN_AVG_VOL
        min_mcap    = MY_MIN_MCAP
    else:
        # Default to US thresholds for unknown markets
        min_price   = US_MIN_PRICE
        min_vol     = US_MIN_AVG_VOL
        min_mcap    = US_MIN_MCAP

    current_price = safe_float(data.get("current_price"))
    avg_volume    = safe_float(data.get("avg_volume_20d") or data.get("avg_volume_50d"))
    market_cap    = safe_float(data.get("market_cap"))

    if current_price is None or current_price < min_price:
        return False
    if avg_volume is None or avg_volume < min_vol:
        return False
    if market_cap is None or market_cap < min_mcap:
        return False

    return True


def filter_universe(df: pd.DataFrame, ticker_data: pd.DataFrame) -> pd.DataFrame:
    """
    Apply per-market minimum filters (price, volume, market cap) to the scanned results.
    Returns only rows passing all applicable filters.

    Args:
        df: universe DataFrame with at least 'ticker' and 'market' columns
        ticker_data: scanned data DataFrame with all fetched metrics

    Returns:
        Filtered DataFrame of ticker_data rows that pass all market-specific filters
    """
    if ticker_data.empty:
        return ticker_data

    # Ensure market column is available in ticker_data
    if "market" not in ticker_data.columns:
        if "market" in df.columns:
            market_map = df.set_index("ticker")["market"].to_dict()
            ticker_data = ticker_data.copy()
            ticker_data["market"] = ticker_data["ticker"].map(market_map).fillna("US")
        else:
            ticker_data = ticker_data.copy()
            ticker_data["market"] = "US"

    valid_mask = ticker_data.apply(
        lambda row: is_valid_ticker(row.to_dict(), row.get("market", "US")),
        axis=1,
    )

    filtered = ticker_data[valid_mask].copy()
    log.info(
        f"filter_universe: {len(ticker_data)} rows in → {len(filtered)} rows out "
        f"({len(ticker_data) - len(filtered)} removed)"
    )
    return filtered.reset_index(drop=True)
