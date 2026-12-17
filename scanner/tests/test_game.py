"""Game layer (XP, streaks, quests, badges) and the You-vs-Claude manual account."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.paper import engine, manual  # noqa: E402
from app.shared import game  # noqa: E402


class GameTests(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(game.level_info(0)["level"], 1)
        self.assertEqual(game.level_info(99)["level"], 1)
        self.assertEqual(game.level_info(100)["title"], "Operator")
        self.assertAlmostEqual(game.level_info(200)["progress"], 0.5)
        self.assertIsNone(game.level_info(10_000)["next_at"])

    def test_quests_deterministic_and_distinct(self):
        q = game.daily_quests("2026-12-17")
        self.assertEqual(q, game.daily_quests("2026-12-17"))
        self.assertEqual(len(set(q)), 3)
        self.assertTrue(all(k in game.QUEST_POOL for k in q))
        days = {tuple(game.daily_quests(f"2026-12-{d:02d}")) for d in range(1, 29)}
        self.assertGreater(len(days), 5)  # rotates

    def test_checkin_streak_and_reset(self):
        p = game.new_player()
        game.award("daily_login", p, today="2026-12-15", save=False)
        game.award("daily_login", p, today="2026-12-15", save=False)  # same day: no double pay
        self.assertEqual(p["xp"], 10)
        game.award("daily_login", p, today="2026-12-16", save=False)
        ev = game.award("daily_login", p, today="2026-12-17", save=False)
        self.assertEqual(p["streak"], 3)
        self.assertIn("streak_3", p["achievements"])
        self.assertTrue(any(e["kind"] == "achievement" for e in ev))
        game.award("daily_login", p, today="2026-12-20", save=False)  # missed days
        self.assertEqual(p["streak"], 1)
        self.assertEqual(p["best_streak"], 3)

    def test_caps_quests_and_first_scan(self):
        p = game.new_player()
        day = "2026-12-17"
        for _ in range(6):
            game.award("scan", p, today=day, save=False)
        scan_xp = game.XP["scan"] * game.DAILY_CAP["scan"]
        quest = game.QUEST_BONUS if "scan" in game.daily_quests(day) else 0
        self.assertEqual(p["xp"], game.XP["daily_login"] + scan_xp + quest)
        self.assertIn("first_scan", p["achievements"])

    def test_all_quests_bonus_and_level_up(self):
        p = game.new_player()
        day = "2026-12-17"
        events = []
        for q in game.daily_quests(day):
            events += game.award(q, p, today=day, save=False)
        self.assertTrue(p["today"]["all_bonus"])
        self.assertIn("quests_all", p["achievements"])
        self.assertTrue(any(e["kind"] == "level_up" for e in events))

    def test_context_achievements_and_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "player.json")
            game.award("trade", today="2026-12-17", path=path, wins=5, beat_spy=True)
            p = game.load_player(path)
            for a in ("first_trade", "first_win", "five_wins", "beat_spy"):
                self.assertIn(a, p["achievements"])
            self.assertNotIn("beat_claude", p["achievements"])


class ManualAccountTests(unittest.TestCase):
    def setUp(self):
        self.acct = engine.new_account(engine.BotConfig(starting_cash=100_000, slippage_bps=0, commission_per_trade=0))
        self.acct["created"] = "2026-12-01"

    def test_buy_average_and_sell(self):
        manual.buy(self.acct, "aapl", 10_000, 100.0, "2026-12-01")
        self.assertEqual(self.acct["positions"]["AAPL"]["qty"], 100)
        manual.buy(self.acct, "AAPL", 5_000, 125.0, "2026-12-02")
        pos = self.acct["positions"]["AAPL"]
        self.assertEqual(pos["qty"], 140)
        self.assertAlmostEqual(pos["entry_price"], (100 * 100 + 40 * 125) / 140)
        tr = manual.sell(self.acct, "AAPL", 130.0, "2026-12-10")
        self.assertAlmostEqual(tr["pnl"], 140 * 130 - 15_000, places=4)
        self.assertEqual(tr["days_held"], 9)
        self.assertAlmostEqual(self.acct["cash"], 100_000 + tr["pnl"], places=4)

    def test_errors(self):
        with self.assertRaises(ValueError):
            manual.buy(self.acct, "X", 50, 100.0, "2026-12-01")   # can't afford 1 share
        with self.assertRaises(ValueError):
            manual.buy(self.acct, "X", 1000, None, "2026-12-01")
        with self.assertRaises(ValueError):
            manual.sell(self.acct, "NOPE", 10.0, "2026-12-01")

    def test_scoreboard(self):
        manual.buy(self.acct, "AAA", 50_000, 100.0, "2026-12-01")
        manual.mark_to_market(self.acct, {"AAA": 100.0}, 500.0, "2026-12-01")
        manual.mark_to_market(self.acct, {"AAA": 110.0}, 505.0, "2026-12-05")
        claude = {"equity_curve": [{"date": "2026-11-20", "equity": 90_000},
                                   {"date": "2026-12-01", "equity": 100_000},
                                   {"date": "2026-12-05", "equity": 102_000}]}
        board = manual.scoreboard(self.acct, claude)
        self.assertEqual([r["name"] for r in board], ["You", "Claude bot", "S&P 500 (SPY)"])
        self.assertAlmostEqual(board[0]["return_pct"], 5.0)
        self.assertAlmostEqual(board[1]["return_pct"], 2.0)   # measured from your start date
        self.assertAlmostEqual(board[2]["return_pct"], 1.0)


if __name__ == "__main__":
    unittest.main()
