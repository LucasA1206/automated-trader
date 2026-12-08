"""
run_16_strategies.py — Backtest 16 distinct $5k strategies across the risk/reward spectrum
(2008-01-02 to 2026-11-30, US$5,000, IBKR fixed commission, 0.10% slippage/side primary).

Uses the canonical HarnessEngine (zero look-ahead DataView, whole shares, gap-aware stops).
Outputs:
  - benchmark_results_v3/STRATEGIES_16_REPORT.md
  - benchmark_results_v3/strategies_16_results.json
  - benchmark_results_v3/strategies_16_summary.csv
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from strategy.harness import HarnessEngine, block_bootstrap_daily_returns
from strategy.strategy_base import DataView, PortfolioState, Strategy, TargetPortfolio

EODHD_CACHE = Path(__file__).resolve().parent / ".cache" / "eodhd"
YF_LEV_CACHE = Path(__file__).resolve().parent / ".cache" / "yf_leveraged"
OUT = Path(__file__).resolve().parents[2] / "benchmark_results_v3"

START = "2008-01-02"
CAPITAL = 5000.0

EODHD_SYMS = [
    "SPY", "QQQ", "EFA", "EEM",
    "XLK", "XLF", "XLE", "XLV", "XLI", "XLP", "XLY", "XLU", "XLB",
    "GLD", "IEF", "TLT", "AGG", "BIL", "DBC", "VNQ",
]
LEV_SYMS = ["SSO", "QLD"]
SECTORS = ["XLK", "XLF", "XLE", "XLV", "XLI", "XLP", "XLY", "XLU", "XLB"]


# ---------------------------------------------------------------------------
# Helpers (strictly point-in-time via DataView)
# ---------------------------------------------------------------------------

def _close(dv: DataView, sym: str, n: int) -> pd.Series:
    df = dv.history(sym, n)
    if df.empty or len(df) < 2:
        return pd.Series(dtype=float)
    return df["Close"]


def _ret(dv: DataView, sym: str, lookback: int, skip: int = 0) -> float | None:
    c = _close(dv, sym, lookback + skip + 5)
    if len(c) < lookback + skip + 1:
        return None
    end_px = float(c.iloc[-1 - skip])
    start_px = float(c.iloc[-1 - skip - lookback])
    if start_px <= 0 or math.isnan(end_px) or math.isnan(start_px):
        return None
    return end_px / start_px - 1.0


def _sma(dv: DataView, sym: str, window: int) -> float | None:
    c = _close(dv, sym, window + 2)
    if len(c) < window:
        return None
    return float(c.iloc[-window:].mean())


def _last(dv: DataView, sym: str) -> float | None:
    c = _close(dv, sym, 3)
    if c.empty:
        return None
    return float(c.iloc[-1])


def _vol(dv: DataView, sym: str, window: int = 60) -> float | None:
    c = _close(dv, sym, window + 5)
    if len(c) < window + 1:
        return None
    r = c.pct_change().dropna().iloc[-window:]
    v = float(r.std() * math.sqrt(252))
    return v if v > 1e-6 else None


def _atr(dv: DataView, sym: str, window: int = 14) -> float | None:
    df = dv.history(sym, window + 5)
    if len(df) < window + 1:
        return None
    h, l, c = df["High"], df["Low"], df["Close"]
    tr = pd.concat([(h - l), (h - c.shift(1)).abs(), (l - c.shift(1)).abs()], axis=1).max(axis=1)
    v = float(tr.iloc[-window:].mean())
    return v if not math.isnan(v) and v > 0 else None


def _rsi(dv: DataView, sym: str, period: int = 2) -> float | None:
    c = _close(dv, sym, period + 15)
    if len(c) < period + 2:
        return None
    delta = c.diff().dropna()
    gain = delta.clip(lower=0.0).rolling(period).mean()
    loss = (-delta.clip(upper=0.0)).rolling(period).mean()
    g = float(gain.iloc[-1])
    l = float(loss.iloc[-1])
    if l == 0:
        return 100.0
    rs = g / l
    return 100.0 - (100.0 / (1.0 + rs))


def _inv_vol_weights(dv: DataView, syms: list[str], total_weight: float = 1.0, vol_window: int = 60) -> dict[str, float]:
    inv = {}
    for s in syms:
        v = _vol(dv, s, vol_window)
        if v is not None and v > 0:
            inv[s] = 1.0 / v
    if not inv:
        return {}
    tot = sum(inv.values())
    return {s: total_weight * (w / tot) for s, w in inv.items()}


def _above_sma(dv: DataView, sym: str, window: int = 200, hyst_pct: float = 0.0, held: bool = False) -> bool:
    px = _last(dv, sym)
    ma = _sma(dv, sym, window)
    if px is None or ma is None:
        return False
    if held:
        return px >= ma * (1.0 - hyst_pct)
    return px >= ma * (1.0 + hyst_pct)


def _norm_with_cash(weights: dict[str, float], cash_sym: str = "BIL") -> dict[str, float]:
    out = {k: v for k, v in weights.items() if v > 1e-4}
    rem = 1.0 - sum(out.values())
    if rem > 1e-4:
        out[cash_sym] = out.get(cash_sym, 0.0) + rem
    return out


# ---------------------------------------------------------------------------
# 16 Strategies across the Risk / Reward Spectrum
# ---------------------------------------------------------------------------

# --- QUADRANT 1: Low Risk / Low-to-Moderate Reward ---

class S01_CashBondTrend:
    name = "S01_cash_bond_trend"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        bil_r = _ret(dv, "BIL", 252) or 0.0
        passing = []
        for s in ["IEF", "TLT", "GLD"]:
            r12 = _ret(dv, s, 252)
            if r12 is not None and r12 > bil_r and _above_sma(dv, s, 210):
                passing.append(s)
        w = _inv_vol_weights(dv, passing, total_weight=min(0.80, 0.40 * len(passing)))
        w = {k: min(0.45, v) for k, v in w.items()}
        return TargetPortfolio(as_of=as_of.date(), target_weights=_norm_with_cash(w))


class S02_AllWeatherRP:
    name = "S02_all_weather_rp"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        w = _inv_vol_weights(dv, ["SPY", "TLT", "IEF", "GLD", "DBC"], total_weight=1.0, vol_window=60)
        return TargetPortfolio(as_of=as_of.date(), target_weights=_norm_with_cash(w))


class S03_FaberGTAA5:
    name = "S03_faber_gtaa5"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        w = {}
        for s in ["SPY", "EFA", "IEF", "VNQ", "DBC"]:
            if _above_sma(dv, s, 210):
                w[s] = 0.20
        return TargetPortfolio(as_of=as_of.date(), target_weights=_norm_with_cash(w))


class S04_DefensiveTrendInvVol:
    name = "S04_defensive_trend_invvol"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        bil_r = _ret(dv, "BIL", 252) or 0.0
        eq = [s for s in ["SPY", "EFA"] if (_ret(dv, s, 252) or -9) > bil_r and _above_sma(dv, s, 210)]
        non_eq = [s for s in ["GLD", "IEF", "TLT", "DBC"] if (_ret(dv, s, 252) or -9) > bil_r and _above_sma(dv, s, 210)]
        w = _inv_vol_weights(dv, eq + non_eq, total_weight=1.0, vol_window=60)
        eq_sum = sum(w.get(s, 0.0) for s in eq)
        if eq_sum > 0.50:
            scale = 0.50 / eq_sum
            for s in eq:
                w[s] *= scale
        return TargetPortfolio(as_of=as_of.date(), target_weights=_norm_with_cash(w))


# --- QUADRANT 2: Low-to-Moderate Risk / High Reward (High Sharpe / Efficiency) ---

class S05_AntonacciGEM:
    name = "S05_antonacci_gem"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        r_spy = _ret(dv, "SPY", 252)
        r_efa = _ret(dv, "EFA", 252)
        r_bil = _ret(dv, "BIL", 252) or 0.0
        r_agg = _ret(dv, "AGG", 252) or -1.0
        if r_spy is None or r_efa is None:
            return TargetPortfolio(as_of=as_of.date(), target_weights={"BIL": 1.0})
        winner, w_ret = ("SPY", r_spy) if r_spy >= r_efa else ("EFA", r_efa)
        if w_ret > r_bil:
            return TargetPortfolio(as_of=as_of.date(), target_weights={winner: 1.0})
        safe = "AGG" if r_agg > r_bil else "BIL"
        return TargetPortfolio(as_of=as_of.date(), target_weights={safe: 1.0})


class S06_GEMPlusGold:
    name = "S06_gem_plus_gold"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        r_bil = _ret(dv, "BIL", 252) or 0.0
        scored = []
        for s in ["SPY", "QQQ", "EFA", "EEM", "GLD"]:
            r6, r12 = _ret(dv, s, 126), _ret(dv, s, 252)
            if r6 is not None and r12 is not None and r12 > r_bil and _above_sma(dv, s, 200):
                scored.append((0.5 * r6 + 0.5 * r12, s))
        scored.sort(reverse=True)
        top = [s for _, s in scored[:2]]
        w = {s: 0.50 for s in top}
        rem = 1.0 - sum(w.values())
        if rem > 1e-4:
            safe = "IEF" if _above_sma(dv, "IEF", 200) else "BIL"
            w[safe] = w.get(safe, 0.0) + rem
        return TargetPortfolio(as_of=as_of.date(), target_weights=w)


class S07_AdaptiveAssetAlloc:
    name = "S07_adaptive_asset_alloc"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        r_bil = _ret(dv, "BIL", 126) or 0.0
        universe = ["SPY", "QQQ", "EFA", "EEM", "VNQ", "GLD", "TLT", "IEF", "DBC"]
        scored = []
        for s in universe:
            r6 = _ret(dv, s, 126)
            if r6 is not None and r6 > r_bil:
                scored.append((r6, s))
        scored.sort(reverse=True)
        top = [s for _, s in scored[:3]]
        w = _inv_vol_weights(dv, top, total_weight=1.0, vol_window=60)
        return TargetPortfolio(as_of=as_of.date(), target_weights=_norm_with_cash(w))


class S08_CoreSatVolTarget:
    name = "S08_core_sat_voltarget"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        r_bil = _ret(dv, "BIL", 252) or 0.0
        growth = []
        for s in ["SPY", "QQQ", "XLK"]:
            r12_1 = _ret(dv, s, 231, skip=21)
            v = _vol(dv, s, 60)
            if r12_1 is not None and v and r12_1 > r_bil and _above_sma(dv, s, 200):
                growth.append((r12_1 / v, s))
        growth.sort(reverse=True)
        g_top = [s for _, s in growth[:2]]

        def_list = []
        for s in ["GLD", "TLT", "IEF"]:
            r6 = _ret(dv, s, 126)
            if r6 is not None and r6 > 0 and _above_sma(dv, s, 150):
                def_list.append((r6, s))
        def_list.sort(reverse=True)
        d_top = [s for _, s in def_list[:2]]

        w: dict[str, float] = {}
        if g_top:
            gw = _inv_vol_weights(dv, g_top, total_weight=0.65, vol_window=60)
            for k, v in gw.items():
                w[k] = w.get(k, 0.0) + v
        if d_top:
            dw = _inv_vol_weights(dv, d_top, total_weight=0.35, vol_window=60)
            for k, v in dw.items():
                w[k] = w.get(k, 0.0) + v

        # Portfolio vol target ~12%
        est_vol = sum(w[s] * (_vol(dv, s, 60) or 0.15) for s in w)
        if est_vol > 0.12:
            scale = 0.12 / est_vol
            w = {k: v * scale for k, v in w.items()}
        return TargetPortfolio(as_of=as_of.date(), target_weights=_norm_with_cash(w))


# --- QUADRANT 3: Moderate-to-High Risk / High Reward ---

class S09_SectorMomTop3:
    name = "S09_sector_mom_top3"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        if not _above_sma(dv, "SPY", 200):
            w = {"GLD": 0.50, "BIL": 0.50} if _above_sma(dv, "GLD", 200) else {"BIL": 1.0}
            return TargetPortfolio(as_of=as_of.date(), target_weights=w)
        scored = []
        for s in SECTORS:
            r6, r12 = _ret(dv, s, 126), _ret(dv, s, 252)
            if r6 is not None and r12 is not None and _above_sma(dv, s, 200):
                scored.append((0.5 * r6 + 0.5 * r12, s))
        scored.sort(reverse=True)
        top = [s for _, s in scored[:3]]
        w = {s: 1.0 / 3.0 for s in top}
        return TargetPortfolio(as_of=as_of.date(), target_weights=_norm_with_cash(w))


class S10_ConcGrowthDM:
    name = "S10_conc_growth_dm"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        r_bil = _ret(dv, "BIL", 189) or 0.0
        scored = []
        for s in ["QQQ", "XLK", "SPY"]:
            r9 = _ret(dv, s, 189)
            if r9 is not None and r9 > r_bil and _above_sma(dv, s, 200):
                scored.append((r9, s))
        scored.sort(reverse=True)
        if scored:
            return TargetPortfolio(as_of=as_of.date(), target_weights={scored[0][1]: 1.0})
        if _above_sma(dv, "GLD", 200):
            return TargetPortfolio(as_of=as_of.date(), target_weights={"GLD": 0.50, "BIL": 0.50})
        return TargetPortfolio(as_of=as_of.date(), target_weights={"BIL": 1.0})


class S11_Leveraged2xCoreDef:
    name = "S11_leveraged_2x_core_def"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        held_qld = ps.positions.get("QLD", 0) > 0
        held_sso = ps.positions.get("SSO", 0) > 0
        qqq_ok = _above_sma(dv, "QQQ", 200, hyst_pct=0.02, held=held_qld)
        spy_ok = _above_sma(dv, "SPY", 200, hyst_pct=0.02, held=held_sso)
        r_qqq = _ret(dv, "QQQ", 126) or -1.0
        r_spy = _ret(dv, "SPY", 126) or -1.0

        w: dict[str, float] = {}
        # 70% Growth sleeve (2x leveraged when underlying trend is up)
        if qqq_ok and (not spy_ok or r_qqq >= r_spy):
            w["QLD"] = 0.70
        elif spy_ok:
            w["SSO"] = 0.70

        # 30% Defensive sleeve (GLD / IEF trend filtered)
        defs = [s for s in ["GLD", "IEF"] if _above_sma(dv, s, 200)]
        if defs:
            dw = _inv_vol_weights(dv, defs, total_weight=0.30, vol_window=60)
            for k, v in dw.items():
                w[k] = w.get(k, 0.0) + v
        return TargetPortfolio(as_of=as_of.date(), target_weights=_norm_with_cash(w))


class S12_Agg2xMomentum:
    name = "S12_agg_2x_qld_sso"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        held_qld = ps.positions.get("QLD", 0) > 0
        held_sso = ps.positions.get("SSO", 0) > 0
        qqq_ok = _above_sma(dv, "QQQ", 200, hyst_pct=0.02, held=held_qld)
        spy_ok = _above_sma(dv, "SPY", 200, hyst_pct=0.02, held=held_sso)
        r_qqq = _ret(dv, "QQQ", 126) or -1.0
        r_spy = _ret(dv, "SPY", 126) or -1.0
        if qqq_ok and (not spy_ok or r_qqq >= r_spy):
            return TargetPortfolio(as_of=as_of.date(), target_weights={"QLD": 1.0})
        if spy_ok:
            return TargetPortfolio(as_of=as_of.date(), target_weights={"SSO": 1.0})
        if _above_sma(dv, "GLD", 200):
            return TargetPortfolio(as_of=as_of.date(), target_weights={"GLD": 0.50, "BIL": 0.50})
        return TargetPortfolio(as_of=as_of.date(), target_weights={"BIL": 1.0})


# --- QUADRANT 4: High Risk / Low-to-Poor Reward & Stress Controls ---

class S13_Unfiltered2xBH:
    name = "S13_unfiltered_2x_bh"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        return TargetPortfolio(as_of=as_of.date(), target_weights={"QLD": 0.50, "SSO": 0.50})


class S14_DailyWhipsawTrap:
    name = "S14_daily_whipsaw_trap"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        universe = ["SPY", "QQQ", "XLK", "EFA", "EEM", "GLD", "IEF"]
        passing = []
        stops = {}
        for s in universe:
            s20, s50 = _sma(dv, s, 20), _sma(dv, s, 50)
            px = _last(dv, s)
            if s20 and s50 and px and s20 > s50:
                passing.append(s)
                atr = _atr(dv, s, 14)
                if atr:
                    stops[s] = max(0.01, px - 2.0 * atr)
        if not passing:
            return TargetPortfolio(as_of=as_of.date(), target_weights={"BIL": 1.0})
        w = {s: 1.0 / len(passing) for s in passing}
        return TargetPortfolio(as_of=as_of.date(), target_weights=w, stop_prices=stops)


class S15_RSI2MeanReversion:
    name = "S15_rsi2_mean_reversion"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        universe = ["SPY", "QQQ", "EEM", "XLF", "XLE"]
        held = [s for s in universe if ps.positions.get(s, 0) > 0]
        keep = []
        for s in held:
            r2 = _rsi(dv, s, 2)
            px, ma5 = _last(dv, s), _sma(dv, s, 5)
            if r2 is not None and px and ma5 and not (r2 > 70 or px > ma5):
                keep.append(s)
        entries = []
        for s in universe:
            if s in keep:
                continue
            r2 = _rsi(dv, s, 2)
            if r2 is not None and r2 < 10.0:
                entries.append((r2, s))
        entries.sort()
        chosen = (keep + [s for _, s in entries])[:3]
        if not chosen:
            return TargetPortfolio(as_of=as_of.date(), target_weights={"BIL": 1.0})
        w = {s: 1.0 / 3.0 for s in chosen}
        return TargetPortfolio(as_of=as_of.date(), target_weights=_norm_with_cash(w))


class S16_ContrarianLaggards:
    name = "S16_contrarian_laggards"
    def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        universe = SECTORS + ["EEM", "VNQ"]
        scored = []
        for s in universe:
            r12 = _ret(dv, s, 252)
            if r12 is not None:
                scored.append((r12, s))
        scored.sort()  # worst performers first
        bottom = [s for _, s in scored[:3]]
        w = {s: 1.0 / 3.0 for s in bottom}
        return TargetPortfolio(as_of=as_of.date(), target_weights=_norm_with_cash(w))


STRATEGY_SPECS: list[tuple[str, str, Callable[[], Strategy], str, float]] = [
    # (id, quadrant, factory, freq, no_trade_band_pct)
    ("S01", "Q1: Low Risk / Low Reward", S01_CashBondTrend, "monthly", 5.0),
    ("S02", "Q1: Low Risk / Low Reward", S02_AllWeatherRP, "monthly", 5.0),
    ("S03", "Q1: Low Risk / Low Reward", S03_FaberGTAA5, "monthly", 5.0),
    ("S04", "Q1: Low Risk / Low Reward", S04_DefensiveTrendInvVol, "monthly", 5.0),

    ("S05", "Q2: Low-Mod Risk / High Reward", S05_AntonacciGEM, "monthly", 5.0),
    ("S06", "Q2: Low-Mod Risk / High Reward", S06_GEMPlusGold, "monthly", 5.0),
    ("S07", "Q2: Low-Mod Risk / High Reward", S07_AdaptiveAssetAlloc, "monthly", 5.0),
    ("S08", "Q2: Low-Mod Risk / High Reward", S08_CoreSatVolTarget, "monthly", 5.0),

    ("S09", "Q3: High Risk / High Reward", S09_SectorMomTop3, "monthly", 5.0),
    ("S10", "Q3: High Risk / High Reward", S10_ConcGrowthDM, "monthly", 5.0),
    ("S11", "Q3: High Risk / High Reward", S11_Leveraged2xCoreDef, "weekly", 5.0),
    ("S12", "Q3: High Risk / High Reward", S12_Agg2xMomentum, "monthly", 5.0),

    ("S13", "Q4: High Risk / Poor-Trap", S13_Unfiltered2xBH, "monthly", 5.0),
    ("S14", "Q4: High Risk / Poor-Trap", S14_DailyWhipsawTrap, "daily", 0.0),
    ("S15", "Q4: High Risk / Poor-Trap", S15_RSI2MeanReversion, "daily", 0.0),
    ("S16", "Q4: High Risk / Poor-Trap", S16_ContrarianLaggards, "monthly", 5.0),
]


# ---------------------------------------------------------------------------
# Data loading, rebalance calendars, metrics, runner
# ---------------------------------------------------------------------------

def load_bars() -> dict[str, pd.DataFrame]:
    bars: dict[str, pd.DataFrame] = {}
    for s in EODHD_SYMS:
        df = pd.read_csv(EODHD_CACHE / f"{s}.csv", parse_dates=["date"]).set_index("date")
        bars[s] = df[["Open", "High", "Low", "Close", "Volume"]].astype(float).dropna()
    for s in LEV_SYMS:
        df = pd.read_csv(YF_LEV_CACHE / f"{s}.csv", parse_dates=["date"]).set_index("date")
        bars[s] = df[["Open", "High", "Low", "Close", "Volume"]].astype(float).dropna()
    return bars


def get_rebalance_dates(dates: pd.DatetimeIndex, freq: str) -> set[pd.Timestamp]:
    if freq == "daily":
        return set(dates)
    s = pd.Series(dates, index=dates)
    if freq == "weekly":
        # first trading day of each week (executes after prior week's close)
        return set(s.groupby(dates.to_period("W")).first().values)
    # monthly: first trading day of each month (executes after prior month-end close)
    return set(s.groupby(dates.to_period("M")).first().values)


def metrics(eq: pd.Series, spy: pd.Series, cash: pd.Series) -> dict:
    eq = eq.dropna()
    r = eq.pct_change().dropna()
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = (eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1 if yrs > 0 and eq.iloc[-1] > 0 else float("nan")
    dd = eq / eq.cummax() - 1
    maxdd = float(dd.min())
    rf = cash.reindex(eq.index).ffill().pct_change().dropna().reindex(r.index).fillna(0.0)
    ex = r - rf
    sharpe = float(ex.mean() / ex.std() * math.sqrt(252)) if ex.std() > 0 else float("nan")
    sr = spy.reindex(eq.index).ffill().pct_change().dropna().reindex(r.index).fillna(0.0)
    beta = float(np.cov(r, sr)[0, 1] / np.var(sr)) if np.var(sr) > 0 else float("nan")
    trough = dd.idxmin()
    peak = eq.loc[:trough].idxmax()
    rec = eq.loc[trough:][eq.loc[trough:] >= eq.loc[peak]]
    ttr = int((rec.index[0] - peak).days) if len(rec) else None
    return {
        "cagr": cagr,
        "max_dd": maxdd,
        "sharpe": sharpe,
        "calmar": cagr / abs(maxdd) if maxdd < 0 else float("nan"),
        "beta": beta,
        "days_peak_to_recovery": ttr,
        "final": float(eq.iloc[-1]),
    }


def benchmarks(bars: dict[str, pd.DataFrame], idx: pd.DatetimeIndex) -> dict[str, pd.Series]:
    spy, ief, bil = (bars[s]["Close"].reindex(idx).ffill() for s in ("SPY", "IEF", "BIL"))
    out = {"SPY": CAPITAL * spy / spy.iloc[0], "Cash(BIL)": CAPITAL * bil / bil.iloc[0]}
    rets = pd.DataFrame({"s": spy.pct_change(), "i": ief.pct_change()}).fillna(0.0)
    s_v, i_v, vals, last_m = 0.6 * CAPITAL, 0.4 * CAPITAL, [], None
    for dt, row in rets.iterrows():
        s_v *= 1 + row.s
        i_v *= 1 + row.i
        if last_m is not None and dt.month != last_m:
            tot = s_v + i_v
            s_v, i_v = 0.6 * tot, 0.4 * tot
        last_m = dt.month
        vals.append(s_v + i_v)
    out["60/40"] = pd.Series(vals, index=idx)
    return out


def monthly_table(eq: pd.Series) -> pd.DataFrame:
    m = eq.resample("ME").last().pct_change().dropna() * 100
    t = m.to_frame("r")
    t["y"], t["m"] = t.index.year, t.index.month
    return t.pivot(index="y", columns="m", values="r").round(1)


def main():
    t0 = time.time()
    OUT.mkdir(exist_ok=True)
    bars = load_bars()
    dates = bars["SPY"].index[bars["SPY"].index >= START]
    bm = benchmarks(bars, dates[1:])
    spy_c, cash_c = bars["SPY"]["Close"], bars["BIL"]["Close"]

    periods = {
        "GFC": ("2008-07-01", "2009-12-31"),
        "2020": ("2020-01-01", "2020-12-31"),
        "2022": ("2022-01-01", "2022-12-31"),
        "2023+": ("2023-01-01", "2030-01-01"),
        "IS_08_16": ("2008-01-01", "2016-12-31"),
        "OOS_17+": ("2017-01-01", "2030-01-01"),
    }

    bm_metrics = {k: metrics(v, spy_c, cash_c) for k, v in bm.items()}
    bm_periods = {
        p: {k: metrics(v.loc[a:b], spy_c, cash_c) for k, v in bm.items()}
        for p, (a, b) in periods.items()
    }

    all_results: dict[str, dict] = {}
    equities: dict[str, pd.Series] = {}

    for sid, quad, factory, freq, band in STRATEGY_SPECS:
        t_s = time.time()
        rebal = get_rebalance_dates(dates, freq)
        slip_grid = {}
        prim_res = None
        for slip in (0.0, 0.05, 0.10, 0.30):
            strat = factory()
            eng = HarnessEngine(
                initial_capital=CAPITAL,
                slippage_pct=slip,
                stop_slippage_pct=slip,
                no_trade_band_pct=band,
            )
            res = eng.run(strat, bars, dates, rebalance_dates=rebal)
            slip_grid[str(slip)] = metrics(res["equity"], spy_c, cash_c)
            if slip == 0.10:
                prim_res = res

        eq = prim_res["equity"]
        equities[sid] = eq
        trades_df = prim_res["trades_df"]
        n_trades = int(len(trades_df))
        fees = float(trades_df["fees"].sum()) if n_trades else 0.0

        p_metrics = {}
        for pname, (a, b) in periods.items():
            sl = eq.loc[a:b]
            p_metrics[pname] = metrics(sl, spy_c, cash_c)

        rets = eq.pct_change().dropna().to_numpy()
        mc = block_bootstrap_daily_returns(rets, CAPITAL, block_size=21, n_sims=2000, seed=42)
        mc_p50 = float(mc.max_drawdown_pct.quantile(0.50))
        mc_p95 = float(mc.max_drawdown_pct.quantile(0.95))

        prim_m = slip_grid["0.1"]
        oos_sh = p_metrics["OOS_17+"]["sharpe"]
        max_dd_abs = abs(prim_m["max_dd"])
        gate_pass = bool((oos_sh >= 0.50) and (max_dd_abs < 0.40) and (mc_p95 < 45.0))

        all_results[sid] = {
            "id": sid,
            "name": factory().name,
            "quadrant": quad,
            "freq": freq,
            "primary": prim_m,
            "trades": n_trades,
            "commissions": round(fees, 2),
            "slippage_grid": slip_grid,
            "periods": p_metrics,
            "monte_carlo": {
                "max_dd_p50": round(mc_p50, 1),
                "max_dd_p95": round(mc_p95, 1),
            },
            "gate": {
                "oos_sharpe": round(oos_sh, 2),
                "max_dd_pct": round(max_dd_abs * 100, 1),
                "mc_p95_pct": round(mc_p95, 1),
                "passed": gate_pass,
            },
        }
        print(
            f"{sid} ({factory().name:26s}) | CAGR {prim_m['cagr']:6.1%} | MaxDD {prim_m['max_dd']:6.1%} | "
            f"Sharpe {prim_m['sharpe']:5.2f} | OOS Sh {oos_sh:5.2f} | Trades {n_trades:4d} | "
            f"MC95 {mc_p95:4.1f}% | Gate {'PASS' if gate_pass else 'FAIL'} ({time.time()-t_s:.1f}s)",
            flush=True,
        )

    payload = {
        "setup": {
            "start": START,
            "end": str(dates[-1].date()),
            "capital": CAPITAL,
            "commission": "IBKR Fixed ($0.005/sh, $1 min, 1% cap)",
            "primary_slippage_pct": 0.10,
            "monte_carlo_sims": 2000,
        },
        "benchmarks": bm_metrics,
        "benchmark_periods": bm_periods,
        "strategies": all_results,
    }
    (OUT / "strategies_16_results.json").write_text(json.dumps(payload, indent=2, default=str))

    # Summary CSV
    rows = []
    for sid, r in all_results.items():
        m = r["primary"]
        rows.append({
            "id": sid, "name": r["name"], "quadrant": r["quadrant"], "freq": r["freq"],
            "cagr_pct": round(m["cagr"] * 100, 2), "max_dd_pct": round(m["max_dd"] * 100, 2),
            "sharpe": round(m["sharpe"], 2), "calmar": round(m["calmar"], 2),
            "beta": round(m["beta"], 2), "ttr_days": m["days_peak_to_recovery"],
            "final_usd": round(m["final"], 2), "trades": r["trades"], "fees_usd": r["commissions"],
            "oos_cagr_pct": round(r["periods"]["OOS_17+"]["cagr"] * 100, 2),
            "oos_sharpe": r["gate"]["oos_sharpe"],
            "mc_p50_dd": r["monte_carlo"]["max_dd_p50"],
            "mc_p95_dd": r["monte_carlo"]["max_dd_p95"],
            "gate_pass": r["gate"]["passed"],
        })
    pd.DataFrame(rows).to_csv(OUT / "strategies_16_summary.csv", index=False)

    # Build Markdown report modeled on V2_RESULTS.md
    def fmt_ttr(v):
        return str(v) if v is not None else "not recovered"

    md = [
        "# 16-Strategy $5k Spectrum Backtest Report (2008–2026)",
        "",
        f"Setup: `{START}` to `{dates[-1].date()}`, **US$5,000** initial capital, IBKR fixed commission (`$0.005/sh`, `$1.00` min, `1%` cap), "
        "**0.10% slippage per side** (primary), whole-share execution, zero look-ahead (`DataView` + `HarnessEngine`).",
        "Data: EODHD adjusted bars (20 core ETFs) + real adjusted `SSO` (2x SPY) & `QLD` (2x QQQ) daily bars (`2007-01-03` to `2026-11-30`).",
        "Promotion gate: `OOS (2017+) Sharpe >= 0.50`, `Full Max DD < 40.0%`, `Monte Carlo 95th-pct Max DD < 45.0%`.",
        "",
        "## 1. Master Comparison Table (Primary: 0.10% Slippage)",
        "",
        "| ID | Strategy | Quadrant | Freq | CAGR | Max DD | Sharpe | Calmar | Beta | Peak→Rec (d) | Final ($) | Trades | Fees ($) | OOS Sharpe | MC 95% DD | Gate |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for sid, r in all_results.items():
        m = r["primary"]
        g = "**PASS**" if r["gate"]["passed"] else "FAIL"
        md.append(
            f"| {sid} | `{r['name']}` | {r['quadrant']} | {r['freq']} | "
            f"{m['cagr']:.1%} | {m['max_dd']:.1%} | {m['sharpe']:.2f} | {m['calmar']:.2f} | "
            f"{m['beta']:.2f} | {fmt_ttr(m['days_peak_to_recovery'])} | ${m['final']:,.0f} | "
            f"{r['trades']} | ${r['commissions']:,.0f} | {r['gate']['oos_sharpe']:.2f} | "
            f"{r['monte_carlo']['max_dd_p95']:.1f}% | {g} |"
        )
    for bname, bm_m in bm_metrics.items():
        md.append(
            f"| BM | **{bname}** | Benchmark | - | {bm_m['cagr']:.1%} | {bm_m['max_dd']:.1%} | "
            f"{bm_m['sharpe']:.2f} | {bm_m['calmar']:.2f} | {bm_m['beta']:.2f} | "
            f"{fmt_ttr(bm_m['days_peak_to_recovery'])} | ${bm_m['final']:,.0f} | - | - | "
            f"{bm_periods['OOS_17+'][bname]['sharpe']:.2f} | - | Ref |"
        )

    md += [
        "",
        "## 2. Period Breakdown (CAGR / Max DD)",
        "",
        "| ID | Strategy | GFC (08–09) | 2020 | 2022 | 2023+ | IS (08–16) | OOS (17+) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for sid, r in all_results.items():
        p = r["periods"]
        md.append(
            f"| {sid} | `{r['name']}` | "
            + " | ".join(f"{p[k]['cagr']:.1%} / {p[k]['max_dd']:.1%}" for k in ("GFC", "2020", "2022", "2023+", "IS_08_16", "OOS_17+"))
            + " |"
        )
    for bname in ("SPY", "60/40", "Cash(BIL)"):
        md.append(
            f"| BM | **{bname}** | "
            + " | ".join(f"{bm_periods[k][bname]['cagr']:.1%} / {bm_periods[k][bname]['max_dd']:.1%}" for k in ("GFC", "2020", "2022", "2023+", "IS_08_16", "OOS_17+"))
            + " |"
        )

    md += [
        "",
        "## 3. Slippage Sensitivity Grid (CAGR / Max DD)",
        "",
        "| ID | Strategy | 0.00% | 0.05% | 0.10% (Primary) | 0.30% |",
        "|---|---|---|---|---|---|",
    ]
    for sid, r in all_results.items():
        sg = r["slippage_grid"]
        md.append(
            f"| {sid} | `{r['name']}` | "
            + " | ".join(f"{sg[k]['cagr']:.1%} / {sg[k]['max_dd']:.1%}" for k in ("0.0", "0.05", "0.1", "0.3"))
            + " |"
        )

    md += [
        "",
        "## 4. Monte Carlo Block Bootstrap (2,000 sims, 21-day blocks)",
        "",
        "| ID | Strategy | Historical Max DD | MC Median Max DD | MC 95th-pct Max DD | Gate (<45%) |",
        "|---|---|---:|---:|---:|---|",
    ]
    for sid, r in all_results.items():
        mc = r["monte_carlo"]
        ok = "PASS" if mc["max_dd_p95"] < 45.0 else "FAIL"
        md.append(
            f"| {sid} | `{r['name']}` | {abs(r['primary']['max_dd'])*100:.1f}% | "
            f"{mc['max_dd_p50']:.1f}% | {mc['max_dd_p95']:.1f}% | {ok} |"
        )

    # Pick top passing strategy by Sharpe (and top passing by CAGR) to include monthly returns
    passing = [r for r in all_results.values() if r["gate"]["passed"]]
    if passing:
        best_sh = max(passing, key=lambda x: x["primary"]["sharpe"])
        best_cagr = max(passing, key=lambda x: x["primary"]["cagr"])
        for label, item in [("Highest-Sharpe Passing Strategy", best_sh), ("Highest-CAGR Passing Strategy", best_cagr)]:
            mt = monthly_table(equities[item["id"]])
            md += [
                "",
                f"## 5. Monthly Returns (%) — {label}: `{item['id']} {item['name']}`",
                "```",
                mt.to_string(),
                "```",
            ]

    (OUT / "STRATEGIES_16_REPORT.md").write_text("\n".join(md), encoding="utf-8")
    print(f"\nDone in {time.time() - t0:.1f}s. Report written to {OUT / 'STRATEGIES_16_REPORT.md'}")


if __name__ == "__main__":
    main()
