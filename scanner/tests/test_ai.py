"""AI summaries: provider selection, request shape, JSON parsing, caching."""
import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.shared import ai  # noqa: E402
from app.shared.parallel import clear_cache  # noqa: E402

NO_KEYS = {"ANTHROPIC_API_KEY": "", "GEMINI_API_KEY": "", "ANTHROPIC_MODEL": "", "GEMINI_MODEL": ""}
REPLY = {"headline": "Quality compounder, priced for it", "stance": "neutral", "summary": "s",
         "bull_points": ["a"], "bear_points": ["b"], "watch": ["c"]}


class Resp:
    def __init__(self, payload, code=200):
        self.status_code, self._p, self.text = code, payload, json.dumps(payload)

    def json(self):
        return self._p


class ProviderTests(unittest.TestCase):
    def setUp(self):
        clear_cache()

    def test_none_configured(self):
        with mock.patch.dict(os.environ, NO_KEYS):
            self.assertIsNone(ai.provider())
            with self.assertRaises(ai.AIError):
                ai.complete("hi")

    def test_anthropic_preferred_and_request_shape(self):
        env = dict(NO_KEYS, ANTHROPIC_API_KEY="sk-test", GEMINI_API_KEY="g")
        payload = {"content": [{"type": "text", "text": "```json\n" + json.dumps(REPLY) + "\n```"}]}
        with mock.patch.dict(os.environ, env), mock.patch.object(ai.requests, "post", return_value=Resp(payload)) as post:
            out = ai.summarize_stock({"ticker": "AAPL", "total_score": 61})
        self.assertEqual(out["headline"], REPLY["headline"])
        self.assertTrue(out["_provider"].startswith("anthropic"))
        url, kwargs = post.call_args.args[0], post.call_args.kwargs
        self.assertIn("api.anthropic.com/v1/messages", url)
        self.assertEqual(kwargs["headers"]["x-api-key"], "sk-test")
        self.assertEqual(kwargs["json"]["model"], ai.DEFAULT_MODELS["anthropic"])
        self.assertIn("AAPL", kwargs["json"]["messages"][0]["content"])

    def test_gemini_request_and_cache(self):
        env = dict(NO_KEYS, GEMINI_API_KEY="g-key", GEMINI_MODEL="gemini-custom")
        payload = {"candidates": [{"content": {"parts": [{"text": json.dumps(REPLY)}]}}]}
        with mock.patch.dict(os.environ, env), mock.patch.object(ai.requests, "post", return_value=Resp(payload)) as post:
            a = ai.summarize_stock({"ticker": "MSFT"})
            b = ai.summarize_stock({"ticker": "MSFT"})
        self.assertEqual(post.call_count, 1)  # second call served from cache
        self.assertEqual(a, b)
        self.assertIn("models/gemini-custom:generateContent", post.call_args.args[0])
        self.assertEqual(post.call_args.kwargs["json"]["generationConfig"]["responseMimeType"], "application/json")

    def test_http_error_becomes_aierror(self):
        with mock.patch.dict(os.environ, dict(NO_KEYS, ANTHROPIC_API_KEY="k")), \
             mock.patch.object(ai.requests, "post", return_value=Resp({"error": "bad"}, 401)):
            with self.assertRaises(ai.AIError) as ctx:
                ai.complete("x")
        self.assertIn("401", str(ctx.exception))


class ParsingTests(unittest.TestCase):
    def test_parse_with_chatter(self):
        self.assertEqual(ai.parse_json('Sure! {"a": 1} hope that helps')["a"], 1)

    def test_parse_failure(self):
        with self.assertRaises(ai.AIError):
            ai.parse_json("no json here")

    def test_stock_facts_drops_nan_and_keeps_scores(self):
        scores = SimpleNamespace(total_score=55.0, quality_score=float("nan"), growth_score=70.0,
                                 valuation_score=None, balance_sheet_score=None, profitability_score=None,
                                 event_score=None, signal_quality="C")
        facts = ai.stock_facts({"ticker": "X", "rsi_14": float("nan"), "trailing_pe": 21.234567, "sector": ""},
                               scores, {"score": 80, "label": "High", "missing": []})
        self.assertNotIn("sector", facts)
        self.assertIsNone(facts["rsi_14"])
        self.assertEqual(facts["trailing_pe"], 21.2346)
        self.assertEqual(facts["finvision_scores_0_100"]["growth_score"], 70.0)
        json.dumps(facts)  # must be serialisable

    def test_stock_facts_handles_numpy_and_pandas(self):
        import numpy as np
        import pandas as pd
        facts = ai.stock_facts({"ticker": "X", "caution_flags": np.array([]), "thesis": np.array(["a", "b"]),
                                "beta": np.float64(1.25), "market_cap": pd.Series([1.0, 2.0])})
        self.assertNotIn("caution_flags", facts)
        self.assertEqual(facts["thesis"], ["a", "b"])
        self.assertEqual(facts["beta"], 1.25)
        json.dumps(facts)


if __name__ == "__main__":
    unittest.main()
