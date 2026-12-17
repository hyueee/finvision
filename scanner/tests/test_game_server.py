"""Game API smoke tests: offline (Yahoo mocked), isolated data dir."""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

try:
    from fastapi.testclient import TestClient
except Exception:  # fastapi/httpx not installed
    TestClient = None

import pandas as pd  # noqa: E402

from fakes import FakeYahoo  # noqa: E402


@unittest.skipIf(TestClient is None, "fastapi[testclient] not installed")
class GameServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prev = os.getcwd()
        import game_server  # chdirs into scanner/
        cls.gs = game_server
        cls.tmp = tempfile.mkdtemp()
        os.chdir(cls.tmp)  # all data/ paths now land in a temp dir
        fake = FakeYahoo()
        cls.patches = [mock.patch("app.shared.data_sources.get_daily_history", fake.daily)]
        for p in cls.patches:
            p.start()
        swing = pd.DataFrame([{"symbol": f"S{i}", "total_score": 92 - i * 7, "setup_bucket": "BREAKOUT", "latest_close": 50.0 + i}
                              for i in range(8)])
        cls.swing = mock.patch.object(game_server, "latest_df", lambda k: swing if k == "swing" else pd.DataFrame())
        cls.swing.start()
        cls.c = TestClient(game_server.app)

    @classmethod
    def tearDownClass(cls):
        cls.swing.stop()
        for p in cls.patches:
            p.stop()
        os.chdir(cls.prev)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_state_and_checkin(self):
        s = self.c.get("/api/state").json()
        self.assertEqual(len(s["realm"]), 5)
        self.assertIn(s["mascot"]["mood"], ("happy", "neutral", "worried", "excited"))
        self.assertEqual(s["summons"][0]["rarity"], "SSR")
        self.assertEqual(len(s["player"]["quests"]), 3)
        r = self.c.post("/api/checkin").json()
        self.assertGreaterEqual(r["player"]["streak"], 1)       # day started (by this or an earlier action)
        self.assertEqual(self.c.post("/api/checkin").json()["events"], [])  # never paid twice

    def test_summon_and_album(self):
        r = self.c.post("/api/summon").json()
        self.assertIn(r["card"]["rarity"], ("SSR", "SR", "R", "N", "C"))
        self.assertTrue(r["card"]["free"])
        self.assertFalse(self.c.post("/api/summon").json()["card"]["free"])  # 2nd pull same day
        self.assertGreaterEqual(len(self.c.get("/api/collection").json()["cards"]), 1)

    def test_arena_flow(self):
        self.c.post("/api/arena/start")
        r = self.c.post("/api/arena/buy", json={"ticker": "abc", "dollars": 10000})
        self.assertEqual(r.status_code, 200, r.text)
        you = r.json()["arena"]["you"]
        self.assertEqual(you["positions"][0]["symbol"], "ABC")
        self.assertAlmostEqual(you["return_pct"], 0, delta=0.1)  # equity includes the position
        r = self.c.post("/api/arena/sell", json={"ticker": "ABC", "dollars": 0})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.c.post("/api/arena/sell", json={"ticker": "NOPE", "dollars": 0}).status_code, 400)

    def test_mission_cards_and_unknown(self):
        m = self.c.get("/api/missions/swing").json()
        self.assertEqual(m["cards"][0]["class"], "Vanguard")
        self.assertEqual(self.c.get("/api/missions/nope").status_code, 404)

    def test_spa_fallback(self):
        r = self.c.get("/some/client/route")
        self.assertIn(r.status_code, (200, 503))


if __name__ == "__main__":
    unittest.main()
