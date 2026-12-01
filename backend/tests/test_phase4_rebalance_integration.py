import os
import sys
import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.modules.setdefault("yfinance", MagicMock())
sys.modules.setdefault("finnhub", MagicMock())
sys.modules.setdefault("google", MagicMock())
sys.modules.setdefault("google.generativeai", MagicMock())
if "ib_insync" not in sys.modules:
    ib_mock = MagicMock()
    sys.modules["ib_insync"] = ib_mock

from strategy.candidates import S1_CORE6
from strategy.rebalance_engine import (
    CANONICAL_S1_NAME,
    RebalanceEngine,
    get_active_strategy_name,
    normalize_strategy_name,
)
from strategy.strategy_base import DataView, PortfolioState
from trader import IBKRClient


def _make_bars(n: int = 300, end_date: str = "2026-11-30", drift: float = 0.0005) -> pd.DataFrame:
    dates = pd.bdate_range(end=end_date, periods=n)
    closes = 100.0 * np.exp(np.cumsum(np.full(n, drift)))
    return pd.DataFrame(
        {
            "Open": closes * 0.998,
            "High": closes * 1.005,
            "Low": closes * 0.995,
            "Close": closes,
            "Volume": np.full(n, 1_000_000.0),
        },
        index=dates,
    )


class TestPhase4RebalanceIntegration(unittest.TestCase):
    def test_active_strategy_defaults_to_none_and_normalizes(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ACTIVE_STRATEGY", None)
            self.assertEqual(get_active_strategy_name(None), "none")
        self.assertEqual(normalize_strategy_name("unknown_strat"), "none")
        self.assertEqual(normalize_strategy_name("S1"), CANONICAL_S1_NAME)

    def test_paper_account_du_and_port_verification_fails_closed(self):
        client = IBKRClient(trading_mode="paper")
        client.ib = MagicMock()
        client.ib.managedAccounts.return_value = ["DU1234567"]
        self.assertTrue(client.verify_paper_account())

        # Non-DU live account must fail closed
        client.ib.managedAccounts.return_value = ["U9999999"]
        self.assertFalse(client.verify_paper_account())
        with self.assertRaises(RuntimeError):
            client.assert_paper_only()

        # Live port must fail closed
        client.ib.managedAccounts.return_value = ["DU1234567"]
        client.port = 4003
        self.assertFalse(client.verify_paper_account())

        # Live trading_mode must fail closed
        live_client = IBKRClient(trading_mode="live")
        live_client.ib = MagicMock()
        live_client.ib.managedAccounts.return_value = ["DU1234567"]
        self.assertFalse(live_client.verify_paper_account())

    def test_rebalance_engine_fails_safe_on_disabled_and_stale_data(self):
        engine = RebalanceEngine()
        as_of = date(2026, 11, 30)
        state = PortfolioState(as_of=as_of, cash=5400.0, equity=5400.0)
        empty_dv = DataView(bars={}, as_of=pd.Timestamp(as_of))

        p_disabled = engine.generate_proposal("none", empty_dv, state, as_of=as_of)
        self.assertEqual(p_disabled["status"], "disabled")
        self.assertEqual(p_disabled["orders"], [])

        p_missing = engine.generate_proposal(CANONICAL_S1_NAME, empty_dv, state, as_of=as_of)
        self.assertEqual(p_missing["status"], "blocked_stale_or_missing_data")
        self.assertEqual(p_missing["orders"], [])

        # Stale data (20 days old) must also block
        stale_bars = {sym: _make_bars(300, end_date="2026-11-01") for sym in S1_CORE6 + ["BIL"]}
        stale_dv = DataView(bars=stale_bars, as_of=pd.Timestamp(as_of))
        p_stale = engine.generate_proposal(CANONICAL_S1_NAME, stale_dv, state, as_of=as_of)
        self.assertEqual(p_stale["status"], "blocked_stale_or_missing_data")

    def test_rebalance_proposal_whole_shares_no_leverage(self):
        engine = RebalanceEngine()
        as_of = date(2026, 11, 30)
        bars = {sym: _make_bars(300, end_date="2026-11-30", drift=0.001) for sym in S1_CORE6}
        bars["BIL"] = _make_bars(300, end_date="2026-11-30", drift=0.0001)
        dv = DataView(bars=bars, as_of=pd.Timestamp(as_of))
        state = PortfolioState(as_of=as_of, cash=5400.0, equity=5400.0, positions={"SPY": 2})

        prop = engine.generate_proposal(CANONICAL_S1_NAME, dv, state, as_of=as_of)
        self.assertIn(prop["status"], ("pending_approval", "no_changes_needed"))
        total_w = sum(prop["target_weights"].values())
        self.assertLessEqual(total_w, 1.0 + 1e-6)
        for order in prop["orders"]:
            self.assertIsInstance(order["shares"], int)
            self.assertGreater(order["shares"], 0)
            self.assertIn(order["action"], ("BUY", "SELL"))

    def test_job_data_quality_monitor_is_importable(self):
        from jobs import job_data_quality_monitor
        self.assertTrue(callable(job_data_quality_monitor))

    def test_dual_login_mode_resolution(self):
        import auth
        with patch.object(auth, "IBKR_USERNAME_PAPER", "lucasableson05"), \
             patch.object(auth, "IBKR_PASSWORD_PAPER", "paper-pw"), \
             patch.object(auth, "IBKR_USERNAME_LIVE", "lucasableson06"), \
             patch.object(auth, "IBKR_PASSWORD_LIVE", "live-pw"):
            self.assertEqual(auth.resolve_login_mode("lucasableson05", "paper-pw"), (True, "paper"))
            self.assertEqual(auth.resolve_login_mode("lucasableson06", "live-pw"), (True, "live"))
            self.assertEqual(auth.resolve_login_mode("lucasableson05", "wrong"), (False, None))

    def test_live_account_verification_and_mode_switch(self):
        live_client = IBKRClient(trading_mode="live")
        live_client.ib = MagicMock()
        live_client.ib.managedAccounts.return_value = ["U1234567"]
        self.assertTrue(live_client.verify_live_account())
        live_client.assert_mode_matches_account()

        # DU* paper account must fail in live mode
        live_client.ib.managedAccounts.return_value = ["DU1234567"]
        self.assertFalse(live_client.verify_live_account())
        with self.assertRaises(RuntimeError):
            live_client.assert_mode_matches_account()


if __name__ == "__main__":
    unittest.main()
