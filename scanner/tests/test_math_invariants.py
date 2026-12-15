"""Known-answer and invariant tests for options payoff/probability and Kelly sizing."""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.options_workstation.payoff import contracts_for_risk, payoff_profile  # noqa: E402
from app.options_workstation.probability import _probability_above, strategy_probability  # noqa: E402
from app.quant.kelly import compute_kelly  # noqa: E402


def leg(action, kind, strike, bid, ask, dte=30):
    return {"action": action, "option_type": kind, "strike": strike, "bid": bid, "ask": ask, "dte": dte}


class PayoffTests(unittest.TestCase):
    def test_long_call(self):
        p = payoff_profile([leg("BUY", "CALL", 100, 4.9, 5.1)], 100)
        self.assertTrue(p["available"])
        self.assertAlmostEqual(p["max_loss"], 500.0, places=2)          # premium x 100
        self.assertEqual(len(p["break_evens"]), 1)
        self.assertAlmostEqual(p["break_evens"][0], 105.0, delta=0.1)   # strike + premium
        self.assertAlmostEqual(p["pnl_at_spot"], -500.0, delta=0.5)

    def test_bull_call_spread_is_bounded(self):
        legs = [leg("BUY", "CALL", 100, 5.9, 6.1), leg("SELL", "CALL", 110, 1.9, 2.1)]
        p = payoff_profile(legs, 100)
        debit = 6.0 - 2.0
        self.assertAlmostEqual(p["max_loss"], debit * 100, places=1)
        self.assertAlmostEqual(p["max_profit"], (10 - debit) * 100, places=1)
        self.assertAlmostEqual(p["break_evens"][0], 100 + debit, delta=0.1)

    def test_short_put_unbounded_side_and_risk_sizing(self):
        p = payoff_profile([leg("SELL", "PUT", 95, 1.95, 2.05)], 100)
        self.assertAlmostEqual(p["max_profit"], 200.0, places=1)
        self.assertGreater(p["max_loss"], 0)
        self.assertEqual(contracts_for_risk(450.0, 1000.0), 2)
        self.assertIsNone(contracts_for_risk(None, 1000.0))
        self.assertIsNone(contracts_for_risk(float("inf"), 1000.0))

    def test_insufficient_data(self):
        self.assertFalse(payoff_profile([], 100)["available"])
        self.assertFalse(payoff_profile([leg("BUY", "CALL", 100, 1, 1)], 0)["available"])


class ProbabilityTests(unittest.TestCase):
    def test_atm_slightly_below_half_and_monotonic(self):
        p_atm = _probability_above(100, 100, 0.3, 30)
        self.assertLess(p_atm, 0.5)          # lognormal drift term
        self.assertGreater(p_atm, 0.45)
        self.assertGreater(_probability_above(100, 90, 0.3, 30), p_atm)
        self.assertLess(_probability_above(100, 110, 0.3, 30), p_atm)

    def test_more_time_or_vol_moves_otm_toward_half(self):
        near = _probability_above(100, 120, 0.3, 10)
        far = _probability_above(100, 120, 0.3, 180)
        self.assertGreater(far, near)

    def test_invalid_inputs(self):
        for args in [(0, 100, .3, 30), (100, 0, .3, 30), (100, 100, 0, 30), (100, 100, .3, 0)]:
            self.assertIsNone(_probability_above(*args))

    def test_iron_condor_probability_is_between_shorts(self):
        legs = [leg("SELL", "PUT", 90, 1, 1.1), leg("BUY", "PUT", 85, .4, .5),
                leg("SELL", "CALL", 110, 1, 1.1), leg("BUY", "CALL", 115, .4, .5)]
        r = strategy_probability(legs, 100, 0.25)
        expected = (_probability_above(100, 90, .25, 30) - _probability_above(100, 110, .25, 30)) * 100
        self.assertAlmostEqual(r["probability"], round(expected, 1))
        self.assertIn("between", r["condition"])

    def test_complementary_short_call_vs_long_call(self):
        sc = strategy_probability([leg("SELL", "CALL", 105, 1, 1)], 100, 0.3)["probability"]
        lc = strategy_probability([leg("BUY", "CALL", 105, 1, 1)], 100, 0.3)["probability"]
        self.assertAlmostEqual(sc + lc, 100.0, delta=0.11)


class KellyTests(unittest.TestCase):
    def test_known_answer(self):
        # 60% win rate, 1:1 payoff -> full Kelly = 0.2
        k = compute_kelly(0.6, 2.0, 2.0)
        self.assertAlmostEqual(k["full_kelly_pct"], 20.0, places=2)
        self.assertAlmostEqual(k["half_kelly_pct"], 10.0, places=2)
        self.assertTrue(k["has_edge"])

    def test_no_edge(self):
        k = compute_kelly(0.4, 1.0, 1.0)
        values = [v for v in k.values() if isinstance(v, (int, float))]
        self.assertTrue(all(math.isfinite(v) for v in values))
        self.assertFalse(k["has_edge"])
        self.assertEqual(k["suggested_pct"], 0)


if __name__ == "__main__":
    unittest.main()
