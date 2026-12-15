"""Parallel scanning: same results as serial, faster, and failures are reported."""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd  # noqa: E402

from fakes import FakeYahoo  # noqa: E402
from app.shared import parallel  # noqa: E402
from app.shared.parallel import parallel_map, ttl_cache, clear_cache, get_report  # noqa: E402

TICKERS = [f"T{i:02d}" for i in range(24)]


def _swing_scan(fake, workers):
    from app.swing import scanner as swing
    with mock.patch.object(swing, "get_daily_history", fake.daily), \
         mock.patch("app.shared.events.get_earnings_date", fake.earnings), \
         mock.patch.dict(os.environ, {"FINVISION_WORKERS": str(workers)}):
        return swing.run_scan(TICKERS, _swing_mode())


def _swing_mode():
    from app.swing.config import DEFAULT_MODE
    return DEFAULT_MODE


class ParallelMapTests(unittest.TestCase):
    def test_preserves_order_and_reports(self):
        def fn(x):
            if x == 3:
                raise ValueError("bad")
            return None if x == 5 else x * 10

        seen = []
        out, rep = parallel_map(fn, range(8), lambda d, n, lab: seen.append(d), max_workers=4)
        self.assertEqual(out, [0, 10, 20, 40, 60, 70])
        self.assertEqual(rep.empty, ["5"])
        self.assertIn("3", rep.failed)
        self.assertEqual(sorted(seen), list(range(0, 8)))

    def test_empty_input(self):
        out, rep = parallel_map(lambda x: x, [])
        self.assertEqual(out, [])
        self.assertEqual(rep.total, 0)


class TtlCacheTests(unittest.TestCase):
    def setUp(self):
        clear_cache()

    def test_caches_and_copies(self):
        calls = []

        @ttl_cache(60)
        def load(sym, opts=None):
            calls.append(sym)
            return pd.DataFrame({"x": [1, 2]})

        a = load("AAPL", opts={"dte": 30})
        a["x"] = 99  # caller mutation must not poison the cache
        b = load("AAPL", opts={"dte": 30})
        self.assertEqual(calls, ["AAPL"])
        self.assertEqual(b["x"].tolist(), [1, 2])

    def test_failures_not_cached(self):
        calls = []

        @ttl_cache(60)
        def load(sym):
            calls.append(sym)
            return {"ticker": sym, "current_price": None}

        load("X"); load("X")
        self.assertEqual(len(calls), 2)

    def test_disable_with_env(self):
        calls = []

        @ttl_cache(60)
        def load(sym):
            calls.append(sym)
            return [1]

        with mock.patch.dict(os.environ, {"FINVISION_CACHE_TTL": "0"}):
            load("A"); load("A")
        self.assertEqual(len(calls), 2)


class SwingScanTests(unittest.TestCase):
    def setUp(self):
        clear_cache()

    def test_parallel_matches_serial_and_is_faster(self):
        fake = FakeYahoo(latency=0.05)
        t0 = time.time(); serial = _swing_scan(fake, 1); t_serial = time.time() - t0
        t0 = time.time(); par = _swing_scan(fake, 8); t_par = time.time() - t0

        self.assertEqual(len(serial), len(TICKERS))
        cols = ["symbol", "total_score", "setup_bucket"]
        pd.testing.assert_frame_equal(serial[cols], par[cols])
        self.assertLess(t_par, t_serial / 3, f"serial {t_serial:.2f}s vs parallel {t_par:.2f}s")
        print(f"\n  swing scan, 24 tickers @50ms: serial {t_serial:.2f}s -> parallel {t_par:.2f}s")

    def test_failures_surface_in_report(self):
        fake = FakeYahoo(missing=("T01",), boom=("T02",))
        df = _swing_scan(fake, 4)
        rep = get_report(df)
        self.assertIsNotNone(rep)
        self.assertEqual(len(df), len(TICKERS) - 2)
        self.assertEqual(rep["empty"], ["T01"])           # no data
        self.assertIn("simulated Yahoo failure", rep["failed"]["T02"])  # error with reason


if __name__ == "__main__":
    unittest.main()
