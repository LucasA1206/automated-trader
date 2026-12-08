"""
tiered_strategy.py — Tier 1 strategy: Sleeve A-Growth + Sleeve B-Defensive (implements `Strategy`).

Amendment A2 (`T1_growth_defensive_v2`), pre-registered in PREREGISTRATION_V2.md.
Point-in-time via DataView, identical in backtest (HarnessEngine) and live.

Decision cadence:
  * Rebalance day (first trading day of each calendar month, signal on month-end close):
    full re-selection and re-weighting with 2% exit hysteresis on held trend assets.
  * Non-rebalance days:
    - Update DrawdownBreaker. If breaker escalates (L1/L2/L3), act immediately.
    - If a leveraged ETF is held and breaks its 200d SMA or vol cap, exit it to T-bill.
    - Otherwise return `hold_existing=True` (zero mid-month churn; protective GTC stops
      handle tail crashes at the broker / intrabar in HarnessEngine).
"""

from __future__ import annotations

from typing import Optional

import pandas as pd

from strategy import universe_map as um
from strategy.breaker import DrawdownBreaker
from strategy.candidates import _atr20, _ret_over
from strategy.fred_provider import etf_cash_return
from strategy.strategy_base import DataView, PortfolioState, TargetPortfolio
from strategy.tiers import TierPlan, select_tier

# Pre-registered A2 parameters (PREREGISTRATION_V2.md)
TOP_N = 3
MOM_LOOKBACK, MOM_SKIP = 252, 21
VOL_LOOKBACK = 63
INDEX_TREND_DAYS = 200
ASSET_TREND_DAYS = 200
DEFENSIVE_TREND_DAYS = 210  # 10 months
HYSTERESIS_PCT = 0.02       # 2% exit buffer below SMA for already-held positions
LEV_VOL_CAP = 0.45
LEV_MAX_WEIGHT = 0.20
STOP_ATR_MULT = 6.0         # catastrophe GTC stop
TAKE_PROFIT_PCT: Optional[float] = None  # None by default; tested with/without in backtest


def _sma(closes: pd.Series, n: int) -> Optional[float]:
    return float(closes.iloc[-n:].mean()) if len(closes) >= n else None


def _realised_vol(closes: pd.Series, n: int = VOL_LOOKBACK) -> Optional[float]:
    if len(closes) < n + 1:
        return None
    r = closes.pct_change().iloc[-n:]
    if r.isna().any():
        return None
    val = float(r.std() * (252 ** 0.5))
    return val if val > 1e-6 else None


class TieredTrendStrategy:
    def __init__(
        self,
        domain: str = um.US,
        plan: Optional[TierPlan] = None,
        breaker: Optional[DrawdownBreaker] = None,
        leverage_enabled: bool = False,   # ships OFF until leveraged-ETF history validates it (ADR 0001)
        index_slot: str = "EQ_US_LARGE",
        sleeve_mode: str = "combined",    # "combined" | "sleeve_a" | "sleeve_b" (for per-sleeve backtest)
    ):
        self.name = "T1_growth_defensive_v2"
        self.plan = plan or select_tier(5_000.0)
        self.breaker = breaker or DrawdownBreaker()
        self.leverage_enabled = leverage_enabled
        self.sleeve_mode = sleeve_mode
        self.sym = {slot: inst.symbol for slot, inst in um.resolve(domain).items()}
        self.index_symbol = self.sym[index_slot]
        self.cash_symbol = self.sym[um.CASH_SLOT]
        self.hurdle_override: Optional[float] = None  # live: set from FRED via get_cash_hurdle()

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

    def _passes_growth(
        self, slot: str, df: pd.DataFrame, hurdle: Optional[float], mods, is_held: bool
    ) -> tuple[bool, Optional[float], Optional[float], str]:
        if hurdle is None:
            return False, None, None, "no cash hurdle available"
        closes = df["Close"]
        if len(closes) < MOM_LOOKBACK + MOM_SKIP + 1:
            return False, None, None, "insufficient history"
        px = float(closes.iloc[-1])
        sma = _sma(closes, ASSET_TREND_DAYS)
        r = _ret_over(closes, MOM_LOOKBACK - MOM_SKIP, skip_recent=MOM_SKIP)
        vol = _realised_vol(closes, VOL_LOOKBACK)
        if sma is None or r is None or vol is None:
            return False, None, None, "indicator unavailable"
        mult = (1.0 - HYSTERESIS_PCT) if (is_held and slot not in um.LEVERAGED_SLOTS) else 1.0
        if px <= sma * mult:
            return False, None, vol, "below 200d trend"
        if r <= hurdle:
            return False, None, vol, "12-1m return <= cash hurdle"
        if slot in um.LEVERAGED_SLOTS:
            if not (self.leverage_enabled and mods.leverage_allowed):
                return False, None, vol, "leverage not allowed"
            rv20 = _realised_vol(closes, 20)
            if rv20 is None or rv20 >= LEV_VOL_CAP:
                return False, None, vol, "leveraged vol cap"
        return True, r / vol, vol, "pass"

    def _stops_and_targets(self, w: dict[str, float], dv: DataView) -> tuple[dict[str, float], dict[str, float]]:
        stops, targets = {}, {}
        for s, wt in w.items():
            if s == self.cash_symbol or wt <= 0:
                continue
            df = dv.history(s)
            if df.empty:
                continue
            px = float(df["Close"].iloc[-1])
            atr = _atr20(df)
            if atr:
                stops[s] = max(0.01, px - STOP_ATR_MULT * atr)
            if TAKE_PROFIT_PCT is not None and TAKE_PROFIT_PCT > 0:
                targets[s] = round(px * (1.0 + TAKE_PROFIT_PCT), 4)
        return stops, targets

    def generate_targets(
        self, as_of: pd.Timestamp, data_view: DataView, portfolio_state: PortfolioState
    ) -> TargetPortfolio:
        reasons: dict[str, str] = {}
        idx_df = data_view.history(self.index_symbol)
        if idx_df.empty or len(idx_df) < INDEX_TREND_DAYS:
            return TargetPortfolio(
                as_of=as_of.date(), target_weights={}, reasons={"*": "no index data; hold"}, hold_existing=True
            )
        idx_close = idx_df["Close"]
        idx_sma = float(idx_close.iloc[-INDEX_TREND_DAYS:].mean())
        idx_px = float(idx_close.iloc[-1])
        trend_strict = idx_px > idx_sma

        prev_level = self.breaker.level
        mods = self.breaker.update(as_of.date(), portfolio_state.equity, trend_strict)
        escalated = mods.level > prev_level
        if mods.flatten:
            return TargetPortfolio(as_of=as_of.date(), target_weights={}, reasons={"*": "breaker L3 flatten & halt"})

        rebalance = self._is_rebalance_day(data_view)
        current = self._current_weights(portfolio_state, data_view)
        growth_slots = um.GROWTH_SLOTS + um.LEVERAGED_SLOTS
        growth_syms = {self.sym[sl] for sl in growth_slots if sl in self.sym}
        lev_syms = {self.sym[sl] for sl in um.LEVERAGED_SLOTS if sl in self.sym}

        # Non-rebalance day: fast path unless breaker escalated or a held leveraged ETF broke its rule.
        if not rebalance and not escalated:
            lev_exits = set()
            for sl in um.LEVERAGED_SLOTS:
                s = self.sym.get(sl)
                if s and current.get(s, 0.0) > 0:
                    df = self._hist(data_view, sl)
                    if df is None:
                        lev_exits.add(s)
                        continue
                    sma = _sma(df["Close"], ASSET_TREND_DAYS)
                    rv20 = _realised_vol(df["Close"], 20)
                    if (
                        not mods.leverage_allowed
                        or sma is None
                        or float(df["Close"].iloc[-1]) <= sma
                        or rv20 is None
                        or rv20 >= LEV_VOL_CAP
                    ):
                        lev_exits.add(s)
            if not lev_exits:
                return TargetPortfolio(as_of=as_of.date(), target_weights=current, hold_existing=True)
            w = {s: cw for s, cw in current.items() if s not in lev_exits}
            for s in lev_exits:
                reasons[s] = "leveraged ETF daily trend/vol break -> T-bill"
            invested = sum(v for k, v in w.items() if k != self.cash_symbol)
            w[self.cash_symbol] = max(0.0, 1.0 - invested)
            stops, targets = self._stops_and_targets(w, data_view)
            return TargetPortfolio(
                as_of=as_of.date(), target_weights={k: v for k, v in w.items() if v > 1e-9},
                stop_prices=stops, target_prices=targets, reasons=reasons,
            )

        # Mid-month breaker escalation (L1/L2): scale growth down immediately, keep defensive.
        if not rebalance and escalated:
            a_budget = self.plan.sleeve_a * mods.growth_multiplier
            w = {}
            cur_g = {s: cw for s, cw in current.items() if s in growth_syms and cw > 0}
            if not mods.leverage_allowed:
                for s in list(cur_g):
                    if s in lev_syms:
                        cur_g.pop(s)
                        reasons[s] = f"breaker L{mods.level}: exit leverage"
            tot_g = sum(cur_g.values())
            if tot_g > 0 and a_budget > 0:
                scale = min(1.0, a_budget / tot_g)
                for s, cw in cur_g.items():
                    w[s] = cw * scale
                    reasons[s] = f"breaker L{mods.level}: scaled growth ({scale:.2f}x)"
            for sl in um.DEFENSIVE_SLOTS:
                s = self.sym.get(sl)
                if s and current.get(s, 0.0) > 0:
                    w[s] = current[s]
                    reasons[s] = "B: held during breaker"
            invested = sum(w.values())
            if invested < 1.0:
                w[self.cash_symbol] = 1.0 - invested
                reasons[self.cash_symbol] = f"breaker L{mods.level} -> T-bill"
            stops, targets = self._stops_and_targets(w, data_view)
            return TargetPortfolio(
                as_of=as_of.date(), target_weights={k: v for k, v in w.items() if v > 1e-9},
                stop_prices=stops, target_prices=targets, reasons=reasons,
            )

        # ---- Monthly rebalance ----
        bars = {s: data_view.history(s) for s in data_view.symbols()}
        hurdle = self.hurdle_override if self.hurdle_override is not None else etf_cash_return(bars, 252)
        held_any_growth = any(current.get(s, 0.0) > 0 for s in growth_syms)
        idx_mult = (1.0 - HYSTERESIS_PCT) if held_any_growth else 1.0
        index_ok = idx_px > idx_sma * idx_mult

        a_base = 1.0 if self.sleeve_mode == "sleeve_a" else (0.0 if self.sleeve_mode == "sleeve_b" else self.plan.sleeve_a)
        b_base = 1.0 if self.sleeve_mode == "sleeve_b" else (0.0 if self.sleeve_mode == "sleeve_a" else self.plan.sleeve_b)
        a_budget = a_base * mods.growth_multiplier
        w: dict[str, float] = {}

        if a_budget > 0:
            passing: list[tuple[str, str, float, float]] = []
            for slot in growth_slots:
                df = self._hist(data_view, slot)
                if df is None:
                    continue
                s = self.sym[slot]
                ok, score, vol, why = self._passes_growth(slot, df, hurdle, mods, is_held=current.get(s, 0.0) > 0)
                reasons[s] = why
                if ok and index_ok:
                    passing.append((slot, s, score, vol))
                elif ok and not index_ok:
                    reasons[s] = "index below 200d trend"
            top = sorted(passing, key=lambda x: x[2], reverse=True)[:TOP_N]
            if top:
                inv = {s: 1.0 / v for _, s, _, v in top}
                tot = sum(inv.values())
                fill = min(len(top), TOP_N) / TOP_N
                for slot, s, score, _ in top:
                    wt = a_budget * fill * inv[s] / tot
                    if slot in um.LEVERAGED_SLOTS:
                        wt = min(wt, LEV_MAX_WEIGHT)
                    w[s] = wt
                    reasons[s] = f"A rebalance: top-{TOP_N} vol-adj momentum ({score:.2f})"

        if b_base > 0:
            b_each = b_base / len(um.DEFENSIVE_SLOTS)
            for slot in um.DEFENSIVE_SLOTS:
                df = self._hist(data_view, slot)
                s = self.sym.get(slot)
                if df is None or s is None:
                    continue
                sma = _sma(df["Close"], DEFENSIVE_TREND_DAYS)
                mult = (1.0 - HYSTERESIS_PCT) if current.get(s, 0.0) > 0 else 1.0
                if sma is not None and float(df["Close"].iloc[-1]) > sma * mult:
                    w[s] = b_each
                    reasons[s] = "B: above 10-month SMA"
                else:
                    reasons[s] = "B: below 10-month SMA -> T-bill"

        invested = sum(w.values())
        if invested < 1.0:
            w[self.cash_symbol] = 1.0 - invested
            reasons.setdefault(self.cash_symbol, "T-bill remainder")

        stops, targets = self._stops_and_targets(w, data_view)
        return TargetPortfolio(
            as_of=as_of.date(),
            target_weights={s: x for s, x in w.items() if x > 1e-9},
            stop_prices=stops,
            target_prices=targets,
            reasons=reasons,
        )
