"""
jobs.py — Scheduled Automated Systematic Trader Jobs
====================================================
Scheduled jobs (all times Eastern, Mon-Fri unless noted):
  09:35 ET  job_market_open_execution  — executes pending exits, monthly rebalance / breaker trades,
                                         places protective GTC stops, evaluates paper-to-live promotion
  16:15 ET  job_eod_snapshot           — captures daily NetLiquidation snapshot
  16:25 ET  job_daily_reconciliation   — reconciles IBKR positions/orders/stops/cash & runs post-close check
  Sat 09:00 job_weekly_report          — generates observational weekly narrative report
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta, timezone

import pytz

from database import SessionLocal, get_setting, log_event, set_setting
from models import AccountSnapshot
from trader import IBKRClient

logger = logging.getLogger(__name__)
_ET = pytz.timezone("America/New_York")

# ---------------------------------------------------------------------------
# Persistent keepalive — a single IBKRClient that stays connected between jobs
# ---------------------------------------------------------------------------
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


def _last_nyse_trading_day(ref_date):
    from strategy.market_calendar import is_nyse_trading_day
    d = ref_date - timedelta(days=1)
    for _ in range(10):
        if is_nyse_trading_day(d):
            return d
        d -= timedelta(days=1)
    return ref_date - timedelta(days=1)


def _is_execution_allowed(db, job_name: str, log_category: str = "system") -> bool:
    """Fail-closed gate for all automated trading jobs."""
    if get_setting(db, "kill_switch_halted", "false").lower() == "true":
        logger.warning("[%s] kill_switch_halted is true — skipping.", job_name)
        return False
    if get_setting(db, "trader_enabled", "true").lower() != "true":
        logger.info("[%s] trader_enabled is false — skipping.", job_name)
        return False
    trading_mode = get_setting(db, "trading_mode", "paper")
    if trading_mode == "live" and get_setting(db, "live_trading_enabled", "false").lower() != "true":
        log_event(db, log_category, f"[{job_name}] Live trading master switch is OFF — skipping.")
        return False
    return True


def job_eod_snapshot() -> None:
    """Capture daily end-of-day NetLiquidation snapshot (16:15 ET Mon-Fri)."""
    from strategy.market_calendar import is_nyse_trading_day
    if not is_nyse_trading_day():
        return
    db = SessionLocal()
    try:
        trading_mode = get_setting(db, "trading_mode", "paper")
        client = IBKRClient(trading_mode=trading_mode)
        if not client.connect():
            log_event(db, "ibkr", "Snapshot job: could not connect to IB Gateway — skipping.", "WARNING")
            return
        try:
            account = client.get_account_summary() or {}
        finally:
            client.disconnect()

        net_liq_usd = float(account.get("NetLiquidation") or 0.0)
        if net_liq_usd <= 0:
            log_event(db, "system", "Snapshot job: NetLiquidation is 0 or missing — skipping.", "WARNING")
            return
        today = datetime.now(timezone.utc).date()
        existing = db.query(AccountSnapshot).filter(AccountSnapshot.date == today).first()
        if existing:
            existing.net_liq_usd = net_liq_usd
            existing.net_liq_aud = account.get("NetLiquidation_AUD")
            existing.fx_rate = account.get("ExchangeRate_USD")
        else:
            db.add(AccountSnapshot(
                date=today,
                net_liq_usd=net_liq_usd,
                net_liq_aud=account.get("NetLiquidation_AUD"),
                fx_rate=account.get("ExchangeRate_USD"),
            ))
        db.commit()
        log_event(db, "system", f"Daily snapshot saved: Net Liq = ${net_liq_usd:,.2f} USD")
    except Exception as exc:
        logger.exception("EOD snapshot crashed: %s", exc)
    finally:
        db.close()


def job_market_open_execution(force_rebalance: bool = False) -> dict | None:
    """
    09:35 ET Mon-Fri:
      1. Execute any queued PendingExitIntent rows.
      2. Run AutomatedExecutor (monthly rebalance or mid-month breaker/leveraged action).
      3. In paper mode, evaluate automatic promotion gate.
    """
    from strategy.executor import AutomatedExecutor, execute_pending_exits
    from strategy.market_calendar import is_nyse_trading_day
    from strategy.promotion_gate import attempt_auto_promotion

    db = SessionLocal()
    try:
        if not _is_execution_allowed(db, "MarketOpenExecution", log_category="rebalance"):
            return None
        if not force_rebalance and not is_nyse_trading_day():
            return None

        trading_mode = get_setting(db, "trading_mode", "paper")
        now_et = datetime.now(_ET)
        today = now_et.date()
        last_bar_date = _last_nyse_trading_day(today)

        client = IBKRClient(trading_mode=trading_mode)
        if not client.connect(retries=2, delay=3):
            log_event(db, "ibkr", "[MarketOpenExecution] Could not connect to IB Gateway — skipping.", "WARNING")
            return None

        try:
            execute_pending_exits(db, client, trading_mode, today)
            res = AutomatedExecutor().run_cycle(
                db=db,
                client=client,
                as_of=today,
                expected_last_bar_date=last_bar_date,
                force_rebalance=force_rebalance,
                market_open=is_market_open() or force_rebalance,
            )
            if trading_mode == "paper":
                attempt_auto_promotion(db, live_client=None, today=today)
            return res
        finally:
            client.disconnect()
    except Exception as exc:
        logger.exception("[MarketOpenExecution] Failed: %s", exc)
        log_event(db, "rebalance", f"MarketOpenExecution failed: {exc}", "ERROR")
        return None
    finally:
        db.close()


def job_daily_reconciliation() -> dict | None:
    """
    16:25 ET Mon-Fri:
      Reconcile IBKR positions, open orders, protective GTC stops, and cash against DB.
      Halts new orders and emits a critical alert on any divergence.
    """
    from strategy.market_calendar import is_nyse_trading_day
    from strategy.reconciliation import reconcile_broker_state

    if not is_nyse_trading_day():
        return None
    db = SessionLocal()
    try:
        trading_mode = get_setting(db, "trading_mode", "paper")
        client = IBKRClient(trading_mode=trading_mode)
        if not client.connect(retries=2, delay=3):
            log_event(db, "ibkr", "[Reconciliation] Could not connect to IB Gateway.", "WARNING")
            return None
        try:
            rep = reconcile_broker_state(db, client, trading_mode=trading_mode, market_open=False)
            return rep.to_dict()
        finally:
            client.disconnect()
    except Exception as exc:
        logger.exception("[Reconciliation] Crashed: %s", exc)
        return None
    finally:
        db.close()


def job_weekly_report() -> None:
    """Saturday 09:00 ET: Observational weekly narrative report (never decides trades)."""
    db = SessionLocal()
    try:
        from strategy.weekly_report import generate_weekly_report
        report = generate_weekly_report(db, deliver_alert=True)
        logger.info("[WeeklyReport] Generated report #%s", report.get("id"))
    except Exception as exc:
        logger.exception("[WeeklyReport] Failed: %s", exc)
    finally:
        db.close()
