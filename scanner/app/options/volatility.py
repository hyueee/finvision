# IV rank and percentile layer — placeholder for future Polygon/Alpaca integration.
# Returns None values; downstream code must handle None gracefully.

def get_iv_stats(symbol: str) -> dict:
    return {
        "iv_rank": None,
        "iv_percentile": None,
    }
