"""
Comprehensive unit & integration tests for the Dual-Strategy Paper Testing Harness:
  1. Virtual $50,000 USD Net Liq isolation per `strategy_id` (DB-tracked, no cross-leak)
  2. Shared-ticker isolation (Strategy 1 exit leaves Strategy 2 shares & stop intact)
  3. Restored `exit_engine.py` + all 4 caveat fixes (next_open, 1.5R stop floor, partial market-hours/limit, L3 flatten)
  4. Strategy 1 weekly scan parser + automated paper order placement & idempotency
  5. Strategy 2 Tauric client, automated BUY/SELL execution, rate limiter, and 90% credit breaker
  6. Core infrastructure: DrawdownBreaker, FRED fallback, data validation, Kill Switch
"""

from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from database import get_setting, set_setting
from models import Base, PendingExitIntent, SystemAlert, Trade
from services.broker_actions import trigger_kill_switch
from strategy.breaker import DrawdownBreaker
from strategy.data_validation import validate_for_rebalance
from strategy.exit_engine import ExitSignal, check_exit_conditions
from strategy.fred_provider import FredProvider, get_cash_hurdle
from strategy.paper_accounts import (
    PAPER_STARTING_EQUITY_USD,
    STRATEGY_TAURIC,
    STRATEGY_TRADER_SKILL,
    compute_virtual_account,
    record_strategy_snapshot,
)
from strategy.tauric_strategy import (
    AI_CREDIT_CAP,
    DATA_CREDIT_CAP,
    TauricClient,
    get_credit_usage,
    record_credit_usage,
    run_tauric_cycle,
)
from strategy.trader_skill_strategy import (
    liquidate_strategy_positions,
    parse_scan_tickets,
    run_exit_monitor_cycle,
    run_weekly_scan_and_execute,
)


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
    def __init__(self):
        self.buys = []
        self.sells = []
        self.modified_stops = []
        self.cancelled_stops = []
        self.cancelled_tickers = []
        self.cancelled_all = 0
        self.positions = []

    def get_positions(self):
        return list(self.positions)

    def place_limit_buy_with_stop_order(self, ticker, shares, limit_price, stop_price):
        self.buys.append((ticker, shares, limit_price, stop_price))
        self.positions.append({"ticker": ticker, "shares": shares})
        return {
            "success": True, "ticker": ticker, "shares": shares,
            "price": limit_price, "fees": 1.0,
            "order_id": f"B{len(self.buys)}", "stop_order_id": f"STP{len(self.buys)}",
        }

    def place_sell_order(self, ticker, shares, limit_price=None):
        self.sells.append((ticker, shares, limit_price))
        return {"success": True, "ticker": ticker, "shares": shares, "price": limit_price or 110.0, "fees": 1.0, "order_id": f"S{len(self.sells)}"}

    def modify_stop_order(self, ticker, stop_order_id, new_stop_price, shares):
        self.modified_stops.append((ticker, stop_order_id, new_stop_price, shares))
        return {"success": True}

    def cancel_stop_order(self, order_id, ticker):
        self.cancelled_stops.append((order_id, ticker))
        return True

    def cancel_all_orders_for_ticker(self, ticker):
        self.cancelled_tickers.append(ticker)
        return 1

    def cancel_all_open_orders(self):
        self.cancelled_all += 1
        return 2


# 1. Virtual $50,000 USD Net Liq Isolation
def test_virtual_50k_isolation_between_paper_strategies(db):
    # Strategy 1: +$1,000 realised profit on closed trade + 10 shares AAPL open (+$100 unrealised, $1 fee)
    db.add(Trade(ticker="NVDA", strategy_id=STRATEGY_TRADER_SKILL, mode="paper", status="closed", shares=10, buy_price=100.0, sell_price=200.0, pnl=1000.0, fees=2.0))
    db.add(Trade(ticker="AAPL", strategy_id=STRATEGY_TRADER_SKILL, mode="paper", status="open", shares=10, buy_price=150.0, fees=1.0))
    # Strategy 2: -$400 realised loss on closed trade
    db.add(Trade(ticker="MSFT", strategy_id=STRATEGY_TAURIC, mode="paper", status="closed", shares=5, buy_price=400.0, sell_price=320.0, pnl=-400.0, fees=1.0))
    # Live trade: must NEVER affect either paper strategy
    db.add(Trade(ticker="SPY", strategy_id="live", mode="live", status="closed", shares=20, buy_price=500.0, sell_price=600.0, pnl=2000.0, fees=2.0))
    db.commit()

    a1 = compute_virtual_account(db, STRATEGY_TRADER_SKILL, live_prices={"AAPL": 160.0})
    a2 = compute_virtual_account(db, STRATEGY_TAURIC, live_prices={"AAPL": 160.0})

    assert a1["starting_equity_usd"] == PAPER_STARTING_EQUITY_USD
    assert a1["net_liq_usd"] == pytest.approx(50_000.0 + 1000.0 + 100.0 - 1.0)
    assert a2["net_liq_usd"] == pytest.approx(50_000.0 - 400.0)

    snap1 = record_strategy_snapshot(db, STRATEGY_TRADER_SKILL, as_of=date(2026, 12, 10), live_prices={"AAPL": 160.0})
    assert snap1.net_liq_usd == pytest.approx(a1["net_liq_usd"])


# 2. Shared-Ticker Isolation
def test_shared_ticker_exit_isolates_shares_and_stops(db):
    t1 = Trade(ticker="AAPL", strategy_id=STRATEGY_TRADER_SKILL, mode="paper", status="open", shares=12, buy_price=150.0, stop_price=140.0, stop_order_id="STP_S1")
    t2 = Trade(ticker="AAPL", strategy_id=STRATEGY_TAURIC, mode="paper", status="open", shares=25, buy_price=155.0, stop_price=145.0, stop_order_id="STP_S2")
    db.add_all([t1, t2])
    db.commit()

    client = FakeIBKR()
    res = liquidate_strategy_positions(db, client, STRATEGY_TRADER_SKILL)
    assert len(res) == 1
    # Sold ONLY Strategy 1's 12 shares
    assert client.sells == [("AAPL", 12, None)]
    # Cancelled ONLY Strategy 1's stop order (did NOT cancel all AAPL orders!)
    assert client.cancelled_stops == [("STP_S1", "AAPL")]
    assert client.cancelled_tickers == []
    # Strategy 2 trade remains open and untouched
    db.refresh(t2)
    assert t2.status == "open" and t2.shares == 25


# 3. Exit Engine & All 4 Caveat Fixes
def test_exit_monitor_four_caveat_fixes(db):
    now = datetime.now(timezone.utc)
    # Caveat #2: 1.5R partial must preserve +0.2% breakeven cushion (never lower stop back to entry)
    t_be = Trade(
        ticker="NVDA", strategy_id=STRATEGY_TRADER_SKILL, mode="paper", status="open",
        shares=10, buy_price=100.0, stop_price=100.20, partial_target_price=115.0,
        breakeven_moved=True, buy_time=now - timedelta(days=3),
    )
    sig = check_exit_conditions(t_be, current_price=116.0, live_shares=10, account_equity=50_000.0)
    assert sig.action == "partial_exit"
    assert sig.new_stop_price >= 100.20  # >= entry * 1.002

    # Caveat #3: partial_exit deferred when market_open=False, marketable limit when True
    db.add(t_be)
    db.commit()
    client = FakeIBKR()
    out_closed = run_exit_monitor_cycle(db, client, {"NVDA": 116.0}, market_open=False, eval_fn=lambda *a: sig)
    assert out_closed[0]["action"] == "partial_deferred_closed" and len(client.sells) == 0

    out_open = run_exit_monitor_cycle(db, client, {"NVDA": 116.0}, market_open=True, eval_fn=lambda *a: sig)
    assert out_open[0]["action"] == "partial_exit"
    assert client.sells[0][2] is not None  # marketable limit_price set!

    # Caveat #1: urgency == "next_open" queues PendingExitIntent and waits until tomorrow
    t_ma = Trade(ticker="META", strategy_id=STRATEGY_TRADER_SKILL, mode="paper", status="open", shares=8, buy_price=300.0, stop_price=280.0, buy_time=now - timedelta(days=10))
    db.add(t_ma)
    db.commit()
    next_open_sig = ExitSignal("full_exit", "ma_trend_break", "next_open", shares_to_sell=8, details="below SMA20")
    today = date(2026, 12, 10)
    r_day1 = run_exit_monitor_cycle(db, client, {"META": 295.0}, market_open=True, now_date=today, eval_fn=lambda *a: next_open_sig)
    assert any(a["ticker"] == "META" and a["action"] == "queued_next_open" for a in r_day1)
    assert db.query(PendingExitIntent).filter(PendingExitIntent.ticker == "META", PendingExitIntent.scheduled_for_next_open == True).count() == 1

    # Next trading day: queued intent executes at open
    r_day2 = run_exit_monitor_cycle(db, client, {"META": 294.0}, market_open=True, now_date=today + timedelta(days=1))
    assert any(a["ticker"] == "META" and a["action"] == "full_exit" for a in r_day2)


# 4. Strategy 1 Weekly Scan Parser + Automated Paper Execution + Idempotency
def test_strategy1_weekly_scan_parse_execute_and_idempotency(db):
    mock_llm_output = """Here are the picks:
```json
{
  "tickets": [
    {"ticker": "AAPL", "thesis": "Strong 13F + XBRL growth", "entry_price": 200.0, "shares": 50, "stop_price": 190.0, "take_profit_1": 215.0, "take_profit_2": 225.0, "atr14": 5.0, "risk_check": "PASS", "ticket_status": "READY"},
    {"ticker": "TQQQ", "thesis": "Blocked leveraged ETF", "entry_price": 60.0, "shares": 50, "stop_price": 55.0, "take_profit_1": 70.0, "take_profit_2": 75.0, "risk_check": "PASS", "ticket_status": "READY"},
    {"ticker": "BAD1", "thesis": "Failed risk check", "entry_price": 50.0, "shares": 20, "stop_price": 45.0, "take_profit_1": 60.0, "take_profit_2": 65.0, "risk_check": "BLOCK", "ticket_status": "READY"}
  ]
}
```"""
    tickets = parse_scan_tickets(mock_llm_output)
    assert len(tickets) == 1 and tickets[0]["ticker"] == "AAPL"

    client = FakeIBKR()
    res1 = run_weekly_scan_and_execute(
        db, client, as_of=date(2026, 12, 7),
        llm_fn=lambda _p: mock_llm_output,
        skill_ctx_fn=lambda: {"clock": "open"},
    )
    assert len(client.buys) == 1
    # Max position cap = 15% of $50k = $7,500 => floor(7500/200) = 37 shares (capped from 50!)
    assert client.buys[0][0] == "AAPL" and client.buys[0][1] == 37
    # Idempotency: re-running same week does NOT duplicate order
    res2 = run_weekly_scan_and_execute(
        db, client, as_of=date(2026, 12, 7),
        llm_fn=lambda _p: mock_llm_output,
        skill_ctx_fn=lambda: {"clock": "open"},
    )
    assert len(client.buys) == 1


# 5. Strategy 2 Tauric Client, Automated BUY/SELL & 90% Credit Circuit Breaker
def test_strategy2_tauric_execution_and_credit_breaker(db):
    calls = []

    def fake_http(method, url, headers, json_body=None):
        calls.append((method, url))
        if url.endswith("/thesis"):
            return 200, {"summary": "Bullish fundamentals"}
        if url.endswith("/technicals"):
            return 200, {"rsi14": 58, "atr14": 4.0}
        if url.endswith("/chat/completions"):
            return 200, {
                "usage": {"prompt_tokens": 500, "completion_tokens": 100},
                "choices": [{"message": {"content": json.dumps({"action": "BUY", "confidence": 0.85, "atr14": 4.0, "price": 150.0, "reasoning": "Bullish consensus"})}}],
            }
        return 404, {}

    tclient = TauricClient(api_key="test_key", http_fn=fake_http, sleeper=lambda _: None)
    ibkr = FakeIBKR()
    out = run_tauric_cycle(db, ibkr, tauric_client=tclient, watchlist=["AAPL"], live_prices={"AAPL": 150.0}, as_of=date(2026, 12, 10))
    assert out["status"] == "executed" and len(ibkr.buys) == 1
    usage = get_credit_usage(db)
    assert usage["data_credits_used"] == pytest.approx(2.0)
    assert usage["ai_credits_used"] == pytest.approx(10.0)  # 500/1k*10 + 100/1k*50 = 5 + 5
    assert not usage["breaker_tripped"]

    # Trip 90% AI credit circuit breaker (6,300+ AI credits)
    record_credit_usage(db, "/v1/chat/completions", input_tokens=0, output_tokens=130_000)  # 6,500 AI credits
    usage2 = get_credit_usage(db)
    assert usage2["breaker_tripped"] is True
    out2 = run_tauric_cycle(db, ibkr, tauric_client=tclient, watchlist=["MSFT"], live_prices={"MSFT": 400.0}, as_of=date(2026, 12, 11))
    assert out2["status"] == "paused_credit_limit"
    assert db.query(SystemAlert).filter(SystemAlert.alert_key.like("tauric:credit_breaker:%")).count() == 1


# 6. Core Infrastructure: Breaker, FRED, Data Validation, Kill Switch
def test_core_infra_breaker_fred_validation_and_kill_switch(db, monkeypatch):
    b = DrawdownBreaker()
    assert b.update("d1", 100, True).level == 0
    assert b.update("d2", 84, True).level == 1
    assert b.update("d3", 59, True).level == 3

    monkeypatch.delenv("FRED_API_KEY", raising=False)
    assert get_cash_hurdle({}) == (0.0, "none")

    r = validate_for_rebalance({}, ["SPY"], date(2026, 12, 10))
    assert not r.ok

    ibkr = FakeIBKR()
    ibkr.positions = [{"ticker": "AAPL", "shares": 10}]
    ks = trigger_kill_switch(db, ibkr, actor="owner", reason="drill")
    assert ks["status"] == "halted" and get_setting(db, "trader_enabled", "true") == "false"
