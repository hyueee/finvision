import os
import sys
import unittest
import tempfile
from unittest.mock import patch

import pandas as pd
import numpy as np

SCANNER_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if SCANNER_ROOT not in sys.path:
    sys.path.insert(0, SCANNER_ROOT)

from app.intraday.scoring import compute_scores as intraday_scores
from app.intraday.config import MODE_WEIGHTS as INTRADAY_WEIGHTS
from app.swing.config import MODE_WEIGHTS as SWING_WEIGHTS
from app.longterm.config import MODE_WEIGHTS as LONGTERM_WEIGHTS
from app.research.config import MODE_WEIGHTS as RESEARCH_WEIGHTS
from app.coach.config import SCORE_WEIGHTS as COACH_WEIGHTS
from app.confluence.engine import _WEIGHTS as CONFLUENCE_WEIGHTS
from app.longterm.financial_health import compute_financial_health_score
from app.longterm.scoring import compute_scores as longterm_scores
from app.market_scanner.config import SCORE_WEIGHTS as MARKET_WEIGHTS
from app.market_scanner.scoring import compute_all_scores
from app.options_workstation.config import SCORE_WEIGHTS as OPTIONS_WEIGHTS
from app.options_workstation.options_liquidity import score_options_liquidity
from app.quant.factor_engine import compute_factor_scores
from app.swing.scoring import compute_scores as swing_scores
from app.quant.walkforward import _compute_metrics, evaluate_history
from app.validation.costs import CostModel, simulate_round_trip
from app.validation.point_in_time import PointInTimeStore
from app.news.feed import _fetch_rss, fetch_latest_news
from app.shared.score_diagnostics import analyze_score_distribution
from app.quant.ml_classifier import _build_training_data
from app.quant.pairs import scan_pairs


class ScoringInvariantTests(unittest.TestCase):
    def test_positive_weight_sets_sum_to_100(self):
        self.assertEqual(sum(v for k, v in MARKET_WEIGHTS.items() if k != "risk_score"), 100)
        self.assertEqual(sum(OPTIONS_WEIGHTS.values()), 100)
        self.assertEqual(sum(COACH_WEIGHTS.values()), 100)
        for modes in (INTRADAY_WEIGHTS, SWING_WEIGHTS, LONGTERM_WEIGHTS, RESEARCH_WEIGHTS):
            for weights in modes.values():
                self.assertEqual(sum(weights.values()), 100)
        for weights in CONFLUENCE_WEIGHTS.values():
            self.assertAlmostEqual(sum(weights.values()), 1.0)

    def test_intraday_event_score_rewards_distance_not_imminence(self):
        base = {"last_price": 10, "intraday_high": 11, "intraday_low": 9}
        today = intraday_scores({**base, "has_upcoming_earnings": True, "days_to_earnings": 0}, "balanced_mode")
        week = intraday_scores({**base, "has_upcoming_earnings": True, "days_to_earnings": 7}, "balanced_mode")
        self.assertLess(today["event_score"], week["event_score"])

    def test_swing_reversal_near_low_scores_better(self):
        common = {
            "symbol": "TEST", "latest_close": 100, "sma_20": 100, "sma_50": 100,
            "sma_200": 100, "rsi_14": 40, "atr_14": 2, "bb_pct_b": 0.3,
            "bb_width_pct": 8, "pct_from_20d_low": 5,
        }
        near = swing_scores({**common, "pct_from_52w_low": 3}, "reversal_mode")
        far = swing_scores({**common, "pct_from_52w_low": 30}, "reversal_mode")
        self.assertGreater(near["structure_score"], far["structure_score"])
        self.assertGreater(near["risk_reward_score"], far["risk_reward_score"])

    def test_longterm_missing_data_is_neutral_low_confidence(self):
        result = longterm_scores({}, "balanced_mode")
        self.assertAlmostEqual(result["total_score"], 50.0)
        self.assertEqual(result["data_completeness_pct"], 0.0)
        self.assertEqual(result["data_confidence_label"], "LOW")

    def test_financial_health_missing_checks_do_not_pass(self):
        result = compute_financial_health_score({})
        self.assertEqual(result["health_score"], 0.0)
        self.assertEqual(result["health_checks_available"], 0)
        self.assertEqual(result["health_data_completeness_pct"], 0.0)

    def test_sector_score_changes_market_total(self):
        data = {
            "sector": "Technology", "trailing_pe": 25, "revenue_growth": 10,
            "profit_margin": 15, "roe": 15, "rsi_14": 55, "volume_ratio": 1.2,
        }
        weak = compute_all_scores({**data, "sector_strength_score": 0})
        strong = compute_all_scores({**data, "sector_strength_score": 100})
        self.assertGreater(strong["total_score"], weak["total_score"])

    def test_option_liquidity_does_not_recount_spread_proxy(self):
        a = score_options_liquidity({"avg_volume": 600, "avg_oi": 1500, "pct_liquid": 0})
        b = score_options_liquidity({"avg_volume": 600, "avg_oi": 1500, "pct_liquid": 100})
        self.assertEqual(a, b)

    def test_factor_engine_sector_rank_runs_and_negative_pe_is_not_cheapest(self):
        frame = pd.DataFrame([
            {"symbol": "AAA", "sector_label": "Technology", "trailing_pe": -10, "price_to_book": 3,
             "price_to_sales": 3, "dividend_yield": 0, "return_20d_pct": 2, "return_60d_pct": 5},
            {"symbol": "BBB", "sector_label": "Technology", "trailing_pe": 12, "price_to_book": 2,
             "price_to_sales": 2, "dividend_yield": 1, "return_20d_pct": 3, "return_60d_pct": 6},
        ])
        result = compute_factor_scores(frame).set_index("symbol")
        self.assertIn("sector_factor_rank", result.columns)
        self.assertGreaterEqual(result.loc["BBB", "f_value"], result.loc["AAA", "f_value"])

    def test_rolling_validation_skips_overlapping_positions(self):
        dates = pd.bdate_range("2024-01-01", periods=180)
        frame = pd.DataFrame({
            "Close": np.linspace(100, 140, len(dates)),
            "Volume": np.full(len(dates), 1_000_000),
        }, index=dates)

        def always_on(history):
            return pd.Series(True, index=history.index)

        result = evaluate_history(frame, always_on, forward_bars=5, n_windows=4, warmup_bars=30)
        entries = [trade["entry_date"] for trade in result["trades"]]
        positions = [frame.index.get_loc(entry) for entry in entries]
        self.assertTrue(all(b - a >= 5 for a, b in zip(positions, positions[1:])))
        self.assertTrue(result["baseline_returns"])

    def test_cost_model_reduces_return_and_reports_cost(self):
        gross_only = simulate_round_trip(100, 105)
        modeled = simulate_round_trip(
            100, 105, avg_daily_dollar_volume=10_000_000,
            model=CostModel(
                commission_bps=1, half_spread_bps=4, slippage_bps=3,
                base_market_impact_bps=2, impact_at_limit_bps=8,
            ),
        )
        self.assertEqual(modeled["fill_status"], "FILLED")
        self.assertAlmostEqual(gross_only["net_return_pct"], 5.0)
        self.assertLess(modeled["net_return_pct"], modeled["gross_return_pct"])
        self.assertGreater(modeled["round_trip_cost_pct"], 0)

    def test_cost_model_rejects_order_beyond_capacity(self):
        result = simulate_round_trip(
            100, 105, order_notional=100_000, avg_daily_dollar_volume=1_000_000,
            model=CostModel(max_adv_participation=0.05),
        )
        self.assertEqual(result["fill_status"], "REJECTED_CAPACITY")

    def test_point_in_time_store_enforces_availability_and_registers_run(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = PointInTimeStore(temporary)
            record = store.capture_dataframe(
                pd.DataFrame({"symbol": ["AAA"], "score": [72]}),
                "test_scan", as_of="2024-01-01T00:00:00Z",
                available_at="2024-01-02T00:00:00Z", source="test",
            )
            with self.assertRaises(PermissionError):
                store.load_dataframe(record["snapshot_id"], knowledge_time="2024-01-01T12:00:00Z")
            loaded = store.load_dataframe(
                record["snapshot_id"], knowledge_time="2024-01-03T00:00:00Z"
            )
            self.assertEqual(loaded.loc[0, "symbol"], "AAA")
            latest = store.latest_available("test_scan", "2024-01-03T00:00:00Z")
            self.assertEqual(latest["snapshot_id"], record["snapshot_id"])
            experiment_id = store.register_experiment(
                experiment_type="TEST", strategy_name="fixed_rule",
                code_fingerprint="abc", snapshot_ids=[record["snapshot_id"]],
                config={"window": 5}, metrics={"trades": 1},
            )
            self.assertEqual(store.list_experiments().iloc[0]["experiment_id"], experiment_id)

    def test_point_in_time_store_detects_payload_tampering(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = PointInTimeStore(temporary)
            record = store.capture_dataframe(
                pd.DataFrame({"symbol": ["AAA"]}), "test_scan", source="test"
            )
            with open(record["payload_path"], "ab") as handle:
                handle.write(b"tampered")
            with self.assertRaises(IOError):
                store.load_dataframe(record["snapshot_id"])

    def test_news_rss_parser_keeps_safe_metadata(self):
        rss = b"""<?xml version='1.0' encoding='UTF-8'?>
        <rss><channel><item><title>Example &amp; Market Update</title>
        <link>https://example.com/story</link>
        <pubDate>Fri, 18 Sep 2026 08:00:00 GMT</pubDate>
        <description><![CDATA[<b>Short</b> summary]]></description>
        <source>Example News</source></item></channel></rss>"""

        class Response:
            content = rss
            def raise_for_status(self):
                return None

        with patch("app.news.feed.requests.get", return_value=Response()):
            rows, errors = _fetch_rss(
                "https://news.google.com/rss", feed="test", region="US"
            )
        self.assertIsNone(errors)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["headline"], "Example & Market Update")
        self.assertEqual(rows[0]["summary"], "Short summary")

    def test_news_aggregation_deduplicates_headlines(self):
        published = pd.Timestamp.now(tz="UTC").to_pydatetime()
        duplicate = {
            "published_at_utc": published, "headline": "Same market story",
            "publisher": "Publisher", "link": "https://example.com/a", "summary": "",
            "ticker": "", "feed": "test", "region": "US", "article_id": "one",
        }
        with patch("app.news.feed._fetch_rss", side_effect=[([duplicate], None), ([{**duplicate, "article_id": "two"}], None)]):
            frame, errors = fetch_latest_news(regions=["US", "MY"], lookback_days=1)
        self.assertFalse(errors)
        self.assertEqual(len(frame), 1)

    def test_evidence_requires_sample_and_positive_edge_interval(self):
        enough = _compute_metrics([2.0] * 40, forward_bars=5, baseline_returns=[0.0] * 80)
        small = _compute_metrics([2.0] * 10, forward_bars=5, baseline_returns=[0.0] * 20)
        self.assertEqual(enough["evidence_status"], "POSITIVE_EVIDENCE")
        self.assertEqual(small["evidence_status"], "INSUFFICIENT_SAMPLE")

    def test_score_diagnostics_detects_redundant_components(self):
        values = np.arange(30, dtype=float)
        frame = pd.DataFrame({
            "total_score": values * 2,
            "trend_score": values,
            "momentum_score": values * 1.01,
        })
        report = analyze_score_distribution(frame, "total_score")
        self.assertTrue(report["redundancy_flags"])
        self.assertEqual(report["summary"]["scored_rows"], 30)

    def test_ml_training_excludes_unknown_forward_labels(self):
        dates = pd.bdate_range("2024-01-01", periods=140)
        close = np.linspace(100, 130, len(dates))
        history = pd.DataFrame({
            "Open": close, "High": close + 1, "Low": close - 1,
            "Close": close, "Volume": np.full(len(dates), 1_000_000),
        }, index=dates)
        with patch("app.quant.ml_classifier.get_daily_history", return_value=history):
            features, labels = _build_training_data(["AAA"], forward_bars=5)
        self.assertIsNotNone(features)
        self.assertEqual(features.index.max(), dates[-6])
        self.assertEqual(len(features), len(labels))

    def test_pair_scanner_fetches_beyond_old_sixty_symbol_cap(self):
        symbols = [f"T{i:03d}" for i in range(65)]
        with patch("app.quant.pairs.get_daily_history", return_value=pd.DataFrame()) as fetch:
            result = scan_pairs(symbols)
        self.assertTrue(result.empty)
        self.assertEqual(fetch.call_count, len(symbols))


if __name__ == "__main__":
    unittest.main()
