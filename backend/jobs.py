"""
jobs.py — Scheduled Jobs for Dual-Strategy Paper Testing & Live Account
=======================================================================
Scheduled jobs (Eastern Time):
  Mon 08:30 ET          job_trader_skill_weekly_scan — Strategy 1 weekly NASDAQ scan & paper orders
  Mon-Fri 09:00-15:55/5m job_exit_monitor            — Strategy 1 restored exit monitor (4 caveats fixed)
  Mon/Thu 09:45 ET      job_tauric_agents_cycle      — Strategy 2 Tauric TradingAgents cycle (90% credit guard)
  Mon-Fri 16:15 ET      job_eod_snapshot             — Daily virtual $50k snapshots (Paper) + Live snapshot
  Mon-Fri 16:25 ET      job_daily_reconciliation     — Broker position/order/cash reconciliation
  Sat 09:00 ET          job_weekly_report            — Observational weekly narrative report
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone

import pytz

from database import SessionLocal, get_setting, log_event
from models import AccountSnapshot, Trade
from strategy.paper_accounts import (
    PAPER_STRATEGIES,
    STRATEGY_TRADER_SKILL,
    record_strategy_snapshot,
)
from trader import IBKRClient

logger = logging.getLogger(__name__)
_ET = pytz.timezone("America/New_York")

_persistent_client: IBKRClient | None = None
_persistent_client_lock = threading.Lock()


def start_persistent_keepalive(trading_mode: str = "paper") -> None:
    global _persistent_client
    with _persistent_client_lock:
        if _persistent_client is not None:
            return
        client = IBKRClient(trading_mode=trading_mode)
        if client.connect():
            client.start_keepalive(interval=30)
            _persistent_client = client
            logger.info("Persistent IBKR keepalive started (mode=%s).", trading_mode)
        else:
            logger.warning("Persistent IBKR keepalive: could not connect on startup.")


def stop_persistent_keepalive() -> None:
    global _persistent_client
    with _persistent_client_lock:
        if _persistent_client is not None:
            _persistent_client.disconnect()
            _persistent_client = None
            logger.info("Persistent IBKR keepalive stopped.")


def is_market_open() -> bool:
    from strategy.market_calendar import is_nyse_market_open
    return is_nyse_market_open()


def _is_paper_automation_allowed(db, job_name: str) -> bool:
    if get_setting(db, "kill_switch_halted", "false").lower() == "true":
        logger.warning("[%s] kill_switch_halted is true — skipping.", job_name)
        return False
    if get_setting(db, "trader_enabled", "true").lower() != "true":
        logger.info("[%s] trader_enabled is false — skipping.", job_name)
        return False
    return True


def _fetch_live_prices_from_ibkr(client) -> dict[str, float]:
    prices: dict[str, float] = {}
    try:
        for p in (client.get_positions() or []):
            t = p.get("ticker")
            px = float(p.get("market_price") or p.get("current_price") or p.get("avg_cost") or 0.0)
            if t and px > 0:
                prices[t] = px
    except Exception:
        pass
    return prices


def liquidate_legacy_s06_paper_positions(db=None) -> dict:
    """Sell all open positions in the IBKR paper account not owned by the 2 new paper strategies."""
    own_session = db is None
    if own_session:
        db = SessionLocal()
    try:
        client = IBKRClient(trading_mode="paper")
        if not client.connect(retries=2, delay=2):
            return {"status": "unavailable", "message": "IBKR paper gateway not reachable"}
        try:
            positions = client.get_positions() or []
            active_new = {
                t.ticker
                for t in db.query(Trade)
                .filter(Trade.mode == "paper", Trade.strategy_id.in_(PAPER_STRATEGIES), Trade.status.in_(["open", "sold_half"]))
                .all()
            }
            closed = []
            for p in positions:
                sym = p.get("ticker")
                sh = int(round(float(p.get("shares") or 0)))
                if sym and sh > 0 and sym not in active_new:
                    client.cancel_all_orders_for_ticker(sym)
                    res = client.place_sell_order(sym, sh)
                    closed.append({"ticker": sym, "shares": sh, "result": res})
            # Also cancel any orphaned GTC orders (e.g., old BIL OCA sell LMT/STP) for non-active tickers
            cancelled_orphans = 0
            for o in (client.get_open_orders() or []):
                osym = o.get("ticker")
                if osym and osym not in active_new:
                    cancelled_orphans += int(client.cancel_all_orders_for_ticker(osym) or 0)
            log_event(
                db,
                "sell",
                f"Legacy S06 paper liquidation complete: {len(closed)} position(s) closed, {cancelled_orphans} orphan order(s) cancelled.",
            )
            return {"status": "ok", "closed": closed, "cancelled_orphan_orders": cancelled_orphans}
        finally:
            client.disconnect()
    finally:
        if own_session:
            db.close()


def job_trader_skill_weekly_scan() -> dict | None:
    """Monday 08:30 ET: Strategy 1 weekly trader-skill NASDAQ scan & paper order placement."""
    from strategy.market_calendar import is_nyse_trading_day
    from strategy.trader_skill_strategy import run_weekly_scan_and_execute

    if not is_nyse_trading_day():
        return None
    db = SessionLocal()
    try:
        if not _is_paper_automation_allowed(db, "TraderSkillWeekly"):
            return None
        client = IBKRClient(trading_mode="paper")
        if not client.connect(retries=2, delay=3):
            log_event(db, "ibkr", "[TraderSkillWeekly] Could not connect to IBKR paper gateway.", "WARNING")
            return None
        try:
            return run_weekly_scan_and_execute(db, client, as_of=datetime.now(_ET).date())
        finally:
            client.disconnect()
    except Exception as exc:
        logger.exception("[TraderSkillWeekly] Failed: %s", exc)
        log_event(db, "scan", f"TraderSkillWeekly failed: {exc}", "ERROR")
        return None
    finally:
        db.close()


def job_exit_monitor() -> list[dict]:
    """Every 5 min, Mon-Fri 09:00-15:55 ET: Strategy 1 restored exit monitor (4 caveats fixed)."""
    from strategy.data_layer import fetch_ohlcv
    from strategy.market_calendar import is_nyse_trading_day
    from strategy.trader_skill_strategy import run_exit_monitor_cycle

    if not is_nyse_trading_day():
        return []
    db = SessionLocal()
    try:
        if get_setting(db, "trader_enabled", "true").lower() != "true":
            return []
        has_open = (
            db.query(Trade)
            .filter(Trade.mode == "paper", Trade.strategy_id == STRATEGY_TRADER_SKILL, Trade.status.in_(["open", "sold_half"]))
            .first()
            is not None
        )
        if not has_open:
            return []

        client = IBKRClient(trading_mode="paper")
        if not client.connect(retries=2, delay=2):
            return []
        try:
            prices = _fetch_live_prices_from_ibkr(client)
            spy_df = fetch_ohlcv("SPY", period="60d")
            return run_exit_monitor_cycle(
                db=db,
                client=client,
                live_prices=prices,
                spy_df=spy_df,
                market_open=is_market_open(),
                now_date=datetime.now(_ET).date(),
            )
        finally:
            client.disconnect()
    except Exception as exc:
        logger.exception("[ExitMonitor] Failed: %s", exc)
        return []
    finally:
        db.close()


def job_tauric_agents_cycle() -> dict | None:
    """Mon & Thu 09:45 ET: Strategy 2 Tauric TradingAgents cycle with 90% credit breaker."""
    from strategy.market_calendar import is_nyse_trading_day
    from strategy.tauric_strategy import run_tauric_cycle

    if not is_nyse_trading_day():
        return None
    db = SessionLocal()
    try:
        if not _is_paper_automation_allowed(db, "TauricAgents"):
            return None
        client = IBKRClient(trading_mode="paper")
        if not client.connect(retries=2, delay=3):
            log_event(db, "ibkr", "[TauricAgents] Could not connect to IBKR paper gateway.", "WARNING")
            return None
        try:
            prices = _fetch_live_prices_from_ibkr(client)
            return run_tauric_cycle(db, client, live_prices=prices, as_of=datetime.now(_ET).date())
        finally:
            client.disconnect()
    except Exception as exc:
        logger.exception("[TauricAgents] Failed: %s", exc)
        log_event(db, "buy", f"TauricAgents failed: {exc}", "ERROR")
        return None
    finally:
        db.close()


def job_eod_snapshot() -> None:
    """16:15 ET Mon-Fri: Record virtual $50k paper snapshots for both strategies + live snapshot."""
    from strategy.market_calendar import is_nyse_trading_day
    if not is_nyse_trading_day():
        return
    db = SessionLocal()
    try:
        today = datetime.now(timezone.utc).date()
        # 1. Paper virtual $50,000 snapshots (strictly DB-tracked)
        paper_prices: dict[str, float] = {}
        p_client = IBKRClient(trading_mode="paper")
        if p_client.connect(retries=1, delay=2):
            try:
                paper_prices = _fetch_live_prices_from_ibkr(p_client)
            finally:
                p_client.disconnect()
        for sid in PAPER_STRATEGIES:
            record_strategy_snapshot(db, sid, as_of=today, live_prices=paper_prices)

        # 2. Live account snapshot (unchanged)
        if get_setting(db, "trading_mode", "paper") == "live":
            l_client = IBKRClient(trading_mode="live")
            if l_client.connect(retries=1, delay=2):
                try:
                    acct = l_client.get_account_summary() or {}
                    net_liq = float(acct.get("NetLiquidation") or 0.0)
                    if net_liq > 0:
                        existing = db.query(AccountSnapshot).filter(AccountSnapshot.date == today).first()
                        if existing:
                            existing.net_liq_usd = net_liq
                            existing.net_liq_aud = acct.get("NetLiquidation_AUD")
                            existing.fx_rate = acct.get("ExchangeRate_USD")
                        else:
                            db.add(AccountSnapshot(
                                date=today,
                                net_liq_usd=net_liq,
                                net_liq_aud=acct.get("NetLiquidation_AUD"),
                                fx_rate=acct.get("ExchangeRate_USD"),
                            ))
                        db.commit()
                finally:
                    l_client.disconnect()
    except Exception as exc:
        logger.exception("EOD snapshot crashed: %s", exc)
    finally:
        db.close()


def job_daily_reconciliation() -> dict | None:
    """16:25 ET Mon-Fri: Daily broker reconciliation."""
    from strategy.market_calendar import is_nyse_trading_day
    from strategy.reconciliation import reconcile_broker_state

    if not is_nyse_trading_day():
        return None
    db = SessionLocal()
    try:
        trading_mode = get_setting(db, "trading_mode", "paper")
        client = IBKRClient(trading_mode=trading_mode)
        if not client.connect(retries=2, delay=3):
            return None
        try:
            return reconcile_broker_state(db, client, trading_mode=trading_mode, market_open=False).to_dict()
        finally:
            client.disconnect()
    except Exception as exc:
        logger.exception("[Reconciliation] Crashed: %s", exc)
        return None
    finally:
        db.close()


def job_weekly_report() -> None:
    db = SessionLocal()
    try:
        from strategy.weekly_report import generate_weekly_report
        generate_weekly_report(db, deliver_alert=True)
    except Exception as exc:
        logger.exception("[WeeklyReport] Failed: %s", exc)
    finally:
        db.close()
