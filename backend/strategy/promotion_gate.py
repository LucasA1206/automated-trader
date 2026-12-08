"""
promotion_gate.py — Automatic, gated paper-to-live promotion & emergency kill switch.

Paper-to-live promotion requires ALL 6 pre-registered gates (Section 5 of rebuild spec):
  1. >= 8 weeks (56 calendar days) in paper mode AND >= 2 completed rebalances.
  2. 0 unreconciled position/order mismatches, 0 duplicate orders, 0 unprotected positions.
  3. Stop and exit orders verified at the broker.
  4. Paper daily return tracking error <= 1.5% annualised vs HarnessEngine replay.
  5. Backtest gate passed (OOS Sharpe >= 0.5, max DD < 40%, MC 95th-pct DD < 45%).
  6. Alerting, kill-switch, and broker-outage drills verified.

Never promotes silently: stores an immutable promotion record, logs it, and emits an alert.
At promotion, live mode enforces max exposure <= paper max exposure.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional

from database import get_setting, log_event, set_setting
from strategy.alerting import emit_alert
from strategy.executor import KILL_SWITCH_KEY
from strategy.reconciliation import RECON_MISMATCH_COUNT_KEY, RECON_UNPROTECTED_COUNT_KEY

logger = logging.getLogger(__name__)

MIN_PAPER_DAYS = 56          # 8 weeks
MIN_PAPER_REBALANCES = 2
MAX_TRACKING_ERROR = 0.015   # 1.5% annualised
PROMOTION_RECORD_KEY = "live_promotion_record_json"
DEFAULT_BACKTEST_JSON = Path(__file__).resolve().parents[2] / "benchmark_results_v3" / "v2_a3_results.json"


@dataclass
class GateCheck:
    name: str
    passed: bool
    detail: str


@dataclass
class PromotionEvaluation:
    passed: bool
    checks: list[GateCheck] = field(default_factory=list)
    evaluated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "evaluated_at": self.evaluated_at,
            "checks": [{"name": c.name, "passed": c.passed, "detail": c.detail} for c in self.checks],
            "blockers": [c.name for c in self.checks if not c.passed],
        }


def _load_backtest_gate(path: Optional[Path] = None) -> tuple[bool, str]:
    p = path or DEFAULT_BACKTEST_JSON
    if not p.exists():
        return False, f"backtest report missing ({p.name})"
    try:
        data = json.loads(p.read_text())
        gate = data.get("gate") or {}
        ok = bool(gate.get("passed"))
        return ok, (
            f"OOS Sharpe={gate.get('oos_sharpe', 0):.2f} (req >=0.50), "
            f"MaxDD={gate.get('max_dd', 1):.1%} (req <40%), "
            f"MC p95={gate.get('mc_p95_dd', 1):.1%} (req <45%)"
        )
    except Exception as exc:
        return False, f"could not parse backtest report: {exc}"


def evaluate_promotion_gate(
    db,
    today: Optional[date] = None,
    tracking_error_annualised: Optional[float] = None,
    stops_verified_at_broker: Optional[bool] = None,
    backtest_json_path: Optional[Path] = None,
) -> PromotionEvaluation:
    today = today or datetime.now(timezone.utc).date()
    checks: list[GateCheck] = []

    # 1. Paper duration & rebalances
    started_raw = get_setting(db, "paper_started_at", "")
    rebs = int(get_setting(db, "paper_rebalances_completed", "0") or 0)
    days = 0
    if started_raw:
        try:
            days = (today - date.fromisoformat(started_raw[:10])).days
        except ValueError:
            days = 0
    checks.append(GateCheck(
        "paper_duration_and_rebalances",
        days >= MIN_PAPER_DAYS and rebs >= MIN_PAPER_REBALANCES,
        f"{days}/{MIN_PAPER_DAYS} days, {rebs}/{MIN_PAPER_REBALANCES} rebalances",
    ))

    # 2. Zero mismatches, duplicates, unprotected positions
    mismatches = int(get_setting(db, RECON_MISMATCH_COUNT_KEY, "0") or 0)
    unprotected = int(get_setting(db, RECON_UNPROTECTED_COUNT_KEY, "0") or 0)
    dups = int(get_setting(db, "paper_duplicate_order_count", "0") or 0)
    checks.append(GateCheck(
        "zero_reconciliation_and_order_errors",
        mismatches == 0 and unprotected == 0 and dups == 0,
        f"mismatches={mismatches}, unprotected={unprotected}, duplicates={dups}",
    ))

    # 3. Broker-verified stops & exits
    if stops_verified_at_broker is None:
        stops_verified_at_broker = get_setting(db, "paper_stops_verified", "false").lower() == "true"
    checks.append(GateCheck(
        "broker_stops_and_exits_verified",
        bool(stops_verified_at_broker),
        "verified" if stops_verified_at_broker else "not verified",
    ))

    # 4. Paper tracking error vs harness replay
    if tracking_error_annualised is None:
        raw_te = get_setting(db, "paper_tracking_error_annualised", None)
        tracking_error_annualised = float(raw_te) if raw_te is not None else None
    te_ok = tracking_error_annualised is not None and tracking_error_annualised <= MAX_TRACKING_ERROR
    checks.append(GateCheck(
        "paper_tracking_error",
        te_ok,
        f"tracking_error={tracking_error_annualised:.2%}" if tracking_error_annualised is not None else "not measured",
    ))

    # 5. Backtest gate
    bt_ok, bt_detail = _load_backtest_gate(backtest_json_path)
    checks.append(GateCheck("backtest_gate", bt_ok, bt_detail))

    # 6. Operational drills
    d_alert = get_setting(db, "drill_alerting_verified", "false").lower() == "true"
    d_kill = get_setting(db, "drill_kill_switch_verified", "false").lower() == "true"
    d_outage = get_setting(db, "drill_outage_verified", "false").lower() == "true"
    checks.append(GateCheck(
        "operational_drills",
        d_alert and d_kill and d_outage,
        f"alerting={d_alert}, kill_switch={d_kill}, broker_outage={d_outage}",
    ))

    return PromotionEvaluation(passed=all(c.passed for c in checks), checks=checks)


def attempt_auto_promotion(
    db,
    live_client=None,
    today: Optional[date] = None,
    tracking_error_annualised: Optional[float] = None,
    stops_verified_at_broker: Optional[bool] = None,
    backtest_json_path: Optional[Path] = None,
) -> dict:
    """
    Evaluate all gates and promote paper -> live ONLY if every gate passes AND the live broker
    account (`U*` on live port) is verified. Otherwise stay on paper and alert.
    """
    ev = evaluate_promotion_gate(
        db,
        today=today,
        tracking_error_annualised=tracking_error_annualised,
        stops_verified_at_broker=stops_verified_at_broker,
        backtest_json_path=backtest_json_path,
    )
    if not ev.passed:
        emit_alert(
            db,
            alert_key="promotion:blocked",
            severity="info",
            category="system",
            title="Paper-to-live promotion gate not met — staying on paper",
            message=f"Blockers: {', '.join(ev.to_dict()['blockers'])}",
            details=ev.to_dict(),
            cooldown_minutes=1440,
        )
        return {"promoted": False, "mode": get_setting(db, "trading_mode", "paper"), "evaluation": ev.to_dict()}

    if live_client is None or not live_client.verify_live_account():
        msg = "All promotion gates passed, but live IBKR account (U* on live port) could not be verified."
        emit_alert(db, alert_key="promotion:live_account_unverified", severity="warning", category="system", title="Promotion waiting on live account verification", message=msg, cooldown_minutes=60)
        return {"promoted": False, "mode": "paper", "reason": msg, "evaluation": ev.to_dict()}

    now = datetime.now(timezone.utc).isoformat()
    paper_max_exp = float(get_setting(db, "paper_max_exposure_usd", "0") or 0.0)
    record = {
        "promoted_at": now,
        "from_mode": "paper",
        "to_mode": "live",
        "live_exposure_cap_usd": paper_max_exp,
        "evaluation": ev.to_dict(),
    }
    set_setting(db, "trading_mode", "live")
    set_setting(db, "live_trading_enabled", "true")
    set_setting(db, "live_exposure_cap_usd", f"{paper_max_exp:.2f}")
    set_setting(db, PROMOTION_RECORD_KEY, json.dumps(record))
    log_event(db, "system", f"PROMOTED paper -> live (exposure cap ${paper_max_exp:,.2f} USD).", "INFO")
    emit_alert(
        db,
        alert_key="promotion:promoted_to_live",
        severity="critical",
        category="system",
        title="Promoted from PAPER to LIVE trading",
        message=f"All 6 promotion gates passed. Live exposure capped at paper max (${paper_max_exp:,.2f}).",
        details=record,
        cooldown_minutes=0,
    )
    return {"promoted": True, "mode": "live", "record": record}


def trigger_kill_switch(db, client, actor: str = "operator", reason: str = "Manual kill switch") -> dict:
    """
    Emergency flatten-and-halt: disables trading, cancels all open orders, closes all open
    positions at IBKR, logs the event, and emits a critical alert.
    """
    set_setting(db, KILL_SWITCH_KEY, "true")
    set_setting(db, "trader_enabled", "false")
    trading_mode = get_setting(db, "trading_mode", "paper")

    cancelled = 0
    results = []
    if client is not None:
        from services.broker_actions import close_position_on_broker
        try:
            cancelled = int(client.cancel_all_open_orders() or 0)
        except Exception as exc:
            logger.error("[KillSwitch] cancel_all_open_orders failed: %s", exc)
        for pos in (client.get_positions() or []):
            ticker = pos.get("ticker")
            shares = float(pos.get("shares") or 0)
            if ticker and shares != 0:
                results.append(close_position_on_broker(db, client, ticker, shares, trading_mode, log_prefix="KILL_SWITCH"))

    log_event(db, "risk", f"KILL SWITCH triggered by {actor}: {reason} (cancelled={cancelled}, closed={len(results)})", "ERROR")
    emit_alert(
        db,
        alert_key=f"kill_switch:{datetime.now(timezone.utc).date().isoformat()}",
        severity="critical",
        category="risk",
        title="KILL SWITCH ACTIVATED — Bot flattened and halted",
        message=f"Triggered by {actor}: {reason}. Cancelled {cancelled} orders, closed {len(results)} positions.",
        details={"actor": actor, "reason": reason, "cancelled_orders": cancelled, "closed_positions": len(results)},
        cooldown_minutes=0,
    )
    return {"status": "halted", "cancelled_orders": cancelled, "closed_positions": results}
