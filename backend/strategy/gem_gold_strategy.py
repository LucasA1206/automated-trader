"""
gem_gold_strategy.py — S06_gem_plus_gold (Amendment A3, PREREGISTRATION_V2.md).

Global Dual Momentum + Gold (strictly point-in-time via DataView):
  - Risk-On Universe (5 slots): EQ_US_LARGE (SPY), EQ_US_GROWTH (QQQ),
    EQ_INTL_DEV (EFA), EQ_EM (EEM), GOLD (GLD).
  - Safe-Haven Fallback (2 slots): BOND_INT (IEF) if close > 200d SMA, else CASH (BIL).
  - Monthly Rebalance (first trading day of each calendar month, signal on prior month-end close):
      * Cash hurdle: FRED DTB3 (via `hurdle_override`) or BIL 252d return. Fail closed to BIL if unavailable.
      * Filter risk-on slots: require BOTH `return_252d > cash_hurdle` AND `close > 200d SMA`.
      * Score passing slots by `0.5 * return_126d + 0.5 * return_252d`.
      * Hold top 2 passing slots at 50% each; any unfilled 50% slot goes to safe-haven fallback.
  - Non-Rebalance Days:
      * Update DrawdownBreaker (L1 15% -> half risk-on to BIL; L2 25% -> 100% safe-haven/BIL;
        L3 40% -> flatten & halt; auto de-escalation after 21 trading days + SPY > 200d SMA).
      * Otherwise return `hold_existing=True` (zero mid-month signal churn).
"""

from __future__ import annotations

import math
from typing import Optional

import numpy as np
import pandas as pd

from strategy import universe_map as um
from strategy.breaker import DrawdownBreaker
from strategy.fred_provider import etf_cash_return
from strategy.strategy_base import DataView, PortfolioState, TargetPortfolio

STRATEGY_NAME = "S06_gem_plus_gold"
TOP_N = 2
SLOT_WEIGHT = 0.50
SMA_DAYS = 200
MOM_6M_DAYS = 126
MOM_12M_DAYS = 252
STOP_ATR_MULT = 6.0


def _ret_over(closes: pd.Series, lookback: int) -> Optional[float]:
    if len(closes) < lookback + 1:
        return None
    p0 = float(closes.iloc[-1 - lookback])
    p1 = float(closes.iloc[-1])
    if p0 <= 0 or math.isnan(p0) or math.isnan(p1):
        return None
    return (p1 / p0) - 1.0


def _sma(closes: pd.Series, n: int = SMA_DAYS) -> Optional[float]:
    if len(closes) < n:
        return None
    val = float(closes.iloc[-n:].mean())
    return val if not math.isnan(val) and val > 0 else None


def _atr20(df: pd.DataFrame) -> Optional[float]:
    if len(df) < 21:
        return None
    sub = df.iloc[-21:]
    h = sub["High"].to_numpy(dtype=float)
    l = sub["Low"].to_numpy(dtype=float)
    c = sub["Close"].to_numpy(dtype=float)
    tr = np.maximum(h[1:] - l[1:], np.maximum(np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])))
    val = float(np.mean(tr))
    return val if val > 0 and not math.isnan(val) else None


class GemGoldStrategy:
    """S06_gem_plus_gold: Global Dual Momentum + Gold with DrawdownBreaker."""

    def __init__(
        self,
        domain: str = um.US,
        breaker: Optional[DrawdownBreaker] = None,
        use_breaker: bool = True,
        use_catastrophe_stop: bool = False,
        rebalance_signal_dates: Optional[set] = None,
    ):
        self.name = STRATEGY_NAME
        self.domain = domain
        self.breaker = breaker or DrawdownBreaker()
        self.use_breaker = use_breaker
        self.use_catastrophe_stop = use_catastrophe_stop
        self.rebalance_signal_dates = rebalance_signal_dates  # set of month-end close dates (sig_dt)
        self.sym = {slot: inst.symbol for slot, inst in um.resolve(domain).items()}
        self.index_symbol = self.sym["EQ_US_LARGE"]
        self.bond_symbol = self.sym[um.BOND_SLOT]
        self.cash_symbol = self.sym[um.CASH_SLOT]
        self.risk_on_symbols = {self.sym[sl] for sl in um.RISK_ON_SLOTS if sl in self.sym}
        self.hurdle_override: Optional[float] = None  # live: set from FRED DTB3 via get_cash_hurdle()

    def _is_rebalance_day(self, as_of: pd.Timestamp, dv: DataView) -> bool:
        if self.rebalance_signal_dates is not None:
            return as_of in self.rebalance_signal_dates or as_of.date() in self.rebalance_signal_dates
        idx = dv.history(self.index_symbol, lookback=2).index
        return len(idx) == 2 and idx[-1].month != idx[-2].month

    def _current_weights(self, ps: PortfolioState, dv: DataView) -> dict[str, float]:
        out: dict[str, float] = {}
        if ps.equity <= 0:
            return out
        for s, sh in ps.positions.items():
            df = dv.history(s, lookback=1)
            if sh and not df.empty:
                out[s] = sh * float(df["Close"].iloc[-1]) / ps.equity
        return out

    def _safe_haven_symbol(self, dv: DataView) -> str:
        df = dv.history(self.bond_symbol)
        if not df.empty:
            sma = _sma(df["Close"], SMA_DAYS)
            if sma is not None and float(df["Close"].iloc[-1]) > sma:
                return self.bond_symbol
        return self.cash_symbol

    def _catastrophe_stops(self, w: dict[str, float], dv: DataView) -> dict[str, float]:
        if not self.use_catastrophe_stop:
            return {}
        stops: dict[str, float] = {}
        for s, wt in w.items():
            if s == self.cash_symbol or wt <= 0:
                continue
            df = dv.history(s)
            if df.empty:
                continue
            atr = _atr20(df)
            if atr:
                stops[s] = max(0.01, round(float(df["Close"].iloc[-1]) - STOP_ATR_MULT * atr, 4))
        return stops

    def evaluate_slot_snapshot(self, dv: DataView, hurdle: Optional[float] = None) -> list[dict]:
        """Return monitoring metrics for all 7 slots (for read-only dashboard & audit logs)."""
        if hurdle is None:
            bars = {s: dv.history(s) for s in dv.symbols()}
            hurdle = self.hurdle_override if self.hurdle_override is not None else etf_cash_return(bars, MOM_12M_DAYS)
        rows = []
        for slot in um.ALL_SLOTS:
            sym = self.sym.get(slot)
            if not sym:
                continue
            df = dv.history(sym)
            role = "risk_on" if slot in um.RISK_ON_SLOTS else ("safe_haven_bond" if slot == um.BOND_SLOT else "cash")
            if df.empty:
                rows.append({"slot": slot, "symbol": sym, "role": role, "close": None, "sma200": None,
                             "above_sma200": False, "ret_6m": None, "ret_12m": None, "score": None, "passes": False})
                continue
            closes = df["Close"]
            px = float(closes.iloc[-1])
            sma = _sma(closes, SMA_DAYS)
            above = bool(sma is not None and px > sma)
            r6 = _ret_over(closes, MOM_6M_DAYS)
            r12 = _ret_over(closes, MOM_12M_DAYS)
            score = (0.5 * r6 + 0.5 * r12) if (r6 is not None and r12 is not None) else None
            if role == "risk_on":
                passes = bool(hurdle is not None and r12 is not None and r6 is not None and r12 > hurdle and above)
            elif role == "safe_haven_bond":
                passes = above
            else:
                passes = True
            rows.append({
                "slot": slot, "symbol": sym, "role": role,
                "close": round(px, 2), "sma200": round(sma, 2) if sma else None,
                "above_sma200": above,
                "ret_6m": round(r6, 4) if r6 is not None else None,
                "ret_12m": round(r12, 4) if r12 is not None else None,
                "score": round(score, 4) if score is not None else None,
                "passes": passes,
            })
        return rows

    def generate_targets(
        self, as_of: pd.Timestamp, data_view: DataView, portfolio_state: PortfolioState
    ) -> TargetPortfolio:
        reasons: dict[str, str] = {}
        idx_df = data_view.history(self.index_symbol)
        if idx_df.empty or len(idx_df) < SMA_DAYS:
            return TargetPortfolio(
                as_of=as_of.date(), target_weights={}, reasons={"*": "insufficient index history; hold"}, hold_existing=True
            )
        idx_close = idx_df["Close"]
        spy_trend_ok = float(idx_close.iloc[-1]) > float(idx_close.iloc[-SMA_DAYS:].mean())

        prev_level = self.breaker.level
        if self.use_breaker:
            mods = self.breaker.update(as_of.date(), portfolio_state.equity, spy_trend_ok)
        else:
            from strategy.breaker import modifiers_for
            mods = modifiers_for(0)
        escalated = mods.level > prev_level

        if mods.flatten:
            return TargetPortfolio(
                as_of=as_of.date(), target_weights={}, reasons={"*": "breaker L3 flatten & halt"}
            )

        rebalance = self._is_rebalance_day(as_of, data_view)
        current = self._current_weights(portfolio_state, data_view)

        # Non-rebalance days: hold existing unless breaker escalated
        if not rebalance and not escalated:
            return TargetPortfolio(as_of=as_of.date(), target_weights=current, hold_existing=True)

        # Mid-month breaker escalation (L1 / L2)
        if not rebalance and escalated:
            w: dict[str, float] = {}
            if mods.level == 1:
                for s, cw in current.items():
                    if s in self.risk_on_symbols and cw > 0:
                        w[s] = cw * 0.5
                        reasons[s] = "breaker L1: cut risk-on weight by 50%"
                    elif s == self.bond_symbol and cw > 0:
                        w[s] = cw
                        reasons[s] = "breaker L1: hold safe-haven bond"
                rem = max(0.0, 1.0 - sum(w.values()))
                if rem > 1e-6:
                    w[self.cash_symbol] = rem
                    reasons[self.cash_symbol] = "breaker L1 -> T-bill"
            else:  # L2: 100% safe-haven / BIL
                safe = self._safe_haven_symbol(data_view)
                w[safe] = 1.0
                reasons[safe] = f"breaker L2: 100% safe-haven ({safe})"
            return TargetPortfolio(
                as_of=as_of.date(),
                target_weights={k: v for k, v in w.items() if v > 1e-9},
                stop_prices=self._catastrophe_stops(w, data_view),
                reasons=reasons,
            )

        # ---- Monthly Rebalance ----
        bars = {s: data_view.history(s) for s in data_view.symbols()}
        hurdle = self.hurdle_override if self.hurdle_override is not None else etf_cash_return(bars, MOM_12M_DAYS)
        if hurdle is None:
            return TargetPortfolio(
                as_of=as_of.date(),
                target_weights={self.cash_symbol: 1.0},
                reasons={self.cash_symbol: "cash hurdle unavailable; fail closed to BIL"},
            )

        scored: list[tuple[float, str]] = []
        for slot in um.RISK_ON_SLOTS:
            sym = self.sym.get(slot)
            if not sym:
                continue
            df = data_view.history(sym)
            if df.empty:
                reasons[sym] = "no history"
                continue
            closes = df["Close"]
            sma = _sma(closes, SMA_DAYS)
            r6 = _ret_over(closes, MOM_6M_DAYS)
            r12 = _ret_over(closes, MOM_12M_DAYS)
            if sma is None or r6 is None or r12 is None:
                reasons[sym] = "insufficient history"
                continue
            if float(closes.iloc[-1]) <= sma:
                reasons[sym] = "below 200d SMA"
                continue
            if r12 <= hurdle:
                reasons[sym] = "12m return <= cash hurdle"
                continue
            score = 0.5 * r6 + 0.5 * r12
            scored.append((score, sym))
            reasons[sym] = f"pass (score {score:.3f})"

        scored.sort(reverse=True)
        w = {}
        if mods.growth_multiplier > 0 and scored:
            for score, sym in scored[:TOP_N]:
                wt = SLOT_WEIGHT * mods.growth_multiplier
                w[sym] = wt
                reasons[sym] = f"S06 top-{TOP_N} risk-on (score {score:.3f}, breaker {mods.growth_multiplier:.1f}x)"

        rem = max(0.0, 1.0 - sum(w.values()))
        if rem > 1e-6:
            if mods.level == 1:
                # L1 routes halved risk-on capital to BIL; unfilled slots use safe-haven
                safe = self._safe_haven_symbol(data_view) if len(scored) < TOP_N else self.cash_symbol
            else:
                safe = self._safe_haven_symbol(data_view)
            w[safe] = w.get(safe, 0.0) + rem
            reasons[safe] = f"safe-haven fallback ({'IEF > 200d SMA' if safe == self.bond_symbol else 'BIL T-bill'})"

        return TargetPortfolio(
            as_of=as_of.date(),
            target_weights={k: v for k, v in w.items() if v > 1e-9},
            stop_prices=self._catastrophe_stops(w, data_view),
            reasons=reasons,
        )
