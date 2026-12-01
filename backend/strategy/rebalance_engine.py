"""
rebalance_engine.py — Canonical live/paper execution adapter for Strategy objects.

Connects a `Strategy` (`generate_targets`) to IBKR paper execution via a
two-step manual approval gate:
  1. `generate_proposal(...)` computes target weights & whole-share delta orders
     from a point-in-time `DataView` and persists a `pending_approval` proposal.
  2. `execute_proposal(...)` verifies `ACTIVE_STRATEGY != 'none'`, kill switch,
     de-risk ladder, and `IBKRClient.verify_paper_account()` (DU* + paper port)
     before placing SELLs then BUYs.

Missing or stale data fails closed (never guesses or defaults to zero).
"""

from __future__ import annotations

import json
import logging
import math
import os
import uuid
from datetime import date, datetime, timezone
from typing import Optional

import pandas as pd

from strategy.candidates import S1_CORE6, S1TrendDualMomentumStrategy
from strategy.strategy_base import (
    DataView,
    PortfolioState,
    Strategy,
    ibkr_fixed_commission,
)

logger = logging.getLogger(__name__)

CANONICAL_S1_NAME = "S1_sma8m_vol6_inverse_vol_core6"
ALLOWED_STRATEGIES = {"none", CANONICAL_S1_NAME}
PROPOSALS_SETTING_KEY = "rebalance_proposals_json"


def normalize_strategy_name(raw: Optional[str]) -> str:
    """Normalize strategy selector; unknown values fail safe to 'none'."""
    if not raw:
        return "none"
    val = raw.strip()
    if val in ("none", "None", "NONE", "disabled"):
        return "none"
    if val in ("S1", CANONICAL_S1_NAME):
        return CANONICAL_S1_NAME
    logger.warning("[Rebalance] Unknown strategy %r — failing safe to 'none'.", raw)
    return "none"


def get_active_strategy_name(db=None) -> str:
    """Return active strategy name from DB setting or env var, defaulting to 'none'."""
    if db is not None:
        try:
            from database import get_setting
            db_val = get_setting(db, "active_strategy", None)
            if db_val is not None:
                return normalize_strategy_name(db_val)
        except Exception as exc:
            logger.debug("[Rebalance] Could not read active_strategy from DB: %s", exc)
    return normalize_strategy_name(os.getenv("ACTIVE_STRATEGY", "none"))


def build_strategy(name: str) -> Optional[Strategy]:
    """Instantiate the Strategy for `name`, or None when 'none'."""
    norm = normalize_strategy_name(name)
    if norm == CANONICAL_S1_NAME:
        return S1TrendDualMomentumStrategy(
            trend_months=8,
            target_vol=0.06,
            weighting="inverse_vol",
            asset_set="core6",
        )
    return None


def required_symbols_for_strategy(name: str) -> list[str]:
    norm = normalize_strategy_name(name)
    if norm == CANONICAL_S1_NAME:
        return list(S1_CORE6) + ["BIL"]
    return []


def build_live_data_view(
    symbols: list[str],
    as_of: Optional[date] = None,
    period: str = "2y",
) -> tuple[DataView, list[str]]:
    """Fetch OHLCV via data_layer and return (DataView, missing_symbols)."""
    from strategy.data_layer import fetch_ohlcv

    as_of_ts = pd.Timestamp(as_of or datetime.now(timezone.utc).date())
    bars: dict[str, pd.DataFrame] = {}
    missing: list[str] = []

    for sym in symbols:
        try:
            df = fetch_ohlcv(sym, period=period)
        except Exception as exc:
            logger.warning("[Rebalance] Failed fetching %s: %s", sym, exc)
            df = None
        if df is None or df.empty or "Close" not in df.columns:
            missing.append(sym)
            continue
        idx = pd.to_datetime(df.index)
        if idx.tz is not None:
            idx = idx.tz_localize(None)
        clean = df.copy()
        clean.index = idx
        clean = clean.sort_index()
        bars[sym] = clean

    return DataView(bars=bars, as_of=as_of_ts), missing


def _validate_data_view(
    strategy_name: str,
    data_view: DataView,
    as_of_ts: pd.Timestamp,
    max_staleness_days: int = 5,
    min_history_bars: int = 253,
) -> list[str]:
    """Return list of symbols that are missing, too short, stale, or have invalid prices."""
    issues: list[str] = []
    for sym in required_symbols_for_strategy(strategy_name):
        hist = data_view.history(sym)
        if hist.empty or len(hist) < min_history_bars:
            issues.append(f"{sym}:insufficient_history({len(hist)})")
            continue
        last_ts = pd.Timestamp(hist.index[-1]).normalize()
        age_days = (as_of_ts.normalize() - last_ts).days
        if age_days > max_staleness_days:
            issues.append(f"{sym}:stale({age_days}d)")
            continue
        px = float(hist["Close"].iloc[-1])
        if not math.isfinite(px) or px <= 0:
            issues.append(f"{sym}:invalid_price")
    return issues


class RebalanceEngine:
    """Computes whole-share rebalance proposals and executes approved paper orders."""

    def __init__(self, min_trade_dollars: float = 50.0, max_staleness_days: int = 5):
        self.min_trade_dollars = min_trade_dollars
        self.max_staleness_days = max_staleness_days

    def generate_proposal(
        self,
        strategy_name: str,
        data_view: DataView,
        portfolio_state: PortfolioState,
        as_of: Optional[date] = None,
    ) -> dict:
        norm_name = normalize_strategy_name(strategy_name)
        as_of_date = as_of or portfolio_state.as_of
        as_of_ts = pd.Timestamp(as_of_date)
        proposal_id = f"reb_{as_of_date.isoformat()}_{uuid.uuid4().hex[:8]}"

        strategy = build_strategy(norm_name)
        if strategy is None:
            return {
                "proposal_id": proposal_id,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "as_of": as_of_date.isoformat(),
                "strategy_name": "none",
                "status": "disabled",
                "orders": [],
                "target_weights": {},
                "estimated_commission_usd": 0.0,
                "notes": "ACTIVE_STRATEGY is 'none'; no trades proposed.",
            }

        issues = _validate_data_view(
            norm_name,
            data_view,
            as_of_ts,
            max_staleness_days=self.max_staleness_days,
        )
        if issues:
            return {
                "proposal_id": proposal_id,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "as_of": as_of_date.isoformat(),
                "strategy_name": norm_name,
                "status": "blocked_stale_or_missing_data",
                "orders": [],
                "target_weights": {},
                "estimated_commission_usd": 0.0,
                "data_issues": issues,
                "notes": f"Fail-safe block due to missing/stale market data: {', '.join(issues)}",
            }

        target = strategy.generate_targets(as_of_ts, data_view, portfolio_state)

        # Enforce no shorting and no leverage
        clean_weights: dict[str, float] = {}
        for sym, w in target.target_weights.items():
            if w > 0 and math.isfinite(w):
                clean_weights[sym] = float(w)
        total_w = sum(clean_weights.values())
        if total_w > 1.0 + 1e-6:
            scale = 1.0 / total_w
            clean_weights = {s: w * scale for s, w in clean_weights.items()}

        # Latest prices for all target + currently held symbols
        all_syms = sorted(set(clean_weights.keys()) | set(portfolio_state.positions.keys()))
        prices: dict[str, float] = {}
        for sym in all_syms:
            hist = data_view.history(sym)
            if not hist.empty:
                px = float(hist["Close"].iloc[-1])
                if math.isfinite(px) and px > 0:
                    prices[sym] = px

        sells: list[dict] = []
        buys: list[dict] = []
        est_cash = float(portfolio_state.cash)
        total_comm = 0.0

        for sym in all_syms:
            px = prices.get(sym)
            if px is None:
                continue
            cur_shares = int(portfolio_state.positions.get(sym, 0))
            w = clean_weights.get(sym, 0.0)
            tgt_shares = int((w * portfolio_state.equity) // px) if w > 0 else 0
            delta = tgt_shares - cur_shares
            if delta == 0:
                continue
            notional = abs(delta) * px
            if notional < self.min_trade_dollars and tgt_shares != 0:
                continue
            comm = ibkr_fixed_commission(abs(delta), px)
            order = {
                "ticker": sym,
                "action": "SELL" if delta < 0 else "BUY",
                "shares": abs(delta),
                "current_shares": cur_shares,
                "target_shares": tgt_shares,
                "est_price": round(px, 4),
                "est_notional": round(notional, 2),
                "est_commission": round(comm, 4),
                "reason": target.reasons.get(sym, "rebalance"),
            }
            if delta < 0:
                sells.append(order)
                est_cash += notional - comm
                total_comm += comm
            else:
                buys.append(order)

        # Cap buys so cash never goes negative (zero leverage / margin)
        approved_buys: list[dict] = []
        for b in buys:
            px = b["est_price"]
            max_affordable = int(max(0.0, est_cash - 1.0) // px)
            shares = min(b["shares"], max_affordable)
            if shares <= 0 or shares * px < self.min_trade_dollars:
                continue
            comm = ibkr_fixed_commission(shares, px)
            notional = shares * px
            if notional + comm > est_cash:
                shares = max(0, shares - 1)
                if shares <= 0:
                    continue
                comm = ibkr_fixed_commission(shares, px)
                notional = shares * px
            b["shares"] = shares
            b["target_shares"] = b["current_shares"] + shares
            b["est_notional"] = round(notional, 2)
            b["est_commission"] = round(comm, 4)
            est_cash -= notional + comm
            total_comm += comm
            approved_buys.append(b)

        orders = sells + approved_buys
        return {
            "proposal_id": proposal_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "as_of": as_of_date.isoformat(),
            "strategy_name": norm_name,
            "status": "pending_approval" if orders else "no_changes_needed",
            "target_weights": {k: round(v, 4) for k, v in clean_weights.items()},
            "orders": orders,
            "estimated_commission_usd": round(total_comm, 4),
            "data_timestamps": target.data_timestamps,
            "notes": f"{len(orders)} order(s) proposed for manual approval." if orders else "Portfolio already aligned with target weights.",
        }

    def save_proposal(self, db, proposal: dict) -> None:
        from database import get_setting, set_setting
        raw = get_setting(db, PROPOSALS_SETTING_KEY, "[]")
        try:
            items = json.loads(raw) if raw else []
        except Exception:
            items = []
        items = [p for p in items if p.get("proposal_id") != proposal.get("proposal_id")]
        items.insert(0, proposal)
        set_setting(db, PROPOSALS_SETTING_KEY, json.dumps(items[:20]))

    def list_proposals(self, db) -> list[dict]:
        from database import get_setting
        raw = get_setting(db, PROPOSALS_SETTING_KEY, "[]")
        try:
            return json.loads(raw) if raw else []
        except Exception:
            return []

    def get_proposal(self, db, proposal_id: str) -> Optional[dict]:
        for p in self.list_proposals(db):
            if p.get("proposal_id") == proposal_id:
                return p
        return None

    def reject_proposal(self, db, proposal_id: str, reason: str = "Rejected by operator") -> Optional[dict]:
        p = self.get_proposal(db, proposal_id)
        if not p:
            return None
        p["status"] = "rejected"
        p["resolved_at"] = datetime.now(timezone.utc).isoformat()
        p["notes"] = reason
        self.save_proposal(db, p)
        return p

    def execute_proposal(self, db, proposal_id: str, ibkr_client) -> dict:
        from database import get_setting, log_event
        from strategy.derisk_engine import get_derisk_state

        p = self.get_proposal(db, proposal_id)
        if not p:
            raise ValueError(f"Proposal {proposal_id} not found")
        if p.get("status") != "pending_approval":
            raise ValueError(f"Proposal {proposal_id} has status={p.get('status')}, expected 'pending_approval'")

        active = get_active_strategy_name(db)
        if active == "none":
            raise RuntimeError("Cannot execute rebalance: ACTIVE_STRATEGY is 'none'")

        if get_setting(db, "trader_enabled", "true") != "true":
            raise RuntimeError("Cannot execute rebalance: trading kill switch is disabled")

        trading_mode = get_setting(db, "trading_mode", "paper")
        if trading_mode == "live" and get_setting(db, "live_trading_enabled", "false").lower() != "true":
            raise RuntimeError(
                "Cannot execute live rebalance: live trading master switch (live_trading_enabled) is OFF."
            )

        # Verify connected IBKR account & port match trading_mode (DU* for paper, non-DU for live)
        if hasattr(ibkr_client, "assert_mode_matches_account"):
            ibkr_client.assert_mode_matches_account()
        else:
            ibkr_client.assert_paper_only()

        derisk = get_derisk_state(db)
        derisk_level = int(derisk.get("level", 0))

        results: list[dict] = []
        for order in p.get("orders", []):
            action = order["action"]
            ticker = order["ticker"]
            shares = int(order["shares"])
            if action == "BUY" and derisk_level >= 2:
                results.append({
                    "ticker": ticker,
                    "action": action,
                    "success": False,
                    "blocked": True,
                    "reason": f"De-risk Level {derisk_level} blocks new BUY orders",
                })
                continue
            if action == "SELL":
                res = ibkr_client.place_sell_order(ticker, shares)
            else:
                res = ibkr_client.place_buy_order(ticker, float(order["est_notional"]))
            results.append({"ticker": ticker, "action": action, "shares": shares, "result": res})

        all_ok = all(r.get("result", {}).get("success", False) for r in results if not r.get("blocked"))
        p["status"] = "executed" if all_ok else "partial_or_failed"
        p["resolved_at"] = datetime.now(timezone.utc).isoformat()
        p["execution_results"] = results
        self.save_proposal(db, p)
        log_event(db, "rebalance", f"Executed proposal {proposal_id} ({p['status']}): {len(results)} order(s)")
        return p
