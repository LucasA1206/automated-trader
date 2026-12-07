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
sys.modules.setdefault("apscheduler", MagicMock())
sys.modules.setdefault("apscheduler.schedulers", MagicMock())
sys.modules.setdefault("apscheduler.schedulers.background", MagicMock())
sys.modules.setdefault("apscheduler.triggers", MagicMock())
sys.modules.setdefault("apscheduler.triggers.cron", MagicMock())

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
    rng = np.random.default_rng(42)
    rets = drift + rng.normal(0.0, 0.005, size=n)
    closes = 100.0 * np.exp(np.cumsum(rets))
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

    def test_dual_login_mode_resolution(self):
        import auth
        with patch.object(auth, "IBKR_USERNAME_PAPER", "lucasableson05"), \
             patch.object(auth, "IBKR_PASSWORD_PAPER", "paper-pw"), \
             patch.object(auth, "IBKR_USERNAME_LIVE", "lucasableson06"), \
             patch.object(auth, "IBKR_PASSWORD_LIVE", "live-pw"):
            self.assertEqual(auth.resolve_login_mode("lucasableson05", "paper-pw"), (True, "paper"))
            self.assertEqual(auth.resolve_login_mode("lucasableson06", "live-pw"), (True, "live"))
            self.assertEqual(auth.resolve_login_mode("lucasableson05", "wrong"), (False, None))

    def test_execution_allowed_paper_and_live_switch(self):
        from jobs import _is_execution_allowed

        def _make_get_setting(values):
            return lambda _db, key, default="": values.get(key, default)

        with patch("jobs.log_event"):
            with patch("jobs.get_setting", side_effect=_make_get_setting({
                "trader_enabled": "true",
                "trading_mode": "paper",
                "live_trading_enabled": "false",
            })):
                self.assertTrue(_is_execution_allowed(MagicMock(), "TestJob"))

            with patch("jobs.get_setting", side_effect=_make_get_setting({
                "trader_enabled": "true",
                "trading_mode": "live",
                "live_trading_enabled": "false",
            })):
                self.assertFalse(_is_execution_allowed(MagicMock(), "TestJob"))

            with patch("jobs.get_setting", side_effect=_make_get_setting({
                "trader_enabled": "true",
                "trading_mode": "live",
                "live_trading_enabled": "true",
            })):
                self.assertTrue(_is_execution_allowed(MagicMock(), "TestJob"))

            with patch("jobs.get_setting", side_effect=_make_get_setting({
                "trader_enabled": "false",
                "trading_mode": "paper",
            })):
                self.assertFalse(_is_execution_allowed(MagicMock(), "TestJob"))

    def test_scheduler_includes_monthly_rebalance(self):
        from unittest.mock import NonCallableMock
        from scheduler import create_scheduler
        sched = create_scheduler()
        if isinstance(sched, NonCallableMock) or hasattr(sched.add_job, "call_args_list"):
            job_ids = {call.kwargs.get("id") for call in sched.add_job.call_args_list}
        else:
            job_ids = {j.id for j in sched.get_jobs()}
        self.assertIn("monthly_rebalance", job_ids)
        self.assertIn("eod_snapshot", job_ids)
        self.assertIn("weekly_report", job_ids)
        self.assertNotIn("pre_market_scan", job_ids)
        self.assertNotIn("entry_monitor", job_ids)
        self.assertNotIn("exit_monitor", job_ids)
        self.assertNotIn("data_quality_monitor", job_ids)

    def test_monthly_rebalance_auto_executes_in_paper_without_manual_approval(self):
        from jobs import job_monthly_rebalance_preview

        fake_db = MagicMock()
        settings = {
            "trader_enabled": "true",
            "trading_mode": "paper",
            "live_trading_enabled": "false",
            "rebalance_auto_execute": "true",
            "active_strategy": CANONICAL_S1_NAME,
        }
        today_str = date.today().isoformat()
        bars = {sym: _make_bars(300, end_date=today_str, drift=0.001) for sym in S1_CORE6}
        bars["BIL"] = _make_bars(300, end_date=today_str, drift=0.0001)
        dv = DataView(bars=bars, as_of=pd.Timestamp(today_str))

        fake_client = MagicMock()
        fake_client.connect.return_value = True
        fake_client.get_account_summary.return_value = {"TotalCashValue": 5400.0, "NetLiquidation": 5400.0}
        fake_client.get_positions.return_value = []

        with patch("jobs.SessionLocal", return_value=fake_db), \
             patch("jobs.get_setting", side_effect=lambda _d, k, default="": settings.get(k, default)), \
             patch("jobs.set_setting") as mock_set_setting, \
             patch("jobs.log_event"), \
             patch("jobs.IBKRClient", return_value=fake_client), \
             patch("strategy.market_calendar.is_nyse_trading_day", return_value=True), \
             patch("jobs.is_market_open", return_value=True), \
             patch("strategy.rebalance_engine.get_active_strategy_name", return_value=CANONICAL_S1_NAME), \
             patch("strategy.rebalance_engine.build_live_data_view", return_value=(dv, [])), \
             patch.object(RebalanceEngine, "save_proposal"), \
             patch("strategy.rebalance_engine.record_rebalance_to_ai_analysis"), \
             patch.object(RebalanceEngine, "execute_proposal", return_value={"proposal_id": "p1", "status": "executed"}) as mock_exec:
            job_monthly_rebalance_preview(force=False)
            mock_exec.assert_called_once()
            self.assertTrue(any(c.args[1] == "last_monthly_rebalance_ym_paper" for c in mock_set_setting.call_args_list))

    def test_record_rebalance_to_ai_analysis_logs_bought_and_not_bought(self):
        import json
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from database import Base
        from models import AIPick, ScanResult
        from strategy.rebalance_engine import record_rebalance_to_ai_analysis

        engine_sql = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(bind=engine_sql)
        Session = sessionmaker(bind=engine_sql)
        db = Session()
        try:
            as_of = date(2026, 12, 4)
            bars = {sym: _make_bars(300, end_date="2026-12-04", drift=0.001) for sym in S1_CORE6}
            # Make DBC downtrend so it is NOT bought
            bars["DBC"] = _make_bars(300, end_date="2026-12-04", drift=-0.001)
            bars["BIL"] = _make_bars(300, end_date="2026-12-04", drift=0.0001)
            dv = DataView(bars=bars, as_of=pd.Timestamp(as_of))
            state = PortfolioState(as_of=as_of, cash=5400.0, equity=5400.0)
            reb = RebalanceEngine()
            prop = reb.generate_proposal(CANONICAL_S1_NAME, dv, state, as_of=as_of)

            record_rebalance_to_ai_analysis(db, prop, dv, state)

            sr = db.query(ScanResult).filter(ScanResult.scan_date == as_of).first()
            self.assertIsNotNone(sr)
            cands = {c["ticker"]: c for c in json.loads(sr.candidates_json)}
            self.assertEqual(set(cands.keys()), set(S1_CORE6))
            self.assertFalse(cands["DBC"]["proceed"])
            self.assertEqual(cands["DBC"]["final_decision"], "NOT BOUGHT")
            self.assertIn("SMA", cands["DBC"]["entry_notes"])

            picks = db.query(AIPick).filter(AIPick.scan_date == as_of).all()
            self.assertGreater(len(picks), 0)
            self.assertNotIn("DBC", {p.ticker for p in picks})
        finally:
            db.close()

    def test_get_strategy_status_returns_fx_rate_without_name_error(self):
        import api_server
        with patch.object(api_server, "get_fx_rate", return_value={"rate": 1.52}), \
             patch.object(api_server, "get_setting", side_effect=lambda _d, k, default="": {
                 "trading_mode": "paper",
                 "live_trading_enabled": "false",
                 "active_strategy": "none",
             }.get(k, default)):
            res = api_server.get_strategy_status(db=MagicMock())
            self.assertEqual(res["usd_aud_rate"], 1.52)
            self.assertEqual(res["trading_mode"], "paper")
            self.assertFalse(res["live_trading_enabled"])


if __name__ == "__main__":
    unittest.main()
