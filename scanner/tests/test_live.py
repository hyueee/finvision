"""Live bot: market clock, rules, replay/live consistency, paper-only guard, risk switches."""
import os
import sys
import tempfile
import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.live import clock, strategy as S  # noqa: E402
from app.live.brokers import Account, Broker, LocalBroker, MoomooBroker, Position, RealTradingBlocked  # noqa: E402

NY = ZoneInfo("America/New_York")


def make_days(n_days=25, breakout_day=None, seed=1, base=100.0):
    """5-minute sessions; on `breakout_day` price rips above the opening range on heavy volume."""
    rng = np.random.default_rng(seed)
    frames = []
    d = pd.Timestamp("2026-10-01", tz=NY)
    made = 0
    while made < n_days:
        if d.weekday() < 5:
            idx = pd.date_range(pd.Timestamp(f"{d.date()} 09:30", tz=NY), periods=78, freq="5min")
            px = base + np.cumsum(rng.normal(0, 0.05, 78))
            vol = np.full(78, 10_000.0)
            if made == breakout_day:
                px[:3] = base + np.array([0.0, 0.2, -0.1])
                px[3:] = base + 0.6 + np.linspace(0, 3, 75)
                vol[:] = 40_000.0
            frames.append(pd.DataFrame({"Open": px, "High": px + 0.1, "Low": px - 0.1, "Close": px, "Volume": vol}, index=idx))
            made += 1
        d += pd.Timedelta(days=1)
    return pd.concat(frames)


class ClockTests(unittest.TestCase):
    def test_sessions(self):
        self.assertTrue(clock.is_open(datetime(2026, 12, 17, 10, 0, tzinfo=NY)))
        self.assertFalse(clock.is_open(datetime(2026, 12, 25, 10, 0, tzinfo=NY)))   # Christmas
        self.assertFalse(clock.is_open(datetime(2026, 12, 24, 13, 30, tzinfo=NY)))  # early close
        self.assertFalse(clock.is_open(datetime(2026, 12, 19, 11, 0, tzinfo=NY)))   # Saturday
        self.assertEqual(clock.next_open(datetime(2026, 12, 24, 14, 0, tzinfo=NY)).date().isoformat(), "2026-12-28")


class RuleTests(unittest.TestCase):
    def test_params_clamped(self):
        p = S.Params.from_dict({"risk_per_trade_pct": 9, "max_positions": 99, "rvol_min": 0.1})
        self.assertEqual(p.risk_per_trade_pct, 2.0)
        self.assertEqual(p.max_positions, 15)
        self.assertEqual(p.rvol_min, 1.0)

    def test_orb_signal_and_replay_agree(self):
        df = make_days(25, breakout_day=24)
        days = sorted(set(df.index.date))
        today = days[-1]
        hist = df[df.index.date < today]
        day = S.session_bars(df, today)
        p = S.Params()
        base = S.volume_baseline(hist)
        sig = None
        for i in range(4, len(day)):
            sig = S.orb_signal(day.iloc[: i + 1], base, 2.0, p)
            if sig:
                break
        self.assertIsNotNone(sig)
        self.assertEqual(sig["side"], "LONG")
        self.assertGreater(sig["rvol"], 3)
        self.assertLess(sig["stop"], sig["entry"])
        prepared = S.prepare_days({"X": df}, {})
        res = S.replay_orb(prepared, p, only_dates={today})
        self.assertEqual(res["trades"], 1)
        self.assertGreater(res["total"], 0)  # the rip hits target

    def test_quiet_days_produce_no_trades(self):
        prepared = S.prepare_days({"X": make_days(25)}, {})
        self.assertEqual(S.replay_orb(prepared, S.Params())["trades"], 0)

    def test_sizing_respects_risk_and_caps(self):
        q = S.size_stock(1_000_000, 100, 98, 0.35, 10, 1_000_000)
        self.assertEqual(q, 1000)  # min(3500/2=1750, 10% cap = 1000)
        self.assertEqual(S.size_stock(1_000_000, 100, 100, 0.35, 10, 1e6), 0)
        self.assertEqual(S.size_option(1_000_000, 5.0, S.Params(risk_per_trade_pct=0.35, option_risk_pct=0.25), 1e6), 5)  # $2,500 / $500
        self.assertEqual(S.size_option(5_000, 0.8, S.Params(), 5_000), 3)  # 5% = $250 budget buys three $80 contracts

    def test_small_budget_steps_toward_cheaper_strikes(self):
        chain = [{"type": "C", "strike": k, "bid": m - 0.05, "ask": m + 0.05, "mid": m, "oi": 500, "dte": 30, "code": f"X{k}"}
                 for k, m in ((95, 7.0), (100, 3.5), (103, 1.0), (110, 0.3))]
        p = S.Params()
        self.assertEqual(S.pick_option(chain, 100.5, "LONG", p)["strike"], 100)            # ~0.6 delta first
        self.assertEqual(S.pick_option(chain, 100.5, "LONG", p, budget=150)["strike"], 103)  # cheaper, still within 5%
        self.assertIsNone(S.pick_option(chain, 100.5, "LONG", p, budget=20))                # nothing affordable near the money


class PaperOnlyTests(unittest.TestCase):
    def test_moomoo_refuses_real_env(self):
        b = MoomooBroker.__new__(MoomooBroker)
        b.mm = mock.Mock()
        b.mm.TrdEnv.SIMULATE = "SIMULATE"
        with self.assertRaises(RealTradingBlocked):
            b._env_guard("REAL")
        self.assertEqual(b._env_guard("SIMULATE"), "SIMULATE")

    def test_option_code_mapping(self):
        from app.live.brokers import _mm_code, _mm_sym, parse_occ
        self.assertEqual(_mm_code("AAPL270115C00200000"), "US.AAPL270115C200000")
        self.assertEqual(_mm_sym("US.AAPL270115C200000"), "AAPL270115C00200000")
        self.assertEqual(_mm_sym("US.BRK.B"), "BRK-B")
        self.assertEqual(parse_occ("TSLA270115P00245500")["strike"], 245.5)

    def test_webull_refuses_production_host(self):
        from app.live.brokers import WebullBroker
        with mock.patch.dict(os.environ, {"WEBULL_APP_KEY": "k", "WEBULL_APP_SECRET": "s", "WEBULL_PAPER_HOST": "api.webull.com"}):
            with self.assertRaises(RealTradingBlocked):
                WebullBroker()
        with mock.patch.dict(os.environ, {"WEBULL_APP_KEY": "", "WEBULL_APP_SECRET": ""}):
            with self.assertRaises(RuntimeError):
                WebullBroker()

    def test_webull_orders_and_positions(self):
        from app.live.brokers import WebullBroker
        b = WebullBroker.__new__(WebullBroker)
        b.account_id, b._cache, b.host, b.region = "A1", {}, "api.sandbox.webull.com", "us"
        sent = []
        resp = lambda data: mock.Mock(status_code=200, json=lambda: data)
        b.trade = mock.Mock()
        b.trade.order_v3.place_order.side_effect = lambda acc, orders: sent.append(orders[0]) or resp({"client_order_id": "x"})
        b.trade.account_v2.get_account_position.return_value = resp({"holdings": [
            {"symbol": "AAPL", "instrument_type": "EQUITY", "quantity": "10", "cost_price": "200", "last_price": "210"},
            {"symbol": "AAPL", "underlying_symbol": "AAPL", "instrument_type": "OPTION", "quantity": "2", "cost_price": "5", "last_price": "6",
             "init_exp_date": "2027-01-15", "strike_price": "200", "option_type": "CALL"}]})
        self.assertTrue(b.buy("AAPL", 10, 200.0)["ok"])
        self.assertEqual(sent[-1]["instrument_type"], "EQUITY")
        self.assertTrue(b.buy("AAPL270115C00200000", 2, 5.0, kind="option")["ok"])
        leg = sent[-1]["legs"][0]
        self.assertEqual((leg["strike_price"], leg["init_exp_date"], leg["option_type"]), ("200", "2027-01-15", "CALL"))
        pos = {p.symbol: p for p in b.positions()}
        self.assertEqual(pos["AAPL"].qty, 10)
        self.assertEqual(pos["AAPL270115C00200000"].kind, "option")
        self.assertAlmostEqual(pos["AAPL270115C00200000"].unrealized, 200.0)

    def test_moomoo_requires_opend(self):
        with mock.patch.dict(os.environ, {"MOOMOO_OPEND_PORT": "1"}):
            with self.assertRaises(RuntimeError):
                MoomooBroker()

    def test_local_broker_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            b = LocalBroker(100_000, path=os.path.join(d, "a.json"))
            with mock.patch("app.live.brokers.yf_quotes", return_value={"AAPL": {"price": 110.0}}):
                self.assertTrue(b.buy("AAPL", 100, 100.0)["ok"])
                self.assertFalse(b.buy("AAPL", 10_000, 100.0)["ok"])  # not enough cash
                pos = b.positions()
                self.assertEqual(pos[0].qty, 100)
                self.assertAlmostEqual(pos[0].unrealized, (110 - 100.03) * 100, places=1)
                self.assertTrue(b.sell("AAPL", 100, 110.0)["ok"])
                self.assertAlmostEqual(b.account().equity, 100_000 + (109.967 - 100.03) * 100, places=1)


class FakeBroker(Broker):
    name = "fake"

    def __init__(self, equity=1_000_000.0):
        self.cash, self.start = equity, equity
        self.pos: dict[str, Position] = {}
        self.px: dict[str, float] = {}
        self.fills = []

    def account(self):
        mv = sum(p.qty * self.px.get(p.symbol, p.price) * p.multiplier for p in self.pos.values())
        return Account(self.cash, self.cash + mv, self.cash)

    def positions(self):
        for p in self.pos.values():
            p.price = self.px.get(p.symbol, p.price)
        return list(self.pos.values())

    def buy(self, symbol, qty, price_hint, kind="stock", underlying="", reason=""):
        self.cash -= qty * price_hint
        self.pos[symbol] = Position(symbol, qty, price_hint, price_hint, kind, underlying or symbol)
        self.fills.append(("BUY", symbol, qty))
        return {"ok": True}

    def sell(self, symbol, qty, price_hint, kind="stock", reason=""):
        self.cash += qty * price_hint
        self.pos.pop(symbol, None)
        self.fills.append(("SELL", symbol, qty, reason))
        return {"ok": True}

    def quotes(self, symbols):
        return {s: {"price": self.px.get(s, 100), "prev_close": 99} for s in symbols}


class BotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        from app.live import bot as B
        self.B = B
        self.fb = FakeBroker()
        self.patches = [mock.patch.object(B, "get_broker", return_value=self.fb),
                        mock.patch.object(B.clock, "is_open", return_value=True),
                        mock.patch.object(B.clock, "minutes_to_close", return_value=200),
                        mock.patch.object(B.clock, "minutes_since_open", return_value=45)]
        for p in self.patches:
            p.start()
        self.bot = B.LiveBot(path=os.path.join(self.tmp.name, "bot.json"))
        self.bot.state["params"]["use_swing"] = False
        self.bot.state["params"]["use_options"] = False

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_enters_on_breakout_then_stops_out(self):
        df = make_days(25, breakout_day=24)
        last_day = sorted(set(df.index.date))[-1]
        cut = df[df.index < pd.Timestamp(f"{last_day} 09:55", tz=NY)]
        with mock.patch.object(self.bot, "watchlist", return_value=["SPY", "XYZ"]), \
             mock.patch.object(self.bot, "_intraday_bars", return_value=cut), \
             mock.patch.object(self.bot, "_daily_bars", return_value=None), \
             mock.patch.object(self.B.clock, "now_ny", return_value=datetime.combine(last_day, datetime.min.time(), NY).replace(hour=10)), \
             mock.patch.object(self.B.clock, "trade_date", return_value=last_day.isoformat()):
            self.bot.tick()
            self.assertIn("XYZ", self.bot.state["managed"])
            m = self.bot.state["managed"]["XYZ"]
            self.fb.px["XYZ"] = m["stop"] - 0.01
            self.bot.tick()
        self.assertNotIn("XYZ", self.bot.state["managed"])
        self.assertEqual(self.fb.fills[-1][0], "SELL")
        self.assertIn("stop", self.fb.fills[-1][3])
        self.assertEqual(self.bot.state["journal"][-1]["playbook"], "ORB")
        buy = [l for l in self.bot.state["log"] if l["kind"] == "buy"][-1]
        self.assertIn("first-15-minute range", buy["why"][0])     # reason recorded
        self.assertIn("intent", buy["plan"])                        # plan recorded
        self.assertLessEqual(buy["plan"]["position_usd"], 5000 * 0.25 + 1)  # sized from the $5k budget, not the broker's $1M
        sell = [l for l in self.bot.state["log"] if l["kind"] == "sell"][-1]
        self.assertIn("setup failed", sell["why"][0])

    def test_pdt_guard_blocks_fourth_day_trade(self):
        d = self.B.clock.trade_date()
        self.bot.state["journal"] = [{"time": f"{d} 11:0{i}:00", "opened": f"{d} 10:0{i}:00", "playbook": "ORB", "pnl": 1} for i in range(3)]
        self.assertEqual(self.bot.day_trades_last5(), 3)
        self.assertTrue(self.bot.pdt_blocked(self.bot.params, 5000))
        self.assertFalse(self.bot.pdt_blocked(self.bot.params, 30000))  # rule only applies under $25k
        self.bot.state["journal"][0]["playbook"] = "SWING"
        self.assertFalse(self.bot.pdt_blocked(self.bot.params, 5000))

    def test_daily_loss_limit_halts_and_flattens(self):
        self.bot.state["day"] = {"date": self.B.clock.trade_date(), "start_equity": 5_000, "halted": False, "protect": False,
                                 "swing_done": True, "trades": 0, "wins": 0, "realized": 0}
        self.fb.buy("ABC", 10, 100.0)
        self.bot.state["managed"]["ABC"] = {"playbook": "ORB", "kind": "stock", "entry": 100, "stop": 50, "target": 200, "ts": 0}
        self.fb.px["ABC"] = 84.0  # -$160 on a $5k budget = -3.2% > 3% limit
        with mock.patch.object(self.bot, "_scan_intraday") as scan:
            self.bot.tick()
            scan.assert_not_called()
        self.assertTrue(self.bot.state["day"]["halted"])
        self.assertNotIn("ABC", self.fb.pos)
        self.assertAlmostEqual(self.bot.state["books"]["realized"], -160.0)
        risk_log = [l for l in self.bot.state["log"] if l["kind"] == "risk"][-1]
        self.assertTrue(risk_log["why"])

    def test_target_switches_to_protect_mode(self):
        self.bot.state["day"] = {"date": self.B.clock.trade_date(), "start_equity": 5_000, "halted": False, "protect": False,
                                 "swing_done": True, "trades": 0, "wins": 0, "realized": 0}
        self.fb.buy("ABC", 10, 100.0)
        self.bot.state["managed"]["ABC"] = {"playbook": "ORB", "kind": "stock", "entry": 100, "stop": 95, "target": 200, "ts": 0}
        self.fb.px["ABC"] = 106.0  # +$60 >= $50 target
        with mock.patch.object(self.bot, "_scan_intraday") as scan:
            self.bot.tick()
            scan.assert_not_called()
        self.assertTrue(self.bot.state["day"]["protect"])
        self.assertEqual(self.bot.state["managed"]["ABC"]["stop"], 100)  # breakeven


class CapitalTests(unittest.TestCase):
    def test_upgrade_from_large_account_resets_to_5k(self):
        from app.live import bot as B
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "bot.json")
            with open(path, "w") as fh:
                fh.write('{"params": {"risk_per_trade_pct": 0.35, "daily_target_usd": 500}}')
            bot = B.LiveBot(path=path)
            self.assertEqual(bot.params.capital_usd, 5000)
            self.assertEqual(bot.params.risk_per_trade_pct, 1.0)
            self.assertEqual(bot.params.daily_target_usd, 500)  # your target is kept
            self.assertTrue(bot.state.get("needs_capital_reset"))
            lb = LocalBroker(1_000_000, path=os.path.join(d, "acct.json"))
            with mock.patch.object(B, "get_broker", return_value=lb):
                bot.set_capital(5000)
            self.assertEqual(lb.state["cash"], 5000)
            self.assertEqual(bot.books()["equity"], 5000)


class StudyTests(unittest.TestCase):
    def test_tuner_only_adopts_out_of_sample_improvement(self):
        from app.live import study
        e = 5000.0  # $5k budget, 3% daily loss limit = $150
        cur = {"train": {"per_day": 10, "trades": 50, "worst_day": -60}, "test": {"per_day": 10, "trades": 30, "worst_day": -60}}
        p = S.Params()
        good = {"train": {"per_day": 15, "trades": 50, "worst_day": -50}, "test": {"per_day": 20, "trades": 30, "worst_day": -50}}
        tiny = {"train": {"per_day": 15, "trades": 50, "worst_day": -50}, "test": {"per_day": 10.5, "trades": 30, "worst_day": -50}}
        overfit = {"train": {"per_day": 90, "trades": 50, "worst_day": -50}, "test": {"per_day": 30, "trades": 8, "worst_day": -50}}
        risky = {"train": {"per_day": 15, "trades": 50, "worst_day": -50}, "test": {"per_day": 40, "trades": 30, "worst_day": -200}}
        self.assertTrue(study.better(good, cur, p, e))
        self.assertFalse(study.better(tiny, cur, p, e))
        self.assertFalse(study.better(overfit, cur, p, e))
        self.assertFalse(study.better(risky, cur, p, e))
        for c in study.candidates(p):
            for k, (lo, hi) in S.BOUNDS.items():
                self.assertTrue(lo <= getattr(c, k) <= hi)


if __name__ == "__main__":
    unittest.main()
