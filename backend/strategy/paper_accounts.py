"""
paper_accounts.py — DB-backed virtual $50,000 USD sub-account accounting for dual paper strategies.

Key invariants:
  * Each paper strategy (`trader_skill_weekly`, `tauric_agents`) starts with exactly $50,000.00 USD.
  * Virtual Net Liq, Cash, Open P&L, Realised P&L, and Fees are computed strictly from DB `Trade`
    rows tagged with `mode == "paper"` and `strategy_id == <strategy_id>`.
  * NEVER reads the shared IBKR paper account's combined NetLiquidation.
  * Shared-ticker isolation: closing a trade for Strategy A only sells Strategy A's shares and only
    cancels Strategy A's stop order (unless no other strategy holds that ticker).
  * Live account accounting is untouched.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from models import StrategyAccountSnapshot, Trade

logger = logging.getLogger(__name__)

PAPER_STARTING_EQUITY_USD = 50_000.0
STRATEGY_TRADER_SKILL = "trader_skill_weekly"
STRATEGY_TAURIC = "tauric_agents"
PAPER_STRATEGIES = (STRATEGY_TRADER_SKILL, STRATEGY_TAURIC)


def compute_virtual_account(
    db: Session,
    strategy_id: str,
    live_prices: Optional[dict[str, float]] = None,
    starting_equity_usd: float = PAPER_STARTING_EQUITY_USD,
) -> dict:
    """Compute virtual $50,000 USD account summary and open positions for one paper strategy."""
    live_prices = live_prices or {}
    trades = (
        db.query(Trade)
        .filter(Trade.mode == "paper", Trade.strategy_id == strategy_id)
        .order_by(Trade.id.asc())
        .all()
    )

    realised_pnl = 0.0
    total_fees = 0.0
    invested_cost = 0.0
    unrealised_pnl = 0.0
    wins = 0
    losses = 0
    open_positions = []

    for t in trades:
        total_fees += float(t.fees or 0.0)
        if t.status == "closed":
            p = float(t.pnl or 0.0)
            realised_pnl += p
            if p >= 0:
                wins += 1
            else:
                losses += 1
        elif t.status in ("open", "sold_half"):
            if t.status == "sold_half":
                realised_pnl += float(t.realised_partial_pnl or 0.0)
            sh = float(t.shares or 0.0)
            entry = float(t.buy_price or 0.0)
            cur = float(live_prices.get(t.ticker) or entry)
            cost = sh * entry
            mkt_val = sh * cur
            u_pnl = mkt_val - cost
            invested_cost += cost
            unrealised_pnl += u_pnl
            open_positions.append({
                "trade_id": t.id,
                "ticker": t.ticker,
                "strategy_id": strategy_id,
                "shares": sh,
                "avg_cost": round(entry, 4),
                "current_price": round(cur, 4),
                "market_value": round(mkt_val, 2),
                "pnl": round(u_pnl, 2),
                "pnl_pct": round(((cur / entry) - 1.0) * 100.0, 2) if entry > 0 else 0.0,
                "stop_price": t.stop_price,
                "take_profit_price": t.take_profit_price,
                "take_profit_2_price": t.take_profit_2_price,
                "trailing_stop_price": t.trailing_stop_price,
                "stop_order_id": t.stop_order_id,
                "trade_status": t.status,
                "realised_partial_pnl": float(t.realised_partial_pnl or 0.0),
                "ai_reason": t.ai_reason,
                "buy_time": t.buy_time.isoformat() if t.buy_time else None,
            })

    # Note: closed Trade.pnl already includes fees in broker_actions/exit_monitor;
    # subtract only open-trade entry fees so fees are never double-counted.
    open_fees = sum(float(t.fees or 0.0) for t in trades if t.status in ("open", "sold_half"))
    virtual_net_liq = starting_equity_usd + realised_pnl + unrealised_pnl - open_fees
    virtual_cash = starting_equity_usd + realised_pnl - open_fees - invested_cost
    total_pnl = virtual_net_liq - starting_equity_usd
    closed_count = wins + losses

    return {
        "strategy_id": strategy_id,
        "mode": "paper",
        "starting_equity_usd": starting_equity_usd,
        "net_liq_usd": round(virtual_net_liq, 2),
        "cash_usd": round(virtual_cash, 2),
        "invested_usd": round(invested_cost, 2),
        "open_pnl_usd": round(unrealised_pnl, 2),
        "realised_pnl_usd": round(realised_pnl, 2),
        "total_pnl_usd": round(total_pnl, 2),
        "total_pnl_pct": round((total_pnl / starting_equity_usd) * 100.0, 2) if starting_equity_usd > 0 else 0.0,
        "total_fees_usd": round(total_fees, 2),
        "open_positions_count": len(open_positions),
        "closed_trades_count": closed_count,
        "wins": wins,
        "losses": losses,
        "win_rate_pct": round((wins / closed_count) * 100.0, 1) if closed_count > 0 else None,
        "positions": open_positions,
    }


def record_strategy_snapshot(
    db: Session,
    strategy_id: str,
    as_of: Optional[date] = None,
    live_prices: Optional[dict[str, float]] = None,
) -> StrategyAccountSnapshot:
    """Upsert daily virtual equity snapshot for `strategy_id` in paper mode."""
    snap_date = as_of or datetime.now(timezone.utc).date()
    acct = compute_virtual_account(db, strategy_id, live_prices=live_prices)
    row = (
        db.query(StrategyAccountSnapshot)
        .filter(
            StrategyAccountSnapshot.date == snap_date,
            StrategyAccountSnapshot.mode == "paper",
            StrategyAccountSnapshot.strategy_id == strategy_id,
        )
        .first()
    )
    if row is None:
        row = StrategyAccountSnapshot(
            date=snap_date,
            mode="paper",
            strategy_id=strategy_id,
            net_liq_usd=acct["net_liq_usd"],
            cash_usd=acct["cash_usd"],
            open_pnl_usd=acct["open_pnl_usd"],
            realised_pnl_usd=acct["realised_pnl_usd"],
            total_fees_usd=acct["total_fees_usd"],
            open_positions_count=acct["open_positions_count"],
        )
        db.add(row)
    else:
        row.net_liq_usd = acct["net_liq_usd"]
        row.cash_usd = acct["cash_usd"]
        row.open_pnl_usd = acct["open_pnl_usd"]
        row.realised_pnl_usd = acct["realised_pnl_usd"]
        row.total_fees_usd = acct["total_fees_usd"]
        row.open_positions_count = acct["open_positions_count"]
    db.commit()
    db.refresh(row)
    return row


def other_strategy_holds_ticker(db: Session, ticker: str, exclude_strategy_id: str, mode: str = "paper") -> bool:
    """Return True if another strategy currently holds an open position in `ticker`."""
    return (
        db.query(Trade)
        .filter(
            Trade.mode == mode,
            Trade.ticker == ticker,
            Trade.strategy_id != exclude_strategy_id,
            Trade.status.in_(["open", "sold_half"]),
        )
        .first()
        is not None
    )


def cancel_strategy_stop_order(db: Session, client, trade: Trade) -> None:
    """
    Shared-ticker-safe stop cancellation:
      - If another strategy ALSO holds `trade.ticker`, cancel ONLY `trade.stop_order_id`.
      - If no other strategy holds `trade.ticker`, cancel all orders for `trade.ticker`.
    """
    if other_strategy_holds_ticker(db, trade.ticker, trade.strategy_id or "", mode=trade.mode):
        if trade.stop_order_id:
            try:
                client.cancel_stop_order(str(trade.stop_order_id), trade.ticker)
            except Exception as exc:
                logger.warning("Could not cancel stop %s for %s: %s", trade.stop_order_id, trade.ticker, exc)
    else:
        try:
            client.cancel_all_orders_for_ticker(trade.ticker)
        except Exception as exc:
            logger.warning("Could not cancel orders for %s: %s", trade.ticker, exc)
