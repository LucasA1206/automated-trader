"""
reconciliation.py — Daily broker reconciliation (positions, open orders, cash, protective stops).

Compares IBKR live state against the local DB (`Trade` rows). Any divergence or unprotected
non-cash position sets `reconciliation_halted=true` (blocking new orders), records a
`DataHealthCheck` row, and emits a critical alert.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from database import get_setting, set_setting
from models import DataHealthCheck, Trade
from strategy.alerting import emit_alert

logger = logging.getLogger(__name__)

RECON_HALT_KEY = "reconciliation_halted"
RECON_LAST_KEY = "reconciliation_last_json"
RECON_MISMATCH_COUNT_KEY = "paper_recon_mismatch_count"
RECON_UNPROTECTED_COUNT_KEY = "paper_unprotected_count"


@dataclass
class ReconciliationReport:
    ok: bool = True
    position_mismatches: list[str] = field(default_factory=list)
    order_anomalies: list[str] = field(default_factory=list)
    cash_issues: list[str] = field(default_factory=list)
    stop_coverage: dict[str, str] = field(default_factory=dict)  # symbol -> StopCoverageStatus
    checked_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "position_mismatches": self.position_mismatches,
            "order_anomalies": self.order_anomalies,
            "cash_issues": self.cash_issues,
            "stop_coverage": self.stop_coverage,
            "checked_at": self.checked_at,
        }


def classify_stop_coverage(
    symbol: str,
    shares: float,
    open_orders: list[dict],
    market_open: bool = True,
) -> str:
    """
    Canonical StopCoverageStatus:
      'live' | 'queued_outside_hours' | 'fractional_unprotected' | 'missing'
    """
    if shares <= 0:
        return "missing"
    if abs(shares - round(shares)) > 1e-6:
        return "fractional_unprotected"
    for o in open_orders:
        if (
            o.get("ticker") == symbol
            and str(o.get("action", "")).upper() == "SELL"
            and str(o.get("order_type", "")).upper() in ("STP", "STOP", "STP LMT", "TRAIL")
            and int(round(float(o.get("shares") or 0))) >= int(round(shares))
        ):
            status = str(o.get("status", "")).lower()
            if not market_open or status in ("presubmitted", "pendingsubmit"):
                return "queued_outside_hours" if not market_open else "live"
            return "live"
    return "missing"


def reconcile_broker_state(
    db,
    client,
    trading_mode: str = "paper",
    cash_symbols: tuple[str, ...] = ("BIL", "SGOV", "BILL", "IB01"),
    market_open: bool = True,
    allow_negative_cash: bool = False,
) -> ReconciliationReport:
    """
    Reconcile IBKR positions, open orders, cash, and protective stops against DB.
    If anything diverges: halts new orders (`reconciliation_halted=true`) and emits a critical alert.
    """
    rep = ReconciliationReport()
    broker_positions = client.get_positions() or []
    open_orders = client.get_open_orders() or []
    acct = client.get_account_summary() or {}

    broker_map: dict[str, int] = {}
    for p in broker_positions:
        sym = p.get("ticker")
        sh = int(round(float(p.get("shares") or 0)))
        if sym and sh != 0:
            broker_map[sym] = sh

    db_trades = (
        db.query(Trade)
        .filter(Trade.mode == trading_mode, Trade.status.in_(["open", "sold_half"]))
        .all()
    )
    db_map: dict[str, int] = {}
    for t in db_trades:
        db_map[t.ticker] = db_map.get(t.ticker, 0) + int(round(float(t.shares or 0)))

    # 1. Position reconciliation
    for sym in sorted(set(broker_map) | set(db_map)):
        b_sh = broker_map.get(sym, 0)
        d_sh = db_map.get(sym, 0)
        if b_sh != d_sh:
            rep.position_mismatches.append(f"{sym}: broker={b_sh} vs db={d_sh}")

    # 2. Duplicate / orphan open orders & stop coverage
    seen_orders: dict[tuple[str, str, str], int] = {}
    for o in open_orders:
        key = (str(o.get("ticker")), str(o.get("action", "")).upper(), str(o.get("order_type", "")).upper())
        seen_orders[key] = seen_orders.get(key, 0) + 1
    for (sym, act, otype), cnt in seen_orders.items():
        if cnt > 1:
            rep.order_anomalies.append(f"duplicate open order: {sym} {act} {otype} x{cnt}")

    unprotected = 0
    for sym, sh in broker_map.items():
        if sym in cash_symbols:
            rep.stop_coverage[sym] = "live"  # cash/T-bill ETF does not require a stop
            continue
        cov = classify_stop_coverage(sym, sh, open_orders, market_open=market_open)
        rep.stop_coverage[sym] = cov
        if cov in ("missing", "fractional_unprotected"):
            unprotected += 1
            rep.order_anomalies.append(f"{sym}: stop coverage is {cov}")

    # 3. Cash sanity check (Tier 1 is long-only, no margin borrowing)
    cash_val = acct.get("TotalCashValue")
    if cash_val is None:
        rep.cash_issues.append("TotalCashValue missing from broker account summary")
    elif not allow_negative_cash and float(cash_val) < -1.0:
        rep.cash_issues.append(f"negative cash balance ({float(cash_val):.2f}) in no-margin mode")

    rep.ok = not (rep.position_mismatches or rep.order_anomalies or rep.cash_issues)

    # Persist state & alert on divergence
    set_setting(db, RECON_LAST_KEY, json.dumps(rep.to_dict()))
    if not rep.ok:
        set_setting(db, RECON_HALT_KEY, "true")
        if trading_mode == "paper":
            prev_m = int(get_setting(db, RECON_MISMATCH_COUNT_KEY, "0") or 0)
            set_setting(db, RECON_MISMATCH_COUNT_KEY, str(prev_m + len(rep.position_mismatches) + len(rep.order_anomalies)))
            prev_u = int(get_setting(db, RECON_UNPROTECTED_COUNT_KEY, "0") or 0)
            set_setting(db, RECON_UNPROTECTED_COUNT_KEY, str(prev_u + unprotected))
        summary = "; ".join(rep.position_mismatches + rep.order_anomalies + rep.cash_issues)
        db.add(DataHealthCheck(
            check_name="daily_reconciliation",
            status="critical",
            summary=summary[:500],
            details_json=json.dumps(rep.to_dict()),
        ))
        db.commit()
        emit_alert(
            db,
            alert_key="reconciliation:divergence",
            severity="critical",
            category="reconciliation",
            title="Broker reconciliation divergence — new orders halted",
            message=summary,
            details=rep.to_dict(),
            cooldown_minutes=0,
        )
    else:
        db.add(DataHealthCheck(
            check_name="daily_reconciliation",
            status="ok",
            summary="Positions, open orders, stops, and cash reconciled cleanly.",
            details_json=json.dumps(rep.to_dict()),
        ))
        db.commit()
    return rep


def ensure_protective_stops(
    db,
    client,
    stop_prices: dict[str, float],
    trading_mode: str = "paper",
    cash_symbols: tuple[str, ...] = ("BIL", "SGOV", "BILL", "IB01"),
) -> list[dict]:
    """Place missing GTC stop-loss orders for held non-cash positions."""
    placed = []
    open_orders = client.get_open_orders() or []
    positions = client.get_positions() or []
    for p in positions:
        sym = p.get("ticker")
        sh = int(round(float(p.get("shares") or 0)))
        if not sym or sh <= 0 or sym in cash_symbols:
            continue
        cov = classify_stop_coverage(sym, sh, open_orders)
        if cov in ("live", "queued_outside_hours"):
            continue
        sp = stop_prices.get(sym)
        if not sp or sp <= 0:
            continue
        res = client.place_stop_order(sym, sh, round(float(sp), 2))
        placed.append({"ticker": sym, "shares": sh, "stop_price": round(float(sp), 2), "result": res})
        if res.get("success"):
            trade = (
                db.query(Trade)
                .filter(Trade.ticker == sym, Trade.mode == trading_mode, Trade.status == "open")
                .order_by(Trade.id.desc())
                .first()
            )
            if trade:
                trade.stop_price = round(float(sp), 2)
                trade.stop_order_id = str(res.get("order_id") or "")
                db.commit()
    return placed
