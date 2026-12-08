"""Unit tests for AutomatedExecutor, reconciliation, protective stops, promotion gate, and kill switch."""
from __future__ import annotations

import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from database import get_setting, set_setting
from models import Base, PendingExitIntent, SystemAlert, Trade
from strategy import universe_map as um
from strategy.executor import AutomatedExecutor, execute_pending_exits
from strategy.promotion_gate import attempt_auto_promotion, evaluate_promotion_gate, trigger_kill_switch
from strategy.reconciliation import RECON_HALT_KEY, ensure_protective_stops, reconcile_broker_state


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    try:
        yield s
    finally:
        s.close()


class FakeIBKR:
    def __init__(self, nlv=5000.0, cash=5000.0, positions=None, open_orders=None, live_ok=True):
        self.nlv = nlv
        self.cash = cash
        self.positions = list(positions or [])
        self.open_orders = list(open_orders or [])
        self.live_ok = live_ok
        self.buys = []
        self.sells = []
        self.stops = []
        self.cancelled_all = 0

    def assert_mode_matches_account(self):
        return None

    def verify_live_account(self):
        return self.live_ok

    def get_account_summary(self):
        return {"NetLiquidation": self.nlv, "TotalCashValue": self.cash}

    def get_positions(self):
        return list(self.positions)

    def get_open_orders(self):
        return list(self.open_orders)

    def check_tradability(self, sym, exchange="SMART", currency="USD"):
        return {"ok": True}

    def place_limit_buy_order(self, ticker, shares, limit_price):
        self.buys.append((ticker, shares, limit_price))
        self.positions.append({"ticker": ticker, "shares": shares})
        return {"success": True, "ticker": ticker, "shares": shares, "price": limit_price, "fees": 1.0, "order_id": f"B{len(self.buys)}"}

    def place_sell_order(self, ticker, shares):
        self.sells.append((ticker, shares))
        self.positions = [p for p in self.positions if p["ticker"] != ticker]
        return {"success": True, "ticker": ticker, "shares": shares, "price": 100.0, "fees": 1.0, "order_id": f"S{len(self.sells)}"}

    def place_stop_order(self, ticker, shares, stop_price):
        self.stops.append((ticker, shares, stop_price))
        self.open_orders.append({"ticker": ticker, "action": "SELL", "order_type": "STP", "shares": shares, "status": "Submitted"})
        return {"success": True, "order_id": f"STP{len(self.stops)}"}

    def cancel_all_orders_for_ticker(self, ticker):
        self.open_orders = [o for o in self.open_orders if o["ticker"] != ticker]
        return 1

    def cancel_all_open_orders(self):
        n = len(self.open_orders)
        self.open_orders = []
        self.cancelled_all += n
        return n


def _bars_all_up(end="2025-07-01"):
    syms = ["SPY", "QQQ", "EFA", "EEM", "GLD", "IEF", "BIL"]
    out = {}
    for i, s in enumerate(syms):
        rng = np.random.default_rng(i + 1)
        drift = 0.0001 if s == "BIL" else 0.0009
        c = 100.0 * np.cumprod(1 + rng.normal(drift, 0.004, 400))
        idx = pd.bdate_range(end=end, periods=400)
        out[s] = pd.DataFrame({"Open": c, "High": c * 1.005, "Low": c * 0.995, "Close": c, "Volume": 1e6}, index=idx)
    return out


# ---------------- idempotency & stale data ----------------
def test_executor_idempotency_prevents_duplicate_orders(db):
    bars = _bars_all_up("2025-07-01")
    client = FakeIBKR(nlv=5000.0, cash=5000.0)
    ex = AutomatedExecutor()

    r1 = ex.run_cycle(db, client, as_of=date(2025, 7, 2), expected_last_bar_date=date(2025, 7, 1), bars_override=bars, force_rebalance=True)
    assert r1["status"] == "executed"
    assert r1["strategy"] == "S06_gem_plus_gold"
    first_buys = len(client.buys)
    assert first_buys == 2  # Top-2 risk-on at 50% each

    # Reset client positions to empty to simulate a crash/retry on the same day: idempotency key blocks re-buy!
    client.positions = []
    client.cash = 5000.0
    r2 = ex.run_cycle(db, client, as_of=date(2025, 7, 2), expected_last_bar_date=date(2025, 7, 1), bars_override=bars, force_rebalance=True)
    assert r2["status"] == "executed"
    assert len(client.buys) == first_buys
    assert any(o.get("status") == "skipped_idempotent" for o in r2["orders"])


def test_executor_skips_and_alerts_on_stale_data(db):
    bars = _bars_all_up("2025-06-25")  # stale vs expected 2025-07-01
    client = FakeIBKR(nlv=5000.0, cash=5000.0)
    r = AutomatedExecutor().run_cycle(db, client, as_of=date(2025, 7, 2), expected_last_bar_date=date(2025, 7, 1), bars_override=bars, force_rebalance=True)
    assert r["status"] == "skipped_bad_data"
    assert len(client.buys) == 0
    assert db.query(SystemAlert).filter(SystemAlert.category == "data_quality").count() == 1


def test_pending_exit_queued_when_closed_and_executed_at_open(db):
    bars = _bars_all_up("2025-07-01")
    # Hold a position that is NOT in the universe so target weight = 0
    db.add(Trade(ticker="OLD", shares=10, buy_price=50.0, status="open", mode="paper"))
    db.commit()
    client = FakeIBKR(nlv=5000.0, cash=4000.0, positions=[{"ticker": "OLD", "shares": 10}])
    bars["OLD"] = bars["SPY"].copy()

    r = AutomatedExecutor().run_cycle(db, client, as_of=date(2025, 7, 2), expected_last_bar_date=date(2025, 7, 1), bars_override=bars, force_rebalance=True, market_open=False)
    assert r["status"] == "executed"
    assert len(client.sells) == 0
    assert db.query(PendingExitIntent).filter(PendingExitIntent.ticker == "OLD", PendingExitIntent.status == "pending").count() == 1

    res = execute_pending_exits(db, client, "paper", date(2025, 7, 2))
    assert len(res) == 1 and res[0]["result"]["success"]
    assert db.query(PendingExitIntent).filter(PendingExitIntent.ticker == "OLD", PendingExitIntent.status == "filled").count() == 1
    # Re-running does nothing
    assert execute_pending_exits(db, client, "paper", date(2025, 7, 2)) == []


# ---------------- reconciliation ----------------
def test_reconciliation_clean_and_divergence_halts(db):
    db.add(Trade(ticker="SPY", shares=5, buy_price=500.0, status="open", mode="paper"))
    db.commit()
    client = FakeIBKR(
        nlv=5000.0, cash=2500.0,
        positions=[{"ticker": "SPY", "shares": 5}],
        open_orders=[{"ticker": "SPY", "action": "SELL", "order_type": "STP", "shares": 5, "status": "Submitted"}],
    )
    ok_rep = reconcile_broker_state(db, client, "paper")
    assert ok_rep.ok and get_setting(db, RECON_HALT_KEY, "false") == "false"

    # Introduce divergence (missing stop + share mismatch)
    client.positions = [{"ticker": "SPY", "shares": 7}]
    client.open_orders = []
    bad_rep = reconcile_broker_state(db, client, "paper")
    assert not bad_rep.ok
    assert get_setting(db, RECON_HALT_KEY, "false") == "true"
    assert bad_rep.stop_coverage["SPY"] == "missing"

    # AutomatedExecutor must now refuse to trade
    halt_res = AutomatedExecutor().run_cycle(db, client, as_of=date(2025, 7, 2), expected_last_bar_date=date(2025, 7, 1))
    assert halt_res["status"] == "halted" and halt_res["reason"] == "reconciliation_halted"


def test_ensure_protective_stops_skips_cash_etf(db):
    client = FakeIBKR(positions=[{"ticker": "SPY", "shares": 5}, {"ticker": "BIL", "shares": 20}])
    placed = ensure_protective_stops(db, client, {"SPY": 450.0, "BIL": 80.0}, "paper")
    assert len(placed) == 1 and placed[0]["ticker"] == "SPY"


# ---------------- promotion gate ----------------
def test_promotion_gate_blocks_then_promotes_when_all_pass(db, tmp_path):
    bt_pass = tmp_path / "bt_pass.json"
    bt_pass.write_text(json.dumps({"gate": {"passed": True, "oos_sharpe": 0.75, "max_dd": 0.18, "mc_p95_dd": 0.35}}))
    bt_fail = tmp_path / "bt_fail.json"
    bt_fail.write_text(json.dumps({"gate": {"passed": False, "oos_sharpe": 0.30, "max_dd": 0.19, "mc_p95_dd": 0.41}}))

    today = date(2026, 12, 8)
    set_setting(db, "paper_started_at", (today - timedelta(days=60)).isoformat())
    set_setting(db, "paper_rebalances_completed", "2")
    set_setting(db, "paper_stops_verified", "true")
    set_setting(db, "paper_tracking_error_annualised", "0.008")
    set_setting(db, "paper_max_exposure_usd", "4200.00")
    set_setting(db, "drill_alerting_verified", "true")
    set_setting(db, "drill_kill_switch_verified", "true")
    set_setting(db, "drill_outage_verified", "true")

    # Fails if backtest gate failed
    ev_fail = evaluate_promotion_gate(db, today=today, backtest_json_path=bt_fail)
    assert not ev_fail.passed and "backtest_gate" in ev_fail.to_dict()["blockers"]

    # Passes when backtest passes, but refuses if live account unverified
    res_no_live = attempt_auto_promotion(db, live_client=FakeIBKR(live_ok=False), today=today, backtest_json_path=bt_pass)
    assert not res_no_live["promoted"] and get_setting(db, "trading_mode", "paper") == "paper"

    # Promotes cleanly when live account verified
    res_ok = attempt_auto_promotion(db, live_client=FakeIBKR(live_ok=True), today=today, backtest_json_path=bt_pass)
    assert res_ok["promoted"] and get_setting(db, "trading_mode", "paper") == "live"
    assert float(get_setting(db, "live_exposure_cap_usd", "0")) == pytest.approx(4200.0)


# ---------------- kill switch ----------------
def test_kill_switch_flattens_and_halts_executor(db):
    db.add(Trade(ticker="QQQ", shares=4, buy_price=400.0, status="open", mode="paper"))
    db.commit()
    client = FakeIBKR(
        positions=[{"ticker": "QQQ", "shares": 4}],
        open_orders=[{"ticker": "QQQ", "action": "SELL", "order_type": "STP", "shares": 4, "status": "Submitted"}],
    )
    out = trigger_kill_switch(db, client, actor="owner", reason="drill")
    assert out["status"] == "halted" and out["cancelled_orders"] == 1 and len(client.sells) == 1
    assert get_setting(db, "trader_enabled", "true") == "false"

    res = AutomatedExecutor().run_cycle(db, client, as_of=date(2025, 7, 2), expected_last_bar_date=date(2025, 7, 1))
    assert res["status"] == "halted" and res["reason"] == "kill_switch_active"
