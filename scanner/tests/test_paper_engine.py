"""Paper-trading engine: sizing, stops, targets, trailing, costs, accounting, persistence."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.paper import engine, runner  # noqa: E402
from app.shared.parallel import clear_cache  # noqa: E402

NO_COST = engine.BotConfig(starting_cash=100_000, slippage_bps=0, commission_per_trade=0)


def row(sym="AAA", score=70, close=100.0, atr=2.0, rsi=55, setup="BREAKOUT", rs=80, dte=None):
    return {"symbol": sym, "total_score": score, "latest_close": close, "atr_14": atr, "rsi_14": rsi,
            "setup_bucket": setup, "rs_rank": rs, "days_to_earnings": dte}


def bar(o, h, l, c):
    return {"Open": o, "High": h, "Low": l, "Close": c}


def opened(cfg=NO_COST, **kw):
    acct = engine.new_account(cfg)
    cands = engine.pick_candidates([row(**kw)], acct)
    engine.process_entries(acct, "d0", cands, {"AAA": kw.get("close", 100.0)})
    return acct


class FilterTests(unittest.TestCase):
    def test_filters(self):
        acct = engine.new_account(engine.BotConfig(starting_cash=100_000))
        rows = [row("OK"), row("LOW", score=50), row("HOT", rsi=80), row("WEAK", rs=20),
                row("EARN", dte=2), row("BAD", setup="REVERSAL_WATCH"), {**row("RISK"), "risk_severity": "HIGH"},
                row("NOATR", atr=None), row("BEST", score=90)]
        self.assertEqual([c["symbol"] for c in engine.pick_candidates(rows, acct)], ["BEST", "OK"])


class SizingTests(unittest.TestCase):
    def test_risk_based_size_and_levels(self):
        acct = opened()
        pos = acct["positions"]["AAA"]
        # risk 1% of 100k = $1,000; stop 2 x ATR = $4/share -> 250 shares, but 15% cap = $15k -> 150
        self.assertEqual(pos["qty"], 150)
        self.assertAlmostEqual(pos["stop"], 96.0)
        self.assertAlmostEqual(pos["target"], 108.0)
        self.assertAlmostEqual(acct["cash"], 100_000 - 150 * 100)

    def test_wide_atr_uses_risk_limit(self):
        acct = opened(atr=10.0)  # $20/share risk -> 50 shares, under the 150-share cap
        self.assertEqual(acct["positions"]["AAA"]["qty"], 50)

    def test_limits_positions_and_cash_buffer(self):
        cfg = engine.BotConfig(starting_cash=100_000, slippage_bps=0, commission_per_trade=0, max_new_per_day=10, max_positions=8)
        acct = engine.new_account(cfg)
        rows = [row(f"S{i}", score=90 - i) for i in range(12)]
        engine.process_entries(acct, "d0", engine.pick_candidates(rows, acct), {f"S{i}": 100.0 for i in range(12)})
        self.assertLessEqual(len(acct["positions"]), 8)
        self.assertGreaterEqual(acct["cash"], 100_000 * cfg.cash_buffer_pct / 100 - 1e-6)


class ExitTests(unittest.TestCase):
    def test_stop_loss(self):
        acct = opened()
        engine.process_exits(acct, "d1", {"AAA": bar(99, 100, 95, 96.5)})
        t = acct["trades"][0]
        self.assertEqual(t["exit_reason"], "stop loss")
        self.assertAlmostEqual(t["pnl"], 150 * (96 - 100))
        self.assertAlmostEqual(acct["cash"], 100_000 + t["pnl"])

    def test_gap_down_fills_at_open(self):
        acct = opened()
        engine.process_exits(acct, "d1", {"AAA": bar(90, 91, 88, 89)})
        self.assertEqual(acct["trades"][0]["exit_reason"], "gap below stop")
        self.assertAlmostEqual(acct["trades"][0]["exit_price"], 90)

    def test_take_profit(self):
        acct = opened()
        engine.process_exits(acct, "d1", {"AAA": bar(101, 109, 100.5, 107)})
        self.assertEqual(acct["trades"][0]["exit_reason"], "take profit")
        self.assertAlmostEqual(acct["trades"][0]["pnl"], 150 * 8)

    def test_trailing_stop_ratchets_and_locks_gain(self):
        acct = opened()
        engine.process_exits(acct, "d1", {"AAA": bar(100, 107, 100, 107)})  # close 107 -> stop 107-5 = 102
        self.assertAlmostEqual(acct["positions"]["AAA"]["stop"], 102)
        engine.process_exits(acct, "d2", {"AAA": bar(105, 105, 101, 103)})
        t = acct["trades"][0]
        self.assertEqual(t["exit_reason"], "trailing stop")
        self.assertGreater(t["pnl"], 0)

    def test_time_and_score_exits(self):
        acct = opened(cfg=engine.BotConfig(starting_cash=100_000, slippage_bps=0, commission_per_trade=0, max_hold_days=2))
        engine.process_exits(acct, "d1", {"AAA": bar(100, 101, 99, 100)})
        engine.process_exits(acct, "d2", {"AAA": bar(100, 101, 99, 100)})
        self.assertTrue(acct["trades"][0]["exit_reason"].startswith("time stop"))
        acct = opened()
        engine.process_exits(acct, "d1", {"AAA": bar(100, 101, 99, 100)}, {"AAA": 30})
        self.assertTrue(acct["trades"][0]["exit_reason"].startswith("score fell"))

    def test_costs_reduce_pnl(self):
        cfg = engine.BotConfig(starting_cash=100_000, slippage_bps=10, commission_per_trade=1)
        acct = opened(cfg=cfg)
        engine.process_exits(acct, "d1", {"AAA": bar(100, 100.5, 99.5, 100)}, {"AAA": 30})
        self.assertLess(acct["trades"][0]["pnl"], 0)  # flat price, costs only


class AccountingTests(unittest.TestCase):
    def test_equity_and_stats(self):
        acct = opened()
        engine.record_equity(acct, "d0", {"AAA": 100.0}, 500.0)
        engine.process_exits(acct, "d1", {"AAA": bar(101, 109, 100.5, 107)})
        engine.record_equity(acct, "d1", {}, 510.0)
        s = engine.stats(acct)
        self.assertAlmostEqual(s["pnl"], 1200)
        self.assertAlmostEqual(s["benchmark_return_pct"], 2.0)
        self.assertEqual(s["win_rate_pct"], 100)
        self.assertEqual(s["trades"], 1)

    def test_save_load_roundtrip(self):
        acct = opened()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "paper", "account.json")
            runner.save_account(acct, path)
            self.assertEqual(runner.load_account(path)["positions"]["AAA"]["qty"], 150)


class LiveStepTests(unittest.TestCase):
    def test_live_step_opens_then_is_idempotent(self):
        import pandas as pd
        from fakes import FakeYahoo
        clear_cache()
        fake = FakeYahoo()
        swing = pd.DataFrame([row(f"L{i}", score=80 - i) for i in range(6)])
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.object(runner, "ACCOUNT_PATH", os.path.join(d, "a.json")), \
             mock.patch("app.shared.data_sources.get_daily_history", fake.daily), \
             mock.patch.dict(os.environ, {"FINVISION_MARKET": "US"}):
            acct, msgs = runner.run_live_step(swing_df=swing)
            self.assertEqual(len(acct["positions"]), 3)          # max_new_per_day
            self.assertEqual(len(acct["equity_curve"]), 1)
            again, msgs2 = runner.run_live_step(swing_df=swing)
            self.assertIn("Already up to date", msgs2[-1])
            self.assertEqual(len(again["positions"]), 3)

    def test_live_step_without_scan(self):
        import pandas as pd
        with tempfile.TemporaryDirectory() as d, mock.patch.object(runner, "ACCOUNT_PATH", os.path.join(d, "a.json")):
            _, msgs = runner.run_live_step(swing_df=pd.DataFrame())
        self.assertIn("Run a Swing scan", msgs[0])


class ReplayTests(unittest.TestCase):
    def test_replay_runs_offline(self):
        from fakes import FakeYahoo
        clear_cache()
        fake = FakeYahoo()
        with mock.patch("app.shared.data_sources.get_daily_history", fake.daily):
            acct = runner.run_replay([f"R{i}" for i in range(12)], days=15)
        self.assertEqual(len(acct["equity_curve"]), 15)
        s = engine.stats(acct)
        recon = acct["cash"] + sum(p["qty"] * p["last_price"] for p in acct["positions"].values())
        self.assertAlmostEqual(s["equity"], recon, places=1)


if __name__ == "__main__":
    unittest.main()
