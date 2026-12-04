"""
jobs.py — Scheduled Strategy & Broker Jobs
===========================================
Scheduled jobs:
  job_monthly_rebalance_preview : 09:35 ET Mon-Fri (executes once/month on first open NYSE trading day)
  job_eod_snapshot              : 16:15 ET Mon-Fri
  job_weekly_report             : Sat 09:00 ET (configurable)

Also provides persistent IBKR keepalive and deferred single-stock sell helpers.
"""

import logging
import threading
import time
from datetime import datetime, timezone

from database import SessionLocal, get_setting, set_setting, log_event
from models import Trade, AccountSnapshot
from trader import IBKRClient

import pytz

logger = logging.getLogger(__name__)

_ET = pytz.timezone("America/New_York")

# ---------------------------------------------------------------------------
# Persistent keepalive — a single IBKRClient that stays connected between jobs
# ---------------------------------------------------------------------------
_persistent_client: IBKRClient | None = None
_persistent_client_lock = threading.Lock()


def start_persistent_keepalive(trading_mode: str = "paper") -> None:
    """Connect a long-lived IBKRClient and keep it alive in the background."""
    global _persistent_client
    with _persistent_client_lock:
        if _persistent_client is not None:
            return  # already running
        client = IBKRClient(trading_mode=trading_mode)
        if client.connect():
            client.start_keepalive(interval=30)
            _persistent_client = client
            logger.info("Persistent IBKR keepalive started (mode=%s).", trading_mode)
        else:
            logger.warning(
                "Persistent IBKR keepalive: could not connect on startup. "
                "Will retry when a job next runs."
            )


def stop_persistent_keepalive() -> None:
    """Gracefully shut down the persistent keepalive client."""
    global _persistent_client
    with _persistent_client_lock:
        if _persistent_client is not None:
            _persistent_client.disconnect()
            _persistent_client = None
            logger.info("Persistent IBKR keepalive stopped.")


# ---------------------------------------------------------------------------
# Market-hours helpers (NYSE / ET)
# ---------------------------------------------------------------------------

def is_market_open() -> bool:
    """Return True if NYSE is currently open (Mon–Fri, 09:30–16:00 ET, respecting holidays & early closes)."""
    from strategy.market_calendar import is_nyse_market_open
    return is_nyse_market_open()


def seconds_until_market_open() -> float:
    from strategy.market_calendar import seconds_until_next_open
    return seconds_until_next_open()


def _is_execution_allowed(db, job_name: str, log_category: str = "system") -> bool:
    """
    Fail-closed gate for all automated trading & order-execution jobs.
    - Requires trader_enabled == 'true'
    - In paper mode: allowed automatically.
    - In live mode: requires live_trading_enabled == 'true'.
    """
    if get_setting(db, "trader_enabled", "true").lower() != "true":
        logger.info("[%s] trader_enabled is false — skipping.", job_name)
        return False
    trading_mode = get_setting(db, "trading_mode", "paper")
    if trading_mode == "live" and get_setting(db, "live_trading_enabled", "false").lower() != "true":
        log_event(
            db,
            log_category,
            f"[{job_name}] Live trading master switch (live_trading_enabled) is OFF — skipping live automation.",
        )
        return False
    return True


# ---------------------------------------------------------------------------
# Job: EOD NetLiquidation Snapshot (16:15 ET Mon–Fri)
# ---------------------------------------------------------------------------

def job_eod_snapshot() -> None:
    """
    Captures a daily end-of-day NetLiquidation snapshot.
    Skips non-trading days (holidays / weekends).
    """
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

        client.start_keepalive(interval=30)
        account = client.get_account_summary()
        client.disconnect()

        net_liq_usd = account.get("NetLiquidation", 0)
        net_liq_aud = account.get("NetLiquidation_AUD", None)
        fx_rate = account.get("ExchangeRate_USD", None)

        if not net_liq_usd:
            log_event(db, "system", "Snapshot job: NetLiquidation is 0 or missing — skipping.", "WARNING")
            return

        today = datetime.now(timezone.utc).date()
        existing = db.query(AccountSnapshot).filter(AccountSnapshot.date == today).first()
        if existing:
            existing.net_liq_usd = net_liq_usd
            existing.net_liq_aud = net_liq_aud
            existing.fx_rate = fx_rate
        else:
            db.add(AccountSnapshot(
                date=today,
                net_liq_usd=net_liq_usd,
                net_liq_aud=net_liq_aud,
                fx_rate=fx_rate,
            ))
        db.commit()

        log_event(
            db,
            "system",
            f"📸 Daily snapshot saved: Net Liq = ${net_liq_usd:,.2f} USD"
            + (f" / A${net_liq_aud:,.2f} AUD" if net_liq_aud else ""),
        )
    except Exception as exc:
        logger.exception("EOD snapshot crashed: %s", exc)
        try:
            log_event(db, "system", f"EOD snapshot crashed: {exc}", "ERROR")
        except Exception:
            pass
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Deferred single-stock sell worker (used by POST /api/sell-stock when closed)
# ---------------------------------------------------------------------------

def job_deferred_sell_single(ticker: str, trading_mode: str = "paper") -> None:
    """
    Background worker that waits until NYSE market open, then executes
    a market sell order for the specified ticker.
    """
    secs = seconds_until_market_open()
    if secs > 0:
        logger.info(f"[DeferredSell] Market closed. Sleeping {secs:.0f}s until open to sell {ticker}...")
        time.sleep(secs)
        time.sleep(10)

    db = SessionLocal()
    try:
        client = IBKRClient(trading_mode=trading_mode)
        if not client.connect(retries=3, delay=5):
            log_event(db, "sell", f"❌ Deferred sell failed for {ticker}: could not connect to IB Gateway", "ERROR")
            return

        positions = client.get_positions()
        target_pos = next((p for p in positions if p.get("ticker") == ticker), None)
        if not target_pos or target_pos.get("shares", 0) <= 0:
            log_event(db, "sell", f"⚠️ Deferred sell for {ticker}: no open position found on IBKR at market open.", "WARNING")
            client.disconnect()
            return

        live_shares = target_pos["shares"]
        result = client.place_sell_order(ticker, live_shares)
        if result.get("success"):
            sell_price = result["price"]
            sell_fees = result.get("fees", 0.0)
            trade = (
                db.query(Trade)
                .filter(
                    Trade.ticker == ticker,
                    Trade.status.in_(["open", "sold_half"]),
                    Trade.mode == trading_mode,
                )
                .order_by(Trade.buy_time.desc())
                .first()
            )
            if trade:
                buy_price = trade.buy_price or 0.0
                partial_already = trade.realised_partial_pnl or 0.0
                remaining_pnl = (sell_price - buy_price) * live_shares
                total_pnl = remaining_pnl + partial_already
                original_cost = buy_price * trade.shares if trade.shares else 1
                pnl_pct = (total_pnl / original_cost * 100) if original_cost else 0.0

                trade.sell_price = sell_price
                trade.sell_time = datetime.now(timezone.utc)
                trade.status = "closed"
                trade.pnl = round(total_pnl, 2)
                trade.pnl_pct = round(pnl_pct, 2)
                trade.fees = round((trade.fees or 0.0) + sell_fees, 4)
                db.commit()

                client.cancel_all_orders_for_ticker(ticker)

            log_event(db, "sell", f"✅ Deferred sell executed: sold {live_shares} shares of {ticker} @ ${sell_price:.2f}")
        else:
            log_event(db, "sell", f"❌ Deferred sell failed for {ticker}: {result.get('error')}", "ERROR")

        client.disconnect()
    except Exception as exc:
        logger.exception(f"[DeferredSell] Unexpected error selling {ticker}: {exc}")
        try:
            log_event(db, "sell", f"❌ Deferred sell error for {ticker}: {exc}", "ERROR")
        except Exception:
            pass
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Job: Weekly Performance Report (Saturday 09:00 ET)
# ---------------------------------------------------------------------------

def job_weekly_report():
    """
    Scheduled weekly job (default: Saturday 09:00 ET).
    Generates the observational weekly performance report, stores it in DB,
    and delivers an in-app alert.
    """
    db = SessionLocal()
    try:
        from strategy.weekly_report import generate_weekly_report
        report = generate_weekly_report(db, deliver_alert=True)
        logger.info("[WeeklyReport] Generated report #%s: %s", report.get("id"), report.get("summary_text"))
    except Exception as exc:
        logger.exception("[WeeklyReport] Failed to generate weekly report: %s", exc)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Job: Monthly Strategy Rebalance (09:35 ET Mon-Fri, idempotent per month)
# ---------------------------------------------------------------------------

def job_monthly_rebalance_preview(force: bool = False):
    """
    Generate and (when rebalance_auto_execute is 'true') automatically execute
    the monthly rebalance for the configured Strategy without manual approval.
    - Runs automatically in paper mode; in live mode requires live_trading_enabled == 'true'.
    - ACTIVE_STRATEGY='none' is a safe no-op.
    - Idempotent per calendar month (YYYY-MM) and trading_mode unless force=True.
    """
    db = SessionLocal()
    try:
        from strategy.market_calendar import is_nyse_trading_day
        from strategy.rebalance_engine import (
            RebalanceEngine,
            build_live_data_view,
            get_active_strategy_name,
            record_rebalance_to_ai_analysis,
            required_symbols_for_strategy,
        )
        from strategy.strategy_base import PortfolioState

        if not _is_execution_allowed(db, "RebalanceJob", log_category="rebalance"):
            return

        active = get_active_strategy_name(db)
        if active == "none":
            logger.info("[RebalanceJob] ACTIVE_STRATEGY='none' — no proposal generated.")
            return

        if not force:
            if not is_nyse_trading_day():
                logger.info("[RebalanceJob] Not an NYSE trading day — skipping.")
                return
            if not is_market_open():
                logger.info("[RebalanceJob] Market is closed — skipping.")
                return

        trading_mode = get_setting(db, "trading_mode", "paper")
        now_et = datetime.now(_ET)
        current_ym = now_et.strftime("%Y-%m")
        ym_key = f"last_monthly_rebalance_ym_{trading_mode}"
        if not force and get_setting(db, ym_key, "") == current_ym:
            logger.info("[RebalanceJob] Monthly rebalance already completed for %s (%s).", current_ym, trading_mode)
            return

        today = now_et.date()
        cash = 5400.0
        equity = 5400.0
        positions: dict[str, int] = {}

        client = IBKRClient(trading_mode=trading_mode)
        connected = client.connect(retries=1, delay=2)
        if connected:
            try:
                acct = client.get_account_summary() or {}
                cash = float(acct.get("TotalCashValue") or cash)
                equity = float(acct.get("NetLiquidation") or equity)
                for pos in (client.get_positions() or []):
                    sym = pos.get("ticker")
                    sh = int(pos.get("shares") or 0)
                    if sym and sh > 0:
                        positions[sym] = sh
            except Exception:
                client.disconnect()
                raise
        else:
            logger.warning("[RebalanceJob] Could not connect to IBKR (%s) — skipping auto-execution.", trading_mode)
            return

        try:
            engine = RebalanceEngine()
            data_view, _ = build_live_data_view(required_symbols_for_strategy(active), as_of=today)
            state = PortfolioState(as_of=today, cash=cash, equity=equity, positions=positions)
            proposal = engine.generate_proposal(active, data_view, state, as_of=today)
            engine.save_proposal(db, proposal)
            record_rebalance_to_ai_analysis(db, proposal, data_view, state)
            log_event(
                db,
                "rebalance",
                f"Generated monthly rebalance proposal {proposal['proposal_id']} ({proposal['status']}).",
            )

            auto_exec = get_setting(db, "rebalance_auto_execute", "true").lower() == "true"
            if proposal.get("status") == "pending_approval" and auto_exec:
                executed = engine.execute_proposal(db, proposal["proposal_id"], client)
                log_event(
                    db,
                    "rebalance",
                    f"Auto-executed monthly rebalance {executed['proposal_id']} ({executed['status']}).",
                )
                if executed.get("status") == "executed":
                    set_setting(db, ym_key, current_ym)
            elif proposal.get("status") == "no_changes_needed":
                set_setting(db, ym_key, current_ym)
        finally:
            client.disconnect()
    except Exception as exc:
        logger.exception("[RebalanceJob] Failed to run monthly rebalance: %s", exc)
    finally:
        db.close()
