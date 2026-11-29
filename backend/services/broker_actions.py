"""
services/broker_actions.py — Broker liquidation & Trade P&L reconciliation.

Shared by FastAPI manual-liquidation routes so HTTP handlers remain thin
(auth, validation, status codes) and broker logic is unit-testable.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Callable

from fastapi import HTTPException
from sqlalchemy.orm import Session

from models import SystemLog, Trade
from trader import IBKRClient

logger = logging.getLogger(__name__)


def close_position_on_broker(
    db: Session,
    client: IBKRClient,
    ticker: str,
    live_shares: float,
    trading_mode: str,
    log_prefix: str = "",
) -> dict:
    """Place a closing order for `ticker`, reconcile DB Trade P&L, cancel open orders, and log."""
    result = client.place_sell_order(ticker, live_shares)
    if result.get("success"):
        sell_price = float(result.get("price") or 0.0)
        sell_fees = float(result.get("fees") or 0.0)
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
            partial_already_realised = trade.realised_partial_pnl or 0.0
            remaining_pnl = (sell_price - buy_price) * live_shares
            total_pnl = remaining_pnl + partial_already_realised
            original_cost = buy_price * trade.shares if trade.shares else 1
            pnl_pct = (total_pnl / original_cost * 100) if original_cost else 0.0

            trade.sell_price = sell_price
            trade.sell_time = datetime.now(timezone.utc)
            trade.status = "closed"
            trade.pnl = round(total_pnl, 2)
            trade.pnl_pct = round(pnl_pct, 2)
            trade.fees = round((trade.fees or 0.0) + sell_fees, 4)
            db.commit()

        # Cancel ALL remaining IBKR orders (stops/limits) for this ticker once closed
        try:
            client.cancel_all_orders_for_ticker(ticker)
        except Exception as exc:
            logger.warning("Failed to cancel remaining orders for %s: %s", ticker, exc)

    prefix = f"{log_prefix}: " if log_prefix else ""
    level = "INFO" if result.get("success") else "ERROR"
    msg = (
        f"✅ {prefix}Sold {result.get('shares')} shares of {ticker} @ ${result.get('price', 0):.2f}"
        if result.get("success")
        else f"❌ {prefix}Sell failed for {ticker}: {result.get('error')}"
    )
    db.add(SystemLog(
        timestamp=datetime.now(timezone.utc),
        level=level,
        category="sell",
        message=msg,
    ))
    db.commit()
    return result


def liquidate_all_positions(
    db: Session,
    trading_mode: str,
    client_factory: Callable[..., IBKRClient] = IBKRClient,
) -> dict:
    """Synchronously close all open IBKR positions and reconcile DB trades."""
    client = client_factory(trading_mode=trading_mode)
    if not client.connect(retries=2, delay=3):
        raise HTTPException(status_code=503, detail="Could not connect to IB Gateway")

    try:
        positions = client.get_positions()
        if not positions:
            return {"status": "ok", "message": "No open positions to sell.", "results": []}

        results = []
        for pos in positions:
            ticker = pos["ticker"]
            live_shares = pos["shares"]
            if live_shares == 0:
                logger.warning("[SELL-ALL] Skipping %s — zero share count.", ticker)
                results.append({"success": False, "ticker": ticker, "error": "Skipped: zero share count"})
                continue

            action = "BUY-TO-COVER" if live_shares < 0 else "SELL"
            logger.info("[SELL-ALL] Placing %s order for %s shares of %s...", action, abs(live_shares), ticker)
            results.append(close_position_on_broker(db, client, ticker, live_shares, trading_mode))

        return {"status": "ok", "results": results}
    finally:
        client.disconnect()


def liquidate_single_position(
    db: Session,
    ticker: str,
    trading_mode: str,
    client_factory: Callable[..., IBKRClient] = IBKRClient,
) -> dict:
    """Synchronously close a single open IBKR position and reconcile DB trade."""
    client = client_factory(trading_mode=trading_mode)
    if not client.connect(retries=2, delay=3):
        raise HTTPException(status_code=503, detail="Could not connect to IB Gateway")

    try:
        positions = client.get_positions()
        target_pos = next((pos for pos in positions if pos["ticker"] == ticker), None)
        if not target_pos:
            raise HTTPException(status_code=404, detail=f"No open position found for {ticker}")

        live_shares = target_pos["shares"]
        if live_shares == 0:
            raise HTTPException(status_code=400, detail=f"Cannot close {ticker}: zero share count")

        result = close_position_on_broker(
            db, client, ticker, live_shares, trading_mode, log_prefix="Manual sell",
        )
        return {
            "status": "ok" if result.get("success") else "error",
            "ticker": ticker,
            "deferred": False,
            "result": result,
        }
    finally:
        client.disconnect()
