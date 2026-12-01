import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.modules.setdefault("google", MagicMock())
sys.modules.setdefault("google.generativeai", MagicMock())
sys.modules.setdefault("yfinance", MagicMock())
sys.modules.setdefault("finnhub", MagicMock())

from strategy import ai_layer
from strategy.scoring_engine import MAX_POSITIVE_WEIGHT, PENALTIES, WEIGHTS, compute_composite_score


class TestPhase3MomentumAndAI(unittest.TestCase):
    def test_weights_replaced_by_plain_momentum_rank(self):
        self.assertEqual(WEIGHTS, {"momentum_rank": 100})
        self.assertEqual(PENALTIES, {})
        self.assertEqual(MAX_POSITIVE_WEIGHT, 100)

        res = compute_composite_score({"ticker": "AAPL", "ret_3m": 15.0, "ret_6m": 25.0}, [], {})
        self.assertEqual(set(res["sub_scores"].keys()), {"momentum_rank"})
        self.assertGreater(res["composite_score"], 50.0)

    def test_gemini_is_advisory_only_and_never_vetoes(self):
        with patch.object(ai_layer, "_fetch_news_summaries", return_value=[]):
            with patch.object(
                ai_layer,
                "_call_gemini",
                return_value={
                    "ticker": "NVDA",
                    "proceed": False,
                    "conviction": 25,
                    "entry_notes": "Extended",
                    "key_risk": "Valuation",
                    "max_hold_days": 10,
                },
            ):
                out = ai_layer.analyze_candidate({"ticker": "NVDA"}, "risk_on")
                self.assertTrue(out["proceed"])
                self.assertTrue(out["advisory_only"])
                self.assertEqual(out["advisory_flag"], "caution")
                self.assertEqual(out["final_decision"], "advisory_logged")

            with patch.object(ai_layer, "_call_gemini", return_value=None):
                out_fail = ai_layer.analyze_candidate({"ticker": "NVDA"}, "risk_on")
                self.assertTrue(out_fail["proceed"])
                self.assertEqual(out_fail["advisory_flag"], "unavailable")

    def test_weekly_report_ai_advisory_summary_insufficient_data(self):
        from types import SimpleNamespace
        from strategy.weekly_report import compute_ai_advisory_summary

        trades = [
            SimpleNamespace(ticker="AAPL", ai_reason="[favorable] strong", pnl=100.0, pnl_pct=4.0, alpha_pct=1.0),
            SimpleNamespace(ticker="NVDA", ai_reason="[caution] extended", pnl=-50.0, pnl_pct=-2.0, alpha_pct=-3.0),
        ]
        summary = compute_ai_advisory_summary(trades, min_bucket_trades=10)
        self.assertEqual(summary["total_trades"], 2)
        self.assertEqual(summary["by_advisory_flag"]["favorable"]["sample_size"], 1)
        self.assertEqual(summary["by_advisory_flag"]["favorable"]["status"], "insufficient data")
        self.assertEqual(summary["by_advisory_flag"]["caution"]["sample_size"], 1)
        self.assertEqual(summary["by_advisory_flag"]["caution"]["status"], "insufficient data")


if __name__ == "__main__":
    unittest.main()
