"""Offline stand-ins for Yahoo Finance so tests never touch the network."""
from __future__ import annotations

import os as _os
_os.environ.setdefault("FINVISION_NO_PRESCREEN", "1")  # scanner tests patch per-symbol fetchers

import hashlib
import time

import numpy as np
import pandas as pd


def seed_for(symbol: str) -> int:
    return int(hashlib.md5(symbol.encode()).hexdigest()[:8], 16)


def fake_ohlcv(symbol: str, bars: int = 400, end: str = "2026-12-14") -> pd.DataFrame:
    """Deterministic random-walk OHLCV history for ``symbol``."""
    rng = np.random.default_rng(seed_for(symbol))
    drift = rng.uniform(-0.0005, 0.0015)
    rets = rng.normal(drift, 0.018, bars)
    close = 50 * np.exp(np.cumsum(rets)) + 5
    open_ = close * (1 + rng.normal(0, 0.004, bars))
    high = np.maximum(open_, close) * (1 + rng.uniform(0, 0.012, bars))
    low = np.minimum(open_, close) * (1 - rng.uniform(0, 0.012, bars))
    vol = rng.integers(800_000, 6_000_000, bars).astype(float)
    idx = pd.bdate_range(end=end, periods=bars, name="Date")
    return pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol}, index=idx
    )


class FakeYahoo:
    """Patch target for app.shared.data_sources functions, with optional latency."""

    def __init__(self, latency: float = 0.0, missing: tuple[str, ...] = (), boom: tuple[str, ...] = ()):
        self.latency = latency
        self.missing = set(missing)
        self.boom = set(boom)
        self.calls = 0

    def daily(self, symbol: str, period: str = "400d") -> pd.DataFrame:
        self.calls += 1
        time.sleep(self.latency)
        if symbol in self.boom:
            raise ConnectionError(f"simulated Yahoo failure for {symbol}")
        if symbol in self.missing:
            return pd.DataFrame()
        return fake_ohlcv(symbol)

    @staticmethod
    def earnings(symbol: str):
        return None, None

    @staticmethod
    def info(symbol: str) -> dict:
        return {"shortName": symbol, "sector": "Technology", "marketCap": 1e11}
