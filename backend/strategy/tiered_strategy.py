"""
tiered_strategy.py — Tier 1 strategy: Sleeve A-Growth + Sleeve B-Defensive (implements `Strategy`).

All parameters are pre-registered in PREREGISTRATION_V2.md. Point-in-time via DataView, identical in
backtest (HarnessEngine) and live. One instance per run: it owns a DrawdownBreaker whose state must
persist (use `breaker.to_dict()`) between live days.

Decision cadence:
  * Rebalance day (first bar of a new calendar month): full re-selection and re-weighting.
  * Every other day: held risk assets are kept only while their filter passes (exits by rule, filled
    next session); nothing new is bought and weights are not re-trimmed (no churn).
Cash slot (T-bill ETF) absorbs everything not allocated to risk assets.
"""

from __future__ import annotations

from typing import Optional

import pandas as pd

from strategy.breaker import DrawdownBreaker
from strategy.candidates import _atr20, _ewma_vol, _ret_over
from strategy.fred_provider import etf_cash_return
from strategy.strategy_base import DataView, PortfolioState, TargetPortfolio
from strategy.tiers import TierPlan, select_tier
from strategy import universe_map as um

# Pre-registered parameters
TOP_N = 3
MOM_LOOKBACK, MOM_SKIP = 252, 21
INDEX_TREND_DAYS = 200
ASSET_TREND_DAYS = 200
DEFENSIVE_TREND_DAYS = 210  # 10 months
LEV_VOL_CAP = 0.45
LEV_MAX_WEIGHT = 0.20
STOP_ATR_MULT = 3.0


def _sma(closes: pd.Series, n: int) -> Optional[float]:
    return float(closes.iloc[-n:].mean()) if len(closes) >= n else None


def _realised_vol(closes: pd.Series, n: int = 20) -> Optional[float]:
    if len(closes) < n + 1:
        return None
    r = closes.pct_change().iloc[-n:]
    return float(r.std() * (252 ** 0.5)) if r.notna().all() else None


class TieredTrendStrategy:
    def __init__(
        self,
        domain: str = um.US,
        plan: Optional[TierPlan] = None,
        breaker: Optional[DrawdownBreaker] = None,
        leverage_enabled: bool = False,   # ships OFF until leveraged-ETF history validates it (ADR 0001)
        index_slot: str = "EQ_US_LARGE",
    ):
        self.name = "T1_growth_defensive_v1"
        self.plan = plan or select_tier(5_000.0)
        self.breaker = breaker or DrawdownBreaker()
        self.leverage_enabled = leverage_enabled
        self.sym = {slot: inst.symbol for slot, inst in um.resolve(domain).items()}
        self.index_symbol = self.sym[index_slot]
        self.cash_symbol = self.sym[um.CASH_SLOT]
        self.hurdle_override: Optional[float] = None  # live: set from FRED via get_cash_hurdle()

    # ---- helpers -------------------------------------------------------
    def _hist(self, dv: DataView, slot: str) -> Optional[pd.DataFrame]:
        s = self.sym.get(slot)
        if s is None:
            return None
        df = dv.history(s)
        return df if not df.empty else None

    def _is_rebalance_day(self, dv: DataView) -> bool:
        idx = dv.history(self.index_symbol, lookback=2).index
        return len(idx) == 2 and idx[-1].month != idx[-2].month

    def _current_weights(self, ps: PortfolioState, dv: DataView) -> dict[str, float]:
        out = {}
        if ps.equity <= 0:
            return out
        for s, sh in ps.positions.items():
            df = dv.history(s, lookback=1)
            if sh and not df.empty:
                out[s] = sh * float(df["Close"].iloc[-1]) / ps.equity
        return out

    def _passes(self, slot: str, df: pd.DataFrame, hurdle: float, mods) -> tuple[bool, Optional[float], Optional[float], str]:
        """(pass, momentum score, vol, reason) for a growth/leveraged slot."""
        if hurdle is None:
            return False, None, None, "no cash hurdle available"
        closes = df["Close"]
        if len(closes) < MOM_LOOKBACK + MOM_SKIP + 1:
            return False, None, None, "insufficient history"
        px = float(closes.iloc[-1])
        sma = _sma(closes, ASSET_TREND_DAYS)
        r = _ret_over(closes, MOM_LOOKBACK - MOM_SKIP, skip_recent=MOM_SKIP)
        vol = _ewma_vol(closes, 20)
        if sma is None or r is None or vol is None:
            return False, None, None, "indicator unavailable"
        if px <= sma:
            return False, None, vol, "below 200d trend"
        if r <= hurdle:
            return False, None, vol, "12-1m return <= cash hurdle"
        if slot in um.LEVERAGED_SLOTS:
            if not (self.leverage_enabled and mods.leverage_allowed):
                return False, None, vol, "leverage not allowed"
            rv = _realised_vol(closes, 20)
            if rv is None or rv >= LEV_VOL_CAP:
                return False, None, vol, "leveraged vol cap"
        return True, r / vol, vol, "pass"

    # ---- Strategy ------------------------------------------------------
    def generate_targets(self, as_of: pd.Timestamp, data_view: DataView, portfolio_state: PortfolioState) -> TargetPortfolio:
        reasons: dict[str, str] = {}
        idx_df = data_view.history(self.index_symbol)
        if idx_df.empty or len(idx_df) < INDEX_TREND_DAYS:
            # Fail closed: no index data, keep what we hold (no trades) — caller also validates data.
            cur = self._current_weights(portfolio_state, data_view)
            return TargetPortfolio(as_of=as_of.date(), target_weights=cur, reasons={"*": "no index data; hold"})
        idx_close = idx_df["Close"]
        trend_ok = float(idx_close.iloc[-1]) > float(idx_close.iloc[-INDEX_TREND_DAYS:].mean())

        mods = self.breaker.update(as_of.date(), portfolio_state.equity, trend_ok)
        if mods.flatten:
            return TargetPortfolio(as_of=as_of.date(), target_weights={}, reasons={"*": "breaker L3 flatten & halt"})

        bars = {s: data_view.history(s) for s in data_view.symbols()}
        hurdle = self.hurdle_override if self.hurdle_override is not None else etf_cash_return(bars, 252)
        rebalance = self._is_rebalance_day(data_view)
        current = self._current_weights(portfolio_state, data_view)
        w: dict[str, float] = {}
        stops: dict[str, float] = {}

        # ---- Sleeve A
        a_budget = self.plan.sleeve_a * mods.growth_multiplier
        growth_slots = um.GROWTH_SLOTS + um.LEVERAGED_SLOTS
        passing: list[tuple[str, str, float, float]] = []  # (slot, symbol, score, vol)
        for slot in growth_slots:
            df = self._hist(data_view, slot)
            if df is None:
                continue
            ok, score, vol, why = self._passes(slot, df, hurdle, mods)
            reasons[self.sym[slot]] = why
            if ok and trend_ok:
                passing.append((slot, self.sym[slot], score, vol))
            elif ok and not trend_ok:
                reasons[self.sym[slot]] = "index below 200d trend"

        if rebalance:
            top = sorted(passing, key=lambda x: x[2], reverse=True)[:TOP_N]
            if top and a_budget > 0:
                inv = {s: 1.0 / v for _, s, _, v in top}
                tot = sum(inv.values())
                fill = min(len(top), TOP_N) / TOP_N  # fewer than TOP_N passers => rest stays in T-bill
                for slot, s, score, _ in top:
                    wt = a_budget * fill * inv[s] / tot
                    if slot in um.LEVERAGED_SLOTS:
                        wt = min(wt, LEV_MAX_WEIGHT)
                    w[s] = wt
                    reasons[s] = f"A rebalance: top-{TOP_N} vol-adj momentum score {score:.2f}"
        else:
            pass_syms = {s for _, s, _, _ in passing}
            for s, cw in current.items():
                if s in {self.sym[sl] for sl in growth_slots} and s in pass_syms and cw > 0:
                    w[s] = cw
                    reasons[s] = "A hold: filters pass"
                elif s in {self.sym[sl] for sl in growth_slots}:
                    reasons[s] = f"A exit by rule: {reasons.get(s, 'filter failed')}"
            tot_a = sum(w.values())
            if tot_a > a_budget and tot_a > 0:  # breaker cap, scale down proportionally
                k = a_budget / tot_a
                w = {s: x * k for s, x in w.items()}

        # ---- Sleeve B (not scaled by breaker L1/L2; L3 already flattened)
        b_each = self.plan.sleeve_b / len(um.DEFENSIVE_SLOTS)
        for slot in um.DEFENSIVE_SLOTS:
            df = self._hist(data_view, slot)
            s = self.sym.get(slot)
            if df is None or s is None:
                continue
            sma = _sma(df["Close"], DEFENSIVE_TREND_DAYS)
            if sma is not None and float(df["Close"].iloc[-1]) > sma:
                if rebalance or current.get(s, 0.0) > 0:
                    w[s] = b_each if rebalance else current[s]
                    reasons[s] = "B: above 10-month SMA"
            else:
                reasons[s] = "B: below 10-month SMA -> T-bill"

        # ---- Cash absorbs the remainder
        invested = sum(w.values())
        if invested < 1.0:
            w[self.cash_symbol] = 1.0 - invested
            reasons.setdefault(self.cash_symbol, "T-bill remainder")

        # ---- Protective stops (risk assets only)
        for s, wt in w.items():
            if s == self.cash_symbol or wt <= 0:
                continue
            df = data_view.history(s)
            atr = _atr20(df) if not df.empty else None
            if atr:
                stops[s] = max(0.01, float(df["Close"].iloc[-1]) - STOP_ATR_MULT * atr)

        return TargetPortfolio(
            as_of=as_of.date(),
            target_weights={s: x for s, x in w.items() if x > 1e-9},
            stop_prices=stops,
            reasons=reasons,
        )
