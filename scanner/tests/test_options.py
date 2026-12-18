"""Options v2: delta, volatility filter, spread selection, realistic fills, spread lifecycle, learning after each trade."""
import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.live import learning, options as O  # noqa: E402
from app.live.brokers import Account, Broker, LocalBroker, Position  # noqa: E402


def chain_for(spot=100.0, dte=30, iv=0.30, kind="C", expiry="2027-01-15"):
    """Synthetic chain priced off intrinsic + a smooth time value, 1-wide strikes."""
    rows = []
    for k in np.arange(spot - 10, spot + 11, 1.0):
        intrinsic = max(0.0, spot - k) if kind == "C" else max(0.0, k - spot)
        tv = 2.5 * np.exp(-abs(k - spot) / 6)
        mid = round(intrinsic + tv, 2)
        code = f"XYZ{expiry[2:4]}{expiry[5:7]}{expiry[8:10]}{kind}{int(k * 1000):08d}"
        rows.append({"code": code, "underlying": "XYZ", "type": kind, "strike": float(k), "expiry": expiry, "dte": dte,
                     "bid": round(mid - 0.05, 2), "ask": round(mid + 0.05, 2), "mid": mid, "iv": iv, "oi": 500, "volume": 100})
    return O.enrich(rows, spot)


class MathTests(unittest.TestCase):
    def test_delta(self):
        self.assertAlmostEqual(O.bs_delta(100, 100, 30, 0.3, "C"), 0.53, delta=0.03)
        self.assertLess(O.bs_delta(100, 110, 30, 0.3, "C"), 0.2)
        self.assertAlmostEqual(O.bs_delta(100, 100, 30, 0.3, "P"), -0.47, delta=0.03)

    def test_fill_price_crosses_quarter_spread(self):
        o = {"bid": 1.0, "ask": 1.4, "mid": 1.2}
        self.assertEqual(O.fill_price(o, "BUY"), 1.3)
        self.assertEqual(O.fill_price(o, "SELL"), 1.1)

    def test_vol_check(self):
        ch = chain_for(iv=0.60)
        ok, why = O.vol_check(ch, 100, 0.25, 1.5, None, 30)
        self.assertFalse(ok)
        self.assertIn("expensive", why)
        ok, why = O.vol_check(chain_for(iv=0.30), 100, 0.25, 1.5, 10, 30)
        self.assertFalse(ok)
        self.assertIn("earnings", why)
        self.assertTrue(O.vol_check(chain_for(iv=0.30), 100, 0.25, 1.5, 60, 30)[0])

    def test_hist_vol(self):
        c = 100 * np.exp(np.cumsum(np.full(30, 0.01)))
        self.assertAlmostEqual(O.hist_vol(c), 0.0, places=6)

    def test_spread_fits_budget_and_pays(self):
        ch = chain_for()
        sp = O.pick_spread(ch, "C", target_price=104, min_dte=14, max_dte=45, budget=300)
        self.assertIsNotNone(sp)
        self.assertGreaterEqual(sp["short"]["strike"], 104)
        self.assertLessEqual(sp["max_loss"], 300)
        self.assertGreaterEqual(sp["reward_risk"], 1.0)
        self.assertTrue(0.5 <= sp["long"]["adelta"] <= 0.7)
        single = O.pick_single(ch, "C", 14, 45, budget=300)
        self.assertIsNotNone(single)
        self.assertLess(sp["max_loss"], O.fill_price(single, "BUY") * 100 * 1.6)

    def test_put_spread(self):
        sp = O.pick_spread(chain_for(kind="P"), "P", target_price=96, min_dte=14, max_dte=45, budget=300)
        self.assertIsNotNone(sp)
        self.assertLessEqual(sp["short"]["strike"], 96)
        self.assertLess(sp["short"]["strike"], sp["long"]["strike"])

    def test_nothing_when_budget_too_small(self):
        self.assertIsNone(O.pick_spread(chain_for(), "C", 104, 14, 45, budget=20))


class LocalSpreadTests(unittest.TestCase):
    def test_open_and_close_spread_on_simulator(self):
        with tempfile.TemporaryDirectory() as d:
            b = LocalBroker(5000, path=os.path.join(d, "a.json"))
            self.assertTrue(b.buy("XYZ270115C00100000", 2, 3.00, kind="option", underlying="XYZ")["ok"])
            self.assertTrue(b.sell("XYZ270115C00105000", 2, 1.20, kind="option", underlying="XYZ")["ok"])  # sell to open
            st = b.state["positions"]
            self.assertEqual(st["XYZ270115C00100000"]["qty"], 2)
            self.assertEqual(st["XYZ270115C00105000"]["qty"], -2)
            debit_cash = 5000 - (3.00 - 1.20) * 200 - 4 * 0.65
            self.assertAlmostEqual(b.state["cash"], debit_cash, places=2)
            b.sell("XYZ270115C00100000", 2, 4.50, kind="option")
            b.buy("XYZ270115C00105000", 2, 1.80, kind="option", underlying="XYZ")  # buy to close
            self.assertEqual(b.state["positions"], {})
            self.assertAlmostEqual(b.state["cash"], 5000 + ((4.5 - 1.8) - 1.8) * 200 - 8 * 0.65, places=2)


class FakeOptBroker(Broker):
    name = "fake"

    def __init__(self):
        self.cash = 5000.0
        self.pos: dict[str, Position] = {}
        self.chain = chain_for()
        self.q = {o["code"]: dict(o) for o in self.chain}
        self.spot = 100.0
        self.fills = []

    def account(self):
        return Account(self.cash, self.cash, self.cash)

    def positions(self):
        for p in self.pos.values():
            if p.symbol in self.q:
                p.price = self.q[p.symbol]["mid"]
        return list(self.pos.values())

    def quotes(self, symbols):
        return {s: {"price": self.spot, "prev_close": 99, "change_pct": 1.0} for s in symbols}

    def option_chain(self, sym, a=0, b=99):
        return [dict(o) for o in self.chain]

    def option_quotes(self, codes):
        return {c: self.q[c] for c in codes if c in self.q}

    def buy(self, symbol, qty, price_hint, kind="stock", underlying="", reason=""):
        p = self.pos.get(symbol)
        if p and p.qty < 0:
            p.qty += qty
            if p.qty == 0:
                self.pos.pop(symbol)
        else:
            self.pos[symbol] = Position(symbol, qty, price_hint, price_hint, kind, underlying, 100)
        self.fills.append(("BUY", symbol, qty, price_hint))
        return {"ok": True}

    def sell(self, symbol, qty, price_hint, kind="stock", reason="", **k):
        p = self.pos.get(symbol)
        if p and p.qty > 0:
            p.qty -= qty
            if p.qty == 0:
                self.pos.pop(symbol)
        else:
            self.pos[symbol] = Position(symbol, -qty, price_hint, price_hint, kind, "XYZ", 100)
        self.fills.append(("SELL", symbol, qty, price_hint))
        return {"ok": True}


class BotSpreadTests(unittest.TestCase):
    def setUp(self):
        from app.live import bot as B
        self.B = B
        self.tmp = tempfile.TemporaryDirectory()
        self.fb = FakeOptBroker()
        self.p = [mock.patch.object(B, "get_broker", return_value=self.fb), mock.patch.object(B.clock, "is_open", return_value=True),
                  mock.patch.object(B.clock, "minutes_to_close", return_value=200), mock.patch.object(B, "_event", return_value={"days_to_earnings": 60})]
        for x in self.p:
            x.start()
        self.bot = B.LiveBot(path=os.path.join(self.tmp.name, "bot.json"))
        self.bot._daily_bars = lambda s: pd.DataFrame({"Close": 100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.019, 60)))})

    def tearDown(self):
        for x in self.p:
            x.stop()
        self.tmp.cleanup()

    def test_spread_open_explained_then_take_profit_and_learn(self):
        bk = self.bot.books({})
        res = self.bot._try_option(self.fb, bk, "XYZ", "LONG", 100.0, 104.0, 98.5, "ORB", 14, 45, ["breakout reason"], 3.0, True)
        self.assertEqual(res, "opened")
        key, m = next(iter(self.bot.state["managed"].items()))
        self.assertEqual(m["kind"], "spread")
        self.assertLessEqual(m["risk_usd"], 5000 * 0.05 + 1)  # 5% option budget on $5k
        log = [l for l in self.bot.state["log"] if l["kind"] == "buy"][-1]
        self.assertIn("breakout reason", log["why"])
        self.assertIn("max_gain", log["plan"])
        # rally: long leg +3, short leg +1 → spread worth +2 → above 60% of max gain
        self.fb.q[m["legs"]["long"]].update({k: self.fb.q[m["legs"]["long"]][k] + 3 for k in ("bid", "ask", "mid")})
        self.fb.q[m["legs"]["short"]].update({k: self.fb.q[m["legs"]["short"]][k] + 1 for k in ("bid", "ask", "mid")})
        self.bot._manage_exits(self.fb, {x.symbol: x for x in self.fb.positions()}, self.bot.params)
        self.assertEqual(self.bot.state["managed"], {})
        j = self.bot.state["journal"][-1]
        self.assertEqual(j["instrument"], "call_spread")
        self.assertGreater(j["pnl"], 0)
        self.assertIn("ORB:call_spread", self.bot.state["learning"])

    def test_underlying_stop_closes_spread(self):
        bk = self.bot.books({})
        self.bot._try_option(self.fb, bk, "XYZ", "LONG", 100.0, 104.0, 98.5, "SWING", 14, 45, ["x"], None, False)
        self.fb.spot = 98.0
        self.bot._manage_exits(self.fb, {x.symbol: x for x in self.fb.positions()}, self.bot.params)
        self.assertEqual(self.bot.state["managed"], {})
        self.assertIn("hit 98.50", self.bot.state["journal"][-1]["reason"])

    def test_option_limit_and_vol_filter(self):
        bk = self.bot.books({})
        self.bot.state["params"]["max_open_options"] = 0
        self.assertIn("already holding", self.bot._try_option(self.fb, bk, "XYZ", "LONG", 100, 104, 98, "ORB", 14, 45, [], 3, True))
        self.bot.state["params"]["max_open_options"] = 2
        for o in self.fb.chain:
            o["iv"] = 1.5
        self.assertIn("expensive", self.bot._try_option(self.fb, bk, "XYZ", "LONG", 100, 104, 98, "ORB", 14, 45, [], 3, True))


class LearningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        from app.live import bot as B
        self.bot = B.LiveBot(path=os.path.join(self.tmp.name, "bot.json"))

    def tearDown(self):
        self.tmp.cleanup()

    def _trades(self, n, r, rvol=1.5, pb="ORB"):
        m = {"playbook": pb, "kind": "stock", "rvol": rvol}
        for _ in range(n):
            learning.on_close(self.bot, m, r, r * 50)

    def test_needs_samples_then_halves_then_pauses(self):
        self._trades(5, -1.0)
        self.assertEqual(learning.weight(self.bot, "ORB:stock"), 1.0)  # still learning
        self._trades(4, -0.4)
        self.assertEqual(learning.weight(self.bot, "ORB:stock"), 0.5)
        self._trades(5, -1.0)
        self.assertEqual(learning.weight(self.bot, "ORB:stock"), 0.0)  # paused
        self.assertTrue(any(l["kind"] == "learn" and "Paused" in l["text"] for l in self.bot.state["log"]))

    def test_leans_in_when_working(self):
        self._trades(14, 0.8, pb="SWING")
        self.assertEqual(learning.weight(self.bot, "SWING:stock"), 1.25)

    def test_raises_rvol_bar_when_low_volume_trades_lose(self):
        start = self.bot.state["params"]["rvol_min"]
        self._trades(10, 1.0, rvol=2.5)
        self._trades(10, -0.5, rvol=1.6)
        self.assertEqual(self.bot.state["params"]["rvol_min"], start + 0.25)
        self.assertEqual(self.bot.state["tuning"][-1]["adopted"]["source"], "learning")


if __name__ == "__main__":
    unittest.main()
