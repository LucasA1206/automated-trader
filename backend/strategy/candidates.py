"""
candidates.py — Pre-registered Strategy candidates S1–S4 implementing `Strategy`.

All candidates are long-only, unleveraged, strictly point-in-time via DataView,
and share the exact same `generate_targets(as_of, data_view, portfolio_state)`
interface across backtest and live execution.
"""

from __future__ import annotations

import math
from typing import Optional

import numpy as np
import pandas as pd

from strategy.strategy_base import DataView, PortfolioState, TargetPortfolio

S1_CORE6 = ["SPY", "EFA", "IEF", "GLD", "DBC", "VNQ"]
S1_EXT8 = ["SPY", "EFA", "EEM", "IEF", "TLT", "GLD", "DBC", "VNQ"]
S2_UNIVERSE = [
    "XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY", "XLRE", "XLC",
    "MTUM", "QUAL", "USMV", "VLUE",
]


def _ret_over(closes: pd.Series, lookback: int, skip_recent: int = 0) -> Optional[float]:
    req = lookback + skip_recent + 1
    if len(closes) < req:
        return None
    end_idx = -1 - skip_recent
    start_idx = -1 - skip_recent - lookback
    p0 = float(closes.iloc[start_idx])
    p1 = float(closes.iloc[end_idx])
    if p0 <= 0 or math.isnan(p0) or math.isnan(p1):
        return None
    return (p1 / p0) - 1.0


def _blend_3_6_12(closes: pd.Series) -> Optional[float]:
    r3 = _ret_over(closes, 63)
    r6 = _ret_over(closes, 126)
    r12 = _ret_over(closes, 252)
    if r3 is None or r6 is None or r12 is None:
        return None
    return (r3 + r6 + r12) / 3.0


def _ewma_vol(closes: pd.Series, span: int = 20) -> Optional[float]:
    if len(closes) < span + 5:
        return None
    tail = closes.iloc[-min(len(closes), 80):].to_numpy(dtype=float)
    rets = np.diff(tail) / tail[:-1]
    rets = rets[np.isfinite(rets)]
    if len(rets) < span:
        return None
    alpha = 2.0 / (span + 1.0)
    var = float(np.var(rets[:span]))
    mean_r = float(np.mean(rets[:span]))
    for r in rets[span:]:
        mean_r = (1.0 - alpha) * mean_r + alpha * r
        var = (1.0 - alpha) * var + alpha * ((r - mean_r) ** 2)
    vol = math.sqrt(max(var, 0.0) * 252.0)
    return vol if vol > 1e-6 and not math.isnan(vol) else None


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


class S1TrendDualMomentumStrategy:
    """S1: Low-turnover ETF trend & dual-momentum blend with EWMA vol targeting."""

    def __init__(
        self,
        trend_months: int = 10,
        target_vol: float = 0.08,
        weighting: str = "inverse_vol",
        asset_set: str = "core6",
        cash_symbol: str = "BIL",
        band_abs: float = 0.03,
        band_rel: float = 0.15,
    ):
        self.name = f"S1_sma{trend_months}m_vol{int(target_vol*100)}_{weighting}_{asset_set}"
        self.trend_days = trend_months * 21
        self.target_vol = target_vol
        self.weighting = weighting
        self.assets = S1_CORE6 if asset_set == "core6" else S1_EXT8
        self.cash_symbol = cash_symbol
        self.band_abs = band_abs
        self.band_rel = band_rel

    def generate_targets(
        self,
        as_of: pd.Timestamp,
        data_view: DataView,
        portfolio_state: PortfolioState,
    ) -> TargetPortfolio:
        cash_hist = data_view.history(self.cash_symbol)
        cash_ret12 = _ret_over(cash_hist["Close"], 252) if not cash_hist.empty else 0.0
        cash_ret12 = cash_ret12 if cash_ret12 is not None else 0.0

        passing = []
        vols: dict[str, float] = {}
        rets_df = {}
        for sym in self.assets:
            df = data_view.history(sym)
            if df.empty or len(df) < max(self.trend_days, 253):
                continue
            closes = df["Close"]
            px = float(closes.iloc[-1])
            sma = float(closes.iloc[-self.trend_days:].mean())
            r12 = _ret_over(closes, 252)
            blend = _blend_3_6_12(closes)
            v = _ewma_vol(closes, span=20)
            if r12 is None or blend is None or v is None:
                continue
            rets_df[sym] = closes.pct_change().iloc[-63:]
            if px > sma and r12 > cash_ret12:
                passing.append((sym, blend))
                vols[sym] = v

        raw_weights: dict[str, float] = {}
        reasons: dict[str, str] = {}
        if passing:
            if self.weighting == "inverse_vol":
                inv = {s: 1.0 / vols[s] for s, _ in passing}
                tot = sum(inv.values())
                raw_weights = {s: inv[s] / tot for s, _ in passing}
            else:
                w = 1.0 / len(passing)
                raw_weights = {s: w for s, _ in passing}

            # Portfolio EWMA vol targeting capped at 1.0
            ret_mat = pd.DataFrame({s: rets_df[s] for s in raw_weights}).dropna()
            if len(ret_mat) >= 20:
                w_vec = np.array([raw_weights[s] for s in ret_mat.columns])
                port_rets = ret_mat.values @ w_vec
                port_vol = float(pd.Series(port_rets).ewm(span=20, adjust=False).std().iloc[-1] * math.sqrt(252.0))
                scale = min(1.0, self.target_vol / port_vol) if port_vol > 1e-6 else 1.0
                raw_weights = {s: w * scale for s, w in raw_weights.items()}

            for s in raw_weights:
                reasons[s] = f"S1 pass (SMA{self.trend_days}d + abs_mom)"

        # Apply no-trade tolerance band relative to current portfolio weights
        eq = max(portfolio_state.equity, 1.0)
        final_weights: dict[str, float] = {}
        for s in set(raw_weights) | set(portfolio_state.positions):
            if s == self.cash_symbol:
                continue
            cur_sh = portfolio_state.positions.get(s, 0)
            cur_px = float(data_view.history(s)["Close"].iloc[-1]) if cur_sh > 0 and not data_view.history(s).empty else 0.0
            cur_w = (cur_sh * cur_px) / eq
            tgt_w = raw_weights.get(s, 0.0)
            if cur_w > 0 and tgt_w > 0:
                diff = abs(tgt_w - cur_w)
                if diff <= self.band_abs or (diff / cur_w) <= self.band_rel:
                    final_weights[s] = cur_w
                    continue
            if tgt_w > 0:
                final_weights[s] = tgt_w

        # Remainder in BIL cash ETF (if available)
        invested = sum(final_weights.values())
        if invested < 0.99 and not cash_hist.empty:
            final_weights[self.cash_symbol] = max(0.0, 1.0 - invested)
            reasons[self.cash_symbol] = "cash_reserve"

        return TargetPortfolio(as_of=as_of.date(), target_weights=final_weights, reasons=reasons)


class S2SectorFactorRotationStrategy:
    """S2: Monthly momentum rotation across SPDR sector & factor ETFs with top-2N hysteresis."""

    def __init__(
        self,
        top_n: int = 3,
        ranking: str = "blend",
        use_gate: bool = True,
        weighting: str = "equal",
        cash_symbol: str = "BIL",
    ):
        self.name = f"S2_N{top_n}_{ranking}_gate{int(use_gate)}_{weighting}"
        self.top_n = top_n
        self.ranking = ranking
        self.use_gate = use_gate
        self.weighting = weighting
        self.cash_symbol = cash_symbol

    def _score_series(self, closes: pd.Series) -> Optional[float]:
        if self.ranking == "12-1":
            return _ret_over(closes, 231, skip_recent=21)
        if self.ranking == "6-1":
            return _ret_over(closes, 105, skip_recent=21)
        return _blend_3_6_12(closes)

    def generate_targets(
        self,
        as_of: pd.Timestamp,
        data_view: DataView,
        portfolio_state: PortfolioState,
    ) -> TargetPortfolio:
        # Regime gate: SPY > 200d SMA
        if self.use_gate:
            spy_df = data_view.history("SPY")
            if spy_df.empty or len(spy_df) < 200:
                return TargetPortfolio(as_of=as_of.date(), target_weights={self.cash_symbol: 1.0}, reasons={self.cash_symbol: "spy_missing_fail_safe"})
            spy_c = spy_df["Close"]
            if float(spy_c.iloc[-1]) <= float(spy_c.iloc[-200:].mean()):
                return TargetPortfolio(as_of=as_of.date(), target_weights={self.cash_symbol: 1.0}, reasons={self.cash_symbol: "spy_below_200sma"})

        cash_df = data_view.history(self.cash_symbol)
        cash_r12 = _ret_over(cash_df["Close"], 252) if not cash_df.empty else 0.0
        cash_r12 = cash_r12 if cash_r12 is not None else 0.0

        scored = []
        vols: dict[str, float] = {}
        for sym in S2_UNIVERSE:
            df = data_view.history(sym)
            if df.empty or len(df) < 253:
                continue
            closes = df["Close"]
            sc = self._score_series(closes)
            r12 = _ret_over(closes, 252)
            v = _ewma_vol(closes, span=20)
            if sc is None or r12 is None or v is None:
                continue
            if r12 > cash_r12:
                scored.append((sym, sc))
                vols[sym] = v

        scored.sort(key=lambda x: x[1], reverse=True)
        top_2n = {s for s, _ in scored[: 2 * self.top_n]}
        chosen: list[str] = []
        # Hysteresis: keep incumbents still in top 2N
        for sym in portfolio_state.positions:
            if sym in top_2n and portfolio_state.positions[sym] > 0 and sym not in chosen:
                chosen.append(sym)
        for sym, _ in scored:
            if len(chosen) >= self.top_n:
                break
            if sym not in chosen:
                chosen.append(sym)
        chosen = chosen[: self.top_n]

        weights: dict[str, float] = {}
        reasons: dict[str, str] = {}
        if chosen:
            if self.weighting == "inverse_vol":
                inv = {s: 1.0 / vols[s] for s in chosen}
                tot = sum(inv.values())
                weights = {s: inv[s] / tot for s in chosen}
            else:
                w = 1.0 / len(chosen)
                weights = {s: w for s in chosen}
            for s in chosen:
                reasons[s] = f"S2 top-{self.top_n} ({self.ranking})"
        elif not cash_df.empty:
            weights[self.cash_symbol] = 1.0
            reasons[self.cash_symbol] = "no_abs_mom_survivors"

        return TargetPortfolio(as_of=as_of.date(), target_weights=weights, reasons=reasons)


class S3SlowStockMomentumStrategy:
    """S3: Monthly single-stock momentum on survivorship-free universe with wide ATR stops."""

    def __init__(
        self,
        top_n: int = 5,
        ranking: str = "12-1",
        stop_atr_mult: float = 3.0,
        use_gate: bool = True,
        sector_cap: float = 0.40,
        cash_symbol: str = "BIL",
    ):
        self.name = f"S3_N{top_n}_{ranking}_atr{int(stop_atr_mult)}_gate{int(use_gate)}"
        self.top_n = top_n
        self.ranking = ranking
        self.stop_atr_mult = stop_atr_mult
        self.use_gate = use_gate
        self.sector_cap = sector_cap
        self.cash_symbol = cash_symbol

    def _rank_val(self, closes: pd.Series) -> Optional[float]:
        r12_1 = _ret_over(closes, 231, skip_recent=21)
        r6_1 = _ret_over(closes, 105, skip_recent=21)
        if self.ranking == "12-1":
            return r12_1
        if self.ranking == "6-1":
            return r6_1
        if r12_1 is not None and r6_1 is not None:
            return 0.5 * r12_1 + 0.5 * r6_1
        return None

    def generate_targets(
        self,
        as_of: pd.Timestamp,
        data_view: DataView,
        portfolio_state: PortfolioState,
    ) -> TargetPortfolio:
        if self.use_gate:
            spy_df = data_view.history("SPY")
            if spy_df.empty or len(spy_df) < 200:
                return TargetPortfolio(as_of=as_of.date(), target_weights={}, reasons={})
            spy_c = spy_df["Close"]
            if float(spy_c.iloc[-1]) <= float(spy_c.iloc[-200:].mean()):
                return TargetPortfolio(as_of=as_of.date(), target_weights={}, reasons={})

        cash_df = data_view.history(self.cash_symbol)
        cash_r12 = _ret_over(cash_df["Close"], 252) if not cash_df.empty else 0.0
        cash_r12 = cash_r12 if cash_r12 is not None else 0.0

        max_pos_dollars = max(portfolio_state.equity, 5400.0) / self.top_n
        scored = []
        stops: dict[str, float] = {}
        for sym in data_view.symbols():
            if sym in S1_EXT8 or sym in S2_UNIVERSE or sym in ("BIL", "SHV", "^VIX", "AGG", "QQQ"):
                continue
            df = data_view.history(sym)
            if df.empty or len(df) < 253:
                continue
            # Ensure stock was still trading recently (not already delisted weeks prior)
            if (as_of - df.index[-1]).days > 5:
                continue
            closes = df["Close"]
            px = float(closes.iloc[-1])
            dvol20 = float((closes.iloc[-20:] * df["Volume"].iloc[-20:]).mean())
            if px < 5.0 or dvol20 < 10_000_000.0 or px > max_pos_dollars:
                continue
            rk = self._rank_val(closes)
            r12 = _ret_over(closes, 252)
            atr = _atr20(df)
            if rk is None or r12 is None or atr is None or r12 <= cash_r12:
                continue
            scored.append((sym, rk))
            stops[sym] = round(max(px - self.stop_atr_mult * atr, px * 0.75), 4)

        scored.sort(key=lambda x: x[1], reverse=True)
        top_2n = {s for s, _ in scored[: 2 * self.top_n]}
        chosen: list[str] = []
        sec_counts: dict[str, int] = {}
        max_per_sec = max(1, int(math.floor(self.top_n * self.sector_cap)))

        def _can_add(s: str) -> bool:
            sec = data_view.sector_map.get(s, "Unknown")
            return sec == "Unknown" or sec_counts.get(sec, 0) < max_per_sec

        def _add(s: str) -> None:
            sec = data_view.sector_map.get(s, "Unknown")
            sec_counts[sec] = sec_counts.get(sec, 0) + 1
            chosen.append(s)

        for sym in portfolio_state.positions:
            if sym in top_2n and portfolio_state.positions[sym] > 0 and sym not in chosen and _can_add(sym):
                _add(sym)
        for sym, _ in scored:
            if len(chosen) >= self.top_n:
                break
            if sym not in chosen and _can_add(sym):
                _add(sym)

        w = 1.0 / max(len(chosen), 1)
        weights = {s: w for s in chosen}
        stop_out = {s: stops[s] for s in chosen}
        reasons = {s: f"S3 top-{self.top_n} ({self.ranking})" for s in chosen}
        return TargetPortfolio(as_of=as_of.date(), target_weights=weights, stop_prices=stop_out, reasons=reasons)


class S4ControlLegacyLongHold:
    """S4 Control: Legacy 63d-above-200SMA entries (max 4), optional 3x ATR stop, 20d hold."""

    def __init__(self, use_atr_stop: bool = True):
        self.name = "S4_legacy_3xATR" if use_atr_stop else "S4_legacy_nostop"
        self.use_atr_stop = use_atr_stop

    def generate_targets(
        self,
        as_of: pd.Timestamp,
        data_view: DataView,
        portfolio_state: PortfolioState,
    ) -> TargetPortfolio:
        spy_df = data_view.history("SPY")
        if spy_df.empty or len(spy_df) < 200:
            return TargetPortfolio(as_of=as_of.date(), target_weights={}, reasons={})
        if float(spy_df["Close"].iloc[-1]) <= float(spy_df["Close"].iloc[-200:].mean()):
            return TargetPortfolio(as_of=as_of.date(), target_weights={}, reasons={})

        cands = []
        stops: dict[str, float] = {}
        for sym in data_view.symbols():
            if sym in S1_EXT8 or sym in S2_UNIVERSE or sym in ("BIL", "SHV", "^VIX", "AGG", "QQQ"):
                continue
            df = data_view.history(sym)
            if df.empty or len(df) < 200 or (as_of - df.index[-1]).days > 5:
                continue
            c = df["Close"]
            px = float(c.iloc[-1])
            dvol20 = float((c.iloc[-20:] * df["Volume"].iloc[-20:]).mean())
            sma200 = float(c.iloc[-200:].mean())
            if px < 3.0 or dvol20 < 3_000_000.0 or px <= sma200:
                continue
            r63 = _ret_over(c, 63)
            atr = _atr20(df)
            if r63 is None:
                continue
            cands.append((sym, r63))
            if self.use_atr_stop and atr:
                stops[sym] = round(max(px - 3.0 * atr, px * 0.80), 4)

        cands.sort(key=lambda x: x[1], reverse=True)
        chosen = [s for s, _ in cands[:4]]
        w = 1.0 / max(len(chosen), 1)
        return TargetPortfolio(
            as_of=as_of.date(),
            target_weights={s: w for s in chosen},
            stop_prices={s: stops[s] for s in chosen if s in stops},
            reasons={s: self.name for s in chosen},
        )
