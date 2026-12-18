"""Universe, bulk download store, liquidity prescreen and disk cache."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["FINVISION_OFFLINE"] = "1"

from app.shared import marketdata as md  # noqa: E402
from tests.fakes import fake_ohlcv  # noqa: E402


class FakeYF:
    """Stands in for yfinance.Ticker; counts history() calls."""
    def __init__(self, thin=(), cheap=()):
        self.calls = 0
        self.thin, self.cheap = set(thin), set(cheap)

    def __call__(self, sym, *a, **k):
        outer = self

        class T:
            def history(self, period="2y", **kw):
                outer.calls += 1
                df = fake_ohlcv(sym)
                if sym in outer.thin:
                    df["Volume"] = 1000.0
                if sym in outer.cheap:
                    df[["Open", "High", "Low", "Close"]] = 2.0
                return df
        return T()


class UniverseTests(unittest.TestCase):
    def test_bundled_lists(self):
        sp = md.universe("sp500")
        etf = md.universe("etf")
        both = md.universe("sp500_etf")
        self.assertGreater(len(sp), 490)
        self.assertIn("SPY", etf)
        self.assertIn("BRK-B", sp)  # Yahoo-style class shares
        self.assertEqual(len(both), len(set(sp) | set(etf)))
        self.assertFalse(any(s.endswith(".KL") for s in both))


class StoreAndPrescreenTests(unittest.TestCase):
    def setUp(self):
        md._STORE.clear()

    def test_bulk_fetch_feeds_daily_history(self):
        fake = FakeYF()
        syms = [f"T{i}" for i in range(250)]
        seen = []
        with mock.patch("yfinance.Ticker", fake):
            self.assertEqual(md.prime_daily(syms, progress_cb=lambda i, n, lab: seen.append((i, n))), 250)
        self.assertEqual(fake.calls, 250)
        self.assertEqual(seen[-1], (249, 250))  # progress reaches the end
        from app.shared.data_sources import get_daily_history
        with mock.patch("yfinance.Ticker", side_effect=AssertionError("should not hit Yahoo")):
            df = get_daily_history("T7", period="60d")
        full = fake_ohlcv("T7")
        expect = int((full.index >= md._period_start("60d").tz_localize(None).normalize()).sum())
        self.assertLessEqual(abs(len(df) - expect), 1)  # the store slices to the requested period
        self.assertLess(len(df), len(full))
        # a second prime is a no-op while fresh
        with mock.patch("yfinance.Ticker", fake):
            md.prime_daily(syms)
        self.assertEqual(fake.calls, 250)

    def test_prescreen_drops_illiquid_and_penny(self):
        fake = FakeYF(thin={"THIN"}, cheap={"PENNY"})
        with mock.patch("yfinance.Ticker", fake), \
             mock.patch.object(md, "filters", return_value=dict(md.DEFAULT_FILTERS)):
            kept, summary = md.prescreen(["AAA", "BBB", "THIN", "PENNY"])
        self.assertEqual(sorted(kept), ["AAA", "BBB"])
        self.assertEqual(summary["dropped"]["dollar_vol"], 1)
        self.assertEqual(summary["dropped"]["price"], 1)

    def test_rel_volume_filter(self):
        df = fake_ohlcv("X")
        liq = md.liquidity(df)
        self.assertGreater(liq["rel_vol"], 0)
        with mock.patch("yfinance.Ticker", FakeYF()):
            kept, _ = md.prescreen(["X"], f={"min_rel_vol": 50})
        self.assertEqual(kept, [])

    def test_stale_store_is_ignored(self):
        md.put_store("OLD", fake_ohlcv("OLD"))
        md._STORE["OLD"] = (time.time() - md.STORE_TTL - 1, md._STORE["OLD"][1])
        self.assertIsNone(md.from_store("OLD", "60d"))


class DiskCacheTests(unittest.TestCase):
    def test_caches_success_not_failure(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(md, "CACHE_DIR", d):
            calls = []

            @md.disk_cache("t", 1)
            def get_earnings_date(sym):
                calls.append(sym)
                return ("2027-01-30", 44) if sym == "OK" else (None, None)

            self.assertEqual(get_earnings_date("OK"), ("2027-01-30", 44))
            self.assertEqual(get_earnings_date("OK"), ("2027-01-30", 44))
            get_earnings_date("NONE"); get_earnings_date("NONE")
            self.assertEqual(calls, ["OK", "NONE", "NONE"])


if __name__ == "__main__":
    unittest.main()
