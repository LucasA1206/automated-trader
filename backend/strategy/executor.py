"""
executor.py — Fully automated, idempotent execution engine for TieredTrendStrategy.

Replaces the manual-approval RebalanceProposal flow:
  * Active by default in paper mode (`T1_growth_defensive_v2`).
  * Validates live market data fail-closed before any rebalance (skips + alerts on stale/bad data).
  * Handles the US$60k estate-tax universe switch on rebalance days after IBKR tradability checks.
  * Persists rule-based exits as idempotent `PendingExitIntent` rows.
  * Keys every order by `(rule, symbol, as_of, side)` so retries never duplicate orders.
  * Places SELLs first, then BUYs, then protective GTC stops, and records full audit trail.
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, timezone
from typing import Callable, Optional

import pandas as pd

from database import get_setting, log_event, set_setting
from models import DeRiskEvent, DeRiskState, PendingExitIntent, Trade
from strategy import universe_map as um
from strategy.alerting import emit_alert
from strategy.breaker import DrawdownBreaker
from strategy.data_providers import ProviderChain, get_provider_chain
from strategy.data_validation import validate_for_rebalance
from strategy.fred_provider import FredProvider, get_cash_hurdle
from strategy.gem_gold_strategy import STRATEGY_NAME, GemGoldStrategy
from strategy.reconciliation import RECON_HALT_KEY, ensure_protective_stops
from strategy.strategy_base import DataView, PortfolioState
from strategy.tiers import select_tier

logger = logging.getLogger(__name__)

DEFAULT_STRATEGY_NAME = STRATEGY_NAME
BREAKER_STATE_KEY = "drawdown_breaker_state_json"
DOMAIN_SETTING_KEY = "active_universe_domain"
EXECUTED_KEYS_SETTING = "executed_order_keys_json"
REBALANCE_LOG_KEY = "rebalance_execution_log_json"
SLOTS_SNAPSHOT_KEY = "s06_slots_snapshot_json"
KILL_SWITCH_KEY = "kill_switch_halted"
NO_TRADE_BAND = 0.05  # 5% pre-registered in Amendment A3
MIN_ORDER_USD = 100.0


def _load_json_setting(db, key: str, default):
    raw = get_setting(db, key, None)
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _save_json_setting(db, key: str, value) -> None:
    set_setting(db, key, json.dumps(value, default=str))


def order_idempotency_key(rule: str, symbol: str, as_of: date, side: str) -> str:
    return f"{rule}:{symbol}:{as_of.isoformat()}:{side.upper()}"


def _is_key_executed(db, key: str) -> bool:
    keys = _load_json_setting(db, EXECUTED_KEYS_SETTING, [])
    return key in keys


def _mark_key_executed(db, key: str) -> None:
    keys = _load_json_setting(db, EXECUTED_KEYS_SETTING, [])
    if key not in keys:
        keys.append(key)
        _save_json_setting(db, EXECUTED_KEYS_SETTING, keys[-500:])


def _sync_derisk_tables(db, breaker: DrawdownBreaker, prev_level: int) -> None:
    """Keep DeRiskState / DeRiskEvent tables synced with DrawdownBreaker for UI monitoring."""
    now = datetime.now(timezone.utc)
    row = db.query(DeRiskState).order_by(DeRiskState.id.asc()).first()
    if row is None:
        row = DeRiskState(level=breaker.level, reason="Synced from DrawdownBreaker", updated_at=now)
        db.add(row)
    else:
        row.level = breaker.level
        row.trigger_metrics_json = json.dumps(breaker.to_dict())
        row.updated_at = now
        if breaker.level > prev_level:
            row.escalated_at = now
            row.reason = f"Escalated to L{breaker.level} (hard peak {breaker.hard_peak:,.2f})"
        elif breaker.level < prev_level:
            row.deescalated_at = now
            row.deescalated_by = "auto_breaker"
            row.reason = f"Auto de-escalated to L{breaker.level} after cool-off & trend confirmation"
    if breaker.level != prev_level:
        action = "escalate" if breaker.level > prev_level else "auto_deescalate"
        db.add(DeRiskEvent(
            from_level=prev_level,
            to_level=breaker.level,
            action_type=action,
            trigger=f"breaker_{action}",
            details=json.dumps(breaker.events[-1] if breaker.events else {}),
            actor="system",
            created_at=now,
        ))
        emit_alert(
            db,
            alert_key=f"breaker:L{breaker.level}:{now.date().isoformat()}",
            severity="critical" if breaker.level >= 2 else "warning",
            category="derisk",
            title=f"Drawdown breaker moved L{prev_level} -> L{breaker.level}",
            message=row.reason or "",
            details=breaker.to_dict(),
            cooldown_minutes=0,
        )
    db.commit()


def enqueue_pending_exit(db, trade_id: int, ticker: str, shares: float, reason: str, details: str = "") -> PendingExitIntent:
    """Idempotently persist a PendingExitIntent if one is not already active for this ticker."""
    existing = (
        db.query(PendingExitIntent)
        .filter(PendingExitIntent.ticker == ticker, PendingExitIntent.status.in_(["pending", "submitted"]))
        .first()
    )
    if existing:
        return existing
    intent = PendingExitIntent(
        trade_id=trade_id,
        ticker=ticker,
        shares=shares,
        reason=reason[:50],
        details=details,
        status="pending",
    )
    db.add(intent)
    db.commit()
    db.refresh(intent)
    return intent


def execute_pending_exits(db, client, trading_mode: str, as_of: date) -> list[dict]:
    """Process any pending rule-based exit intents idempotently."""
    results = []
    intents = (
        db.query(PendingExitIntent)
        .filter(PendingExitIntent.status == "pending")
        .order_by(PendingExitIntent.id.asc())
        .all()
    )
    for intent in intents:
        ikey = order_idempotency_key(f"exit_{intent.reason}", intent.ticker, as_of, "SELL")
        if _is_key_executed(db, ikey):
            intent.status = "filled"
            db.commit()
            continue
        intent.attempt_count += 1
        intent.last_attempt_at = datetime.now(timezone.utc)
        res = client.place_sell_order(intent.ticker, int(round(intent.shares)))
        if res.get("success"):
            _mark_key_executed(db, ikey)
            intent.status = "filled"
            intent.order_id = str(res.get("order_id") or "")
            try:
                client.cancel_all_orders_for_ticker(intent.ticker)
            except Exception:
                pass
            trade = db.query(Trade).filter(Trade.id == intent.trade_id).first()
            if trade and trade.status != "closed":
                sell_px = float(res.get("price") or 0.0)
                fees = float(res.get("fees") or 0.0)
                trade.sell_price = sell_px
                trade.sell_time = datetime.now(timezone.utc)
                trade.status = "closed"
                if trade.buy_price:
                    trade.pnl = round((sell_px - trade.buy_price) * intent.shares - fees, 2)
                    trade.pnl_pct = round(((sell_px / trade.buy_price) - 1.0) * 100.0, 2)
                trade.fees = round((trade.fees or 0.0) + fees, 4)
            db.commit()
        else:
            intent.last_error = str(res.get("error") or "unknown error")
            db.commit()
        results.append({"ticker": intent.ticker, "key": ikey, "result": res})
    return results


class AutomatedExecutor:
    """Runs the daily check / monthly rebalance end-to-end with zero manual approval."""

    def __init__(
        self,
        chain: Optional[ProviderChain] = None,
        fred: Optional[FredProvider] = None,
    ):
        self.chain = chain or get_provider_chain()
        self.fred = fred or FredProvider()

    def run_cycle(
        self,
        db,
        client,
        as_of: date,
        expected_last_bar_date: date,
        bars_override: Optional[dict[str, pd.DataFrame]] = None,
        cross_source_closes: Optional[dict[str, float]] = None,
        force_rebalance: bool = False,
        market_open: bool = True,
    ) -> dict:
        trading_mode = get_setting(db, "trading_mode", "paper")

        # 0. Hard safety gates (kill switch, reconciliation halt, mode/account lock)
        if get_setting(db, KILL_SWITCH_KEY, "false").lower() == "true":
            return {"status": "halted", "reason": "kill_switch_active"}
        if get_setting(db, "trader_enabled", "true").lower() != "true":
            return {"status": "halted", "reason": "trader_disabled"}
        if get_setting(db, RECON_HALT_KEY, "false").lower() == "true":
            return {"status": "halted", "reason": "reconciliation_halted"}
        client.assert_mode_matches_account()

        # 1. Fetch live account & positions
        acct = client.get_account_summary() or {}
        nlv = float(acct.get("NetLiquidation") or 0.0)
        cash = float(acct.get("TotalCashValue") or 0.0)
        if nlv <= 0:
            return {"status": "skipped", "reason": "invalid_net_liquidation"}
        positions: dict[str, int] = {}
        for p in (client.get_positions() or []):
            sym = p.get("ticker")
            sh = int(round(float(p.get("shares") or 0)))
            if sym and sh > 0:
                positions[sym] = sh

        # 2. Tier & universe domain selection (US$60k switch on rebalance day only)
        plan = select_tier(nlv)
        is_rebal = force_rebalance or (as_of.month != expected_last_bar_date.month)
        current_domain = get_setting(db, DOMAIN_SETTING_KEY, um.US)
        dom_decision = um.choose_domain(
            nlv_usd=nlv,
            current_domain=current_domain,
            is_rebalance_day=is_rebal,
            verify_tradability=lambda inst: client.check_tradability(inst.symbol, inst.exchange, inst.currency).get("ok", False),
        )
        if dom_decision.changed:
            set_setting(db, DOMAIN_SETTING_KEY, dom_decision.domain)
            current_domain = dom_decision.domain
            log_event(db, "system", f"Universe switched to {current_domain}: {dom_decision.reason}")
        elif dom_decision.alert:
            emit_alert(
                db,
                alert_key=f"universe:switch_blocked:{as_of.isoformat()}",
                severity="warning",
                category="system",
                title="Universe switch blocked (tradability/data check failed)",
                message=dom_decision.reason,
                cooldown_minutes=60,
            )

        # 3. Load & validate market data fail-closed (7 slots for S06_gem_plus_gold)
        needed_insts = um.resolve(current_domain)
        needed_syms = [inst.symbol for inst in needed_insts.values()]
        if bars_override is not None:
            bars = bars_override
        else:
            ibkr_prov = self.chain.providers.get("ibkr")
            if ibkr_prov is not None and hasattr(ibkr_prov, "set_client"):
                ibkr_prov.set_client(client)
            bars = {}
            for sym in needed_syms:
                rec = self.chain.get_daily_bars(sym, lookback_days=420)
                bars[sym] = rec["df"] if rec else None

        val = validate_for_rebalance(
            bars=bars,
            needed=needed_syms,
            expected_last_date=expected_last_bar_date,
            cross_source_closes=cross_source_closes,
        )
        if not val.ok:
            msg = "; ".join(val.failures)
            emit_alert(
                db,
                alert_key=f"data:stale_or_bad:{as_of.isoformat()}",
                severity="critical",
                category="data_quality",
                title="Rebalance skipped: data validation failed",
                message=msg,
                details={"failures": val.failures},
                cooldown_minutes=0,
            )
            log_event(db, "rebalance", f"Skipped rebalance on {as_of}: {msg}", "WARNING")
            return {"status": "skipped_bad_data", "failures": val.failures}

        # 4. Run S06_gem_plus_gold with persisted breaker & FRED cash hurdle
        breaker_state = _load_json_setting(db, BREAKER_STATE_KEY, None)
        breaker = DrawdownBreaker(state=breaker_state)
        prev_level = breaker.level
        as_of_ts = pd.Timestamp(expected_last_bar_date)
        strat = GemGoldStrategy(
            domain=current_domain,
            breaker=breaker,
            use_breaker=True,
            use_catastrophe_stop=False,  # disabled: A3 ablation showed 6x ATR stop failed MC gate (46.1% vs 43.4%)
            rebalance_signal_dates={expected_last_bar_date} if is_rebal else set(),
        )
        hurdle, hurdle_src = get_cash_hurdle(bars, fred=self.fred)
        strat.hurdle_override = hurdle if hurdle_src != "none" else None

        dv = DataView(bars=bars, as_of=as_of_ts)
        p_state = PortfolioState(as_of=as_of, cash=cash, equity=nlv, positions=positions)
        target = strat.generate_targets(as_of_ts, dv, p_state)
        slots_snapshot = strat.evaluate_slot_snapshot(dv, hurdle if hurdle_src != "none" else None)

        _save_json_setting(db, BREAKER_STATE_KEY, breaker.to_dict())
        _save_json_setting(db, SLOTS_SNAPSHOT_KEY, {"as_of": expected_last_bar_date.isoformat(), "hurdle": hurdle, "hurdle_source": hurdle_src, "slots": slots_snapshot})
        _sync_derisk_tables(db, breaker, prev_level)

        if target.hold_existing and not force_rebalance:
            return {
                "status": "hold",
                "as_of": as_of.isoformat(),
                "tier": plan.tier,
                "domain": current_domain,
                "breaker_level": breaker.level,
                "hurdle_source": hurdle_src,
                "orders": [],
            }

        # 5. Compute whole-share target quantities & execute SELLs then BUYs idempotently
        desired_sh: dict[str, int] = {}
        prices: dict[str, float] = {}
        for sym, wt in target.target_weights.items():
            df = bars.get(sym)
            if df is None or df.empty:
                continue
            px = float(df["Close"].iloc[-1])
            prices[sym] = px
            if wt > 0 and px > 0:
                desired_sh[sym] = int((nlv * wt) // px)

        orders_placed: list[dict] = []

        # 5a. Sells first (full exits persisted as PendingExitIntent if market closed)
        for sym, cur in list(positions.items()):
            tgt = desired_sh.get(sym, 0)
            if cur <= tgt:
                continue
            qty = cur - tgt
            px = prices.get(sym) or float(bars[sym]["Close"].iloc[-1]) if sym in bars and bars[sym] is not None else 0.0
            notional = qty * px
            if tgt > 0 and nlv > 0 and (notional / nlv) < NO_TRADE_BAND:
                continue
            if tgt > 0 and notional < MIN_ORDER_USD:
                continue

            rule = target.reasons.get(sym, "rebalance_exit")
            if tgt == 0 and not market_open:
                trade = (
                    db.query(Trade)
                    .filter(Trade.ticker == sym, Trade.mode == trading_mode, Trade.status == "open")
                    .first()
                )
                enqueue_pending_exit(db, trade.id if trade else 0, sym, qty, "rule_exit", rule)
                orders_placed.append({"ticker": sym, "side": "SELL", "shares": qty, "status": "queued_pending_exit", "rule": rule})
                continue

            ikey = order_idempotency_key("rebalance", sym, as_of, "SELL")
            if _is_key_executed(db, ikey):
                orders_placed.append({"ticker": sym, "side": "SELL", "shares": qty, "status": "skipped_idempotent", "key": ikey})
                continue

            res = client.place_sell_order(sym, qty)
            if res.get("success"):
                _mark_key_executed(db, ikey)
                cash += float(res.get("price") or px) * qty - float(res.get("fees") or 0.0)
                if tgt == 0:
                    try:
                        client.cancel_all_orders_for_ticker(sym)
                    except Exception:
                        pass
                    trade = (
                        db.query(Trade)
                        .filter(Trade.ticker == sym, Trade.mode == trading_mode, Trade.status == "open")
                        .first()
                    )
                    if trade:
                        sell_px = float(res.get("price") or px)
                        trade.sell_price = sell_px
                        trade.sell_time = datetime.now(timezone.utc)
                        trade.status = "closed"
                        if trade.buy_price:
                            trade.pnl = round((sell_px - trade.buy_price) * qty - float(res.get("fees") or 0.0), 2)
                        db.commit()
            orders_placed.append({"ticker": sym, "side": "SELL", "shares": qty, "key": ikey, "rule": rule, "result": res})

        # 5b. Buys second (only when market is open and not halted/flattening)
        if market_open and breaker.level < 3:
            for sym, tgt in desired_sh.items():
                cur = positions.get(sym, 0)
                if tgt <= cur:
                    continue
                qty = tgt - cur
                px = prices.get(sym, 0.0)
                if px <= 0:
                    continue
                notional = qty * px
                if cur > 0 and nlv > 0 and (notional / nlv) < NO_TRADE_BAND:
                    continue
                if notional < MIN_ORDER_USD:
                    continue
                qty = min(qty, int(cash // px))
                if qty <= 0:
                    continue

                ikey = order_idempotency_key("rebalance", sym, as_of, "BUY")
                if _is_key_executed(db, ikey):
                    orders_placed.append({"ticker": sym, "side": "BUY", "shares": qty, "status": "skipped_idempotent", "key": ikey})
                    continue

                rule = target.reasons.get(sym, "rebalance_buy")
                res = client.place_limit_buy_order(sym, qty, round(px * 1.003, 2))
                if res.get("success"):
                    _mark_key_executed(db, ikey)
                    fill_px = float(res.get("price") or px)
                    fees = float(res.get("fees") or 0.0)
                    cash -= fill_px * qty + fees
                    db.add(Trade(
                        ticker=sym,
                        shares=qty,
                        buy_price=fill_px,
                        buy_time=datetime.now(timezone.utc),
                        status="open",
                        mode=trading_mode,
                        fees=fees,
                        order_id=str(res.get("order_id") or ""),
                        ai_reason=rule,
                        stop_price=target.stop_prices.get(sym),
                        strategy_engine=strat.name,
                    ))
                    db.commit()
                orders_placed.append({"ticker": sym, "side": "BUY", "shares": qty, "key": ikey, "rule": rule, "result": res})

        # 5c. Place protective GTC stops for held risk positions
        stops_placed = ensure_protective_stops(db, client, target.stop_prices, trading_mode=trading_mode)

        # 6. Audit log & paper counter
        entry = {
            "as_of": as_of.isoformat(),
            "executed_at": datetime.now(timezone.utc).isoformat(),
            "mode": trading_mode,
            "strategy": strat.name,
            "tier": plan.tier,
            "domain": current_domain,
            "nlv_usd": round(nlv, 2),
            "breaker_level": breaker.level,
            "hurdle_source": hurdle_src,
            "target_weights": {k: round(v, 4) for k, v in target.target_weights.items()},
            "orders": orders_placed,
            "stops_placed": len(stops_placed),
        }
        hist = _load_json_setting(db, REBALANCE_LOG_KEY, [])
        hist.append(entry)
        _save_json_setting(db, REBALANCE_LOG_KEY, hist[-100:])

        if trading_mode == "paper":
            if not get_setting(db, "paper_started_at", None):
                set_setting(db, "paper_started_at", as_of.isoformat())
            cnt = int(get_setting(db, "paper_rebalances_completed", "0") or 0) + 1
            set_setting(db, "paper_rebalances_completed", str(cnt))
            prev_max = float(get_setting(db, "paper_max_exposure_usd", "0") or 0.0)
            invested_usd = nlv * sum(v for k, v in target.target_weights.items() if k != strat.cash_symbol)
            if invested_usd > prev_max:
                set_setting(db, "paper_max_exposure_usd", f"{invested_usd:.2f}")

        log_event(
            db,
            "rebalance",
            f"Executed {strat.name} ({trading_mode}, T{plan.tier}, {current_domain}): {len(orders_placed)} orders, {len(stops_placed)} stops.",
        )
        return {"status": "executed", **entry}
