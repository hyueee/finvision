"""Alerts: .env loading, Telegram/Discord/email senders, price alerts, daily digest."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fakes import FakeYahoo  # noqa: E402
from app.shared import env, notify, price_alerts  # noqa: E402
from app.shared.parallel import clear_cache  # noqa: E402

CLEAN_ENV = {k: "" for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "DISCORD_WEBHOOK_URL",
                             "SMTP_HOST", "ALERT_EMAIL_TO", "SMTP_USER", "SMTP_PASSWORD")}


class Resp:
    def __init__(self, code=200, text="ok"):
        self.status_code, self.text = code, text


class EnvTests(unittest.TestCase):
    def test_parses_quotes_comments_and_keeps_real_env(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, ".env")
            with open(path, "w") as fh:
                fh.write('# comment\nA_KEY="quoted value"\nexport B_KEY=plain # trailing\nC_KEY=from_file\n')
            with mock.patch.object(env, "_CANDIDATES", [path]), \
                 mock.patch.dict(os.environ, {"C_KEY": "from_env"}, clear=False):
                os.environ.pop("A_KEY", None); os.environ.pop("B_KEY", None)
                env.load_env(force=True)
                self.assertEqual(os.environ["A_KEY"], "quoted value")
                self.assertEqual(os.environ["B_KEY"], "plain")
                self.assertEqual(os.environ["C_KEY"], "from_env")


class NotifyTests(unittest.TestCase):
    def test_no_channels_configured(self):
        with mock.patch.dict(os.environ, CLEAN_ENV):
            self.assertEqual(notify.notify("hi"), {})
            self.assertFalse(any(notify.configured_channels().values()))

    def test_telegram_and_discord_success_and_chunking(self):
        env_vars = dict(CLEAN_ENV, TELEGRAM_BOT_TOKEN="t", TELEGRAM_CHAT_ID="1", DISCORD_WEBHOOK_URL="https://x")
        long_text = "\n".join(f"line {i} " + "x" * 80 for i in range(100))  # ~8.7k chars
        with mock.patch.dict(os.environ, env_vars), \
             mock.patch.object(notify.requests, "post", return_value=Resp(200)) as post:
            res = notify.notify(long_text)
        self.assertEqual(res["telegram"], (True, "sent"))
        self.assertEqual(res["discord"], (True, "sent"))
        tg_calls = [c for c in post.call_args_list if "telegram" in c.args[0]]
        dc_calls = [c for c in post.call_args_list if c.args[0] == "https://x"]
        self.assertGreaterEqual(len(tg_calls), 3)
        self.assertGreaterEqual(len(dc_calls), 5)
        self.assertTrue(all(len(c.kwargs["json"]["text"]) <= notify.TELEGRAM_LIMIT for c in tg_calls))
        self.assertTrue(all(len(c.kwargs["json"]["content"]) <= notify.DISCORD_LIMIT for c in dc_calls))

    def test_http_error_reported_not_raised(self):
        with mock.patch.dict(os.environ, dict(CLEAN_ENV, DISCORD_WEBHOOK_URL="https://x")), \
             mock.patch.object(notify.requests, "post", return_value=Resp(401, "bad token")):
            ok, detail = notify.send_discord("hi")
        self.assertFalse(ok)
        self.assertIn("401", detail)

    def test_network_error_reported_not_raised(self):
        with mock.patch.dict(os.environ, dict(CLEAN_ENV, TELEGRAM_BOT_TOKEN="t", TELEGRAM_CHAT_ID="1")), \
             mock.patch.object(notify.requests, "post", side_effect=notify.requests.ConnectionError("down")):
            ok, detail = notify.send_telegram("hi")
        self.assertFalse(ok)
        self.assertIn("ConnectionError", detail)

    def test_email_uses_starttls_and_login(self):
        smtp = mock.MagicMock()
        env_vars = dict(CLEAN_ENV, SMTP_HOST="smtp.test", ALERT_EMAIL_TO="me@test", SMTP_USER="u", SMTP_PASSWORD="p")
        with mock.patch.dict(os.environ, env_vars), mock.patch.object(notify.smtplib, "SMTP", return_value=smtp):
            ok, _ = notify.send_email("subj", "body")
        self.assertTrue(ok)
        conn = smtp.__enter__.return_value
        conn.starttls.assert_called_once()
        conn.login.assert_called_once_with("u", "p")
        sent = conn.send_message.call_args.args[0]
        self.assertEqual(sent["To"], "me@test")


class PriceAlertTests(unittest.TestCase):
    def test_fires_once_per_day(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "alerts.json")
            with open(path, "w") as fh:
                json.dump({"AAPL": {"price": 200, "condition": "above"},
                           "MSFT": {"price": 300, "condition": "below"},
                           "NVDA": {"price": 50, "condition": "below"}}, fh)
            prices = {"AAPL": 210.0, "MSFT": 310.0, "NVDA": None}.get
            fired = price_alerts.check_price_alerts(prices, path=path, today="2026-12-15")
            self.assertEqual([a["symbol"] for a in fired], ["AAPL"])
            self.assertEqual(price_alerts.check_price_alerts(prices, path=path, today="2026-12-15"), [])
            self.assertEqual(len(price_alerts.check_price_alerts(prices, path=path, today="2026-12-16")), 1)
            self.assertIn("AAPL is above $200.00", price_alerts.format_fired(fired))


class DailyScanTests(unittest.TestCase):
    def setUp(self):
        clear_cache()

    def test_digest_prints_without_channels(self):
        import daily_scan
        from app.swing import scanner as swing, outputs as swing_out
        fake = FakeYahoo()
        with mock.patch.dict(os.environ, CLEAN_ENV), \
             mock.patch.object(swing, "get_daily_history", fake.daily), \
             mock.patch("app.shared.events.get_earnings_date", fake.earnings), \
             mock.patch.object(swing_out, "save_outputs", return_value="") as save, \
             mock.patch.object(swing_out, "load_latest", return_value=None), \
             mock.patch.object(daily_scan, "check_price_alerts", return_value=[]):
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = daily_scan.main(["--tickers", "AAA,BBB,CCC,DDD", "--top", "3"])
        out = buf.getvalue()
        self.assertEqual(code, 0)
        save.assert_called_once()
        self.assertIn("FinVision daily", out)
        self.assertIn("Swing · 4 tickers", out)
        self.assertEqual(sum(1 for ln in out.splitlines() if ln.strip()[:3] in ("AAA", "BBB", "CCC", "DDD")), 3)

    def test_unknown_scanner_rejected(self):
        import daily_scan
        with redirect_stdout(io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(daily_scan.main(["--scanners", "nope", "--no-send"]), 2)


if __name__ == "__main__":
    unittest.main()
