"""
harness.py — Unified, zero-look-ahead backtest & integrity harness (Phase 1).

Fixes:
  1. Single Strategy interface called identically by live and backtest.
  2. Gap-aware stop fills: low <= stop -> min(stop, open) on gap, stop-first on same bar.
  3. Fixed-capital ($5,400 constant base) AND Compounding modes side-by-side.
  4. Exact compounded Monte Carlo (daily block-bootstrap & trade-level compounded).
  5. Integrity tests: truncation, 1-day delay, price outlier detection, rebalance offsets.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd

from strategy.strategy_base import DataView, PortfolioState, Strategy, TargetPortfolio, ibkr_fixed_commission


@dataclass
class StopFillResult:
    triggered: bool
    fill_price: Optional[float]
    is_gap: bool
    reason: Optional[str]


def evaluate_bar_stop_and_target(
    bar_open: float,
    bar_high: float,
    bar_low: float,
    stop_price: Optional[float],
    target_price: Optional[float] = None,
    stop_slippage_pct: float = 0.10,
    gap_stop_slippage_pct: float = 0.25,
) -> StopFillResult:
    """
    Conservative intrabar stop/target resolution:
      - If low <= stop: stop triggers (checked BEFORE target on same bar).
      - Gap-down (open < stop): fill at open * (1 - gap_stop_slippage), never above stop.
      - Normal stop hit (open >= stop >= low): fill at stop * (1 - stop_slippage).
      - Only if stop does NOT trigger and high >= target: target triggers.
    """
    if stop_price is not None and stop_price > 0 and bar_low <= stop_price:
        if bar_open < stop_price:
            fill = bar_open * (1.0 - gap_stop_slippage_pct / 100.0)
            return StopFillResult(True, round(fill, 4), True, "stop_gap_down")
        fill = stop_price * (1.0 - stop_slippage_pct / 100.0)
        return StopFillResult(True, round(fill, 4), False, "stop_loss")

    if target_price is not None and target_price > 0 and bar_high >= target_price:
        fill = max(bar_open, target_price) if bar_open > target_price else target_price
        return StopFillResult(True, round(fill, 4), bar_open > target_price, "target_hit")

    return StopFillResult(False, None, False, None)


class HarnessEngine:
    """Unified simulation engine executing any `Strategy` with zero look-ahead."""

    def __init__(
        self,
        initial_capital: float = 5400.0,
        slippage_pct: float = 0.10,
        stop_slippage_pct: float = 0.10,
        gap_stop_slippage_pct: float = 0.25,
        min_order_dollars: float = 100.0,
        fixed_capital_mode: bool = False,
        signal_delay_days: int = 0,
        no_trade_band_pct: float = 0.0,
    ):
        self.initial_capital = initial_capital
        self.slippage_pct = slippage_pct
        self.stop_slippage_pct = stop_slippage_pct
        self.gap_stop_slippage_pct = gap_stop_slippage_pct
        self.min_order_dollars = min_order_dollars
        self.fixed_capital_mode = fixed_capital_mode
        self.signal_delay_days = signal_delay_days
        self.no_trade_band = no_trade_band_pct / 100.0  # skip partial trades smaller than this % of portfolio

    def run(
        self,
        strategy: Strategy,
        bars: dict[str, pd.DataFrame],
        dates: pd.DatetimeIndex,
        rebalance_dates: set[pd.Timestamp],
        sector_map: dict[str, str] | None = None,
    ) -> dict:
        """
        Simulate `strategy` over `dates`:
          - Signals generated after bar[t-1] close (using DataView capped at t-1 - delay).
          - Orders executed at bar[t] Open with whole shares and IBKR Fixed commissions.
          - Stops evaluated intrabar on bar[t] High/Low/Open.
        """
        cash = self.initial_capital
        realised_pnl_cum = 0.0
        positions: dict[str, int] = {}
        entry_prices: dict[str, float] = {}
        stop_prices: dict[str, float] = {}
        target_prices: dict[str, float] = {}
        trades: list[dict] = []
        eq_vals: list[float] = []
        unimplementable_rebalances = 0
        total_rebalances = 0
        slip = self.slippage_pct / 100.0

        # Pre-align OHLC arrays to `dates` for O(1) per-bar indexing
        px_open: dict[str, np.ndarray] = {}
        px_high: dict[str, np.ndarray] = {}
        px_low: dict[str, np.ndarray] = {}
        px_close: dict[str, np.ndarray] = {}
        for sym, df_s in bars.items():
            if df_s is None or df_s.empty:
                continue
            al = df_s.reindex(dates)
            px_open[sym] = al["Open"].to_numpy(dtype=float)
            px_high[sym] = al["High"].to_numpy(dtype=float)
            px_low[sym] = al["Low"].to_numpy(dtype=float)
            px_close[sym] = al["Close"].to_numpy(dtype=float)

        for i in range(1, len(dates)):
            dt = dates[i]
            sig_idx = i - 1 - self.signal_delay_days
            if sig_idx < 0:
                eq_vals.append(self.initial_capital)
                continue
            sig_dt = dates[sig_idx]

            # 1. Check intrabar stops on currently held positions
            for sym in list(positions.keys()):
                sh = positions[sym]
                if sh <= 0 or sym not in px_low:
                    continue
                op_i = float(px_open[sym][i])
                hi_i = float(px_high[sym][i])
                lo_i = float(px_low[sym][i])
                if math.isnan(lo_i) or math.isnan(op_i) or math.isnan(hi_i):
                    continue
                res = evaluate_bar_stop_and_target(
                    bar_open=op_i,
                    bar_high=hi_i,
                    bar_low=lo_i,
                    stop_price=stop_prices.get(sym),
                    target_price=target_prices.get(sym),
                    stop_slippage_pct=self.stop_slippage_pct,
                    gap_stop_slippage_pct=self.gap_stop_slippage_pct,
                )
                if res.triggered and res.fill_price is not None:
                    comm = ibkr_fixed_commission(sh, res.fill_price)
                    proceeds = sh * res.fill_price - comm
                    pnl = (res.fill_price - entry_prices[sym]) * sh - comm
                    cash += proceeds
                    realised_pnl_cum += pnl
                    trades.append({
                        "ticker": sym, "action": "SELL", "date": dt.strftime("%Y-%m-%d"),
                        "shares": sh, "price": res.fill_price, "fees": comm,
                        "pnl": round(pnl, 4), "reason": res.reason,
                    })
                    positions.pop(sym, None)
                    entry_prices.pop(sym, None)
                    stop_prices.pop(sym, None)
                    target_prices.pop(sym, None)

            # 2. Rebalance at dt Open if sig_dt (or dt) is a scheduled rebalance
            if dt in rebalance_dates:
                total_rebalances += 1
                mtm_open = cash + sum(
                    sh * float(bars[s].loc[dt, "Open"])
                    for s, sh in positions.items()
                    if s in bars and dt in bars[s].index
                )
                sizing_base = self.initial_capital if self.fixed_capital_mode else mtm_open
                p_state = PortfolioState(
                    as_of=sig_dt.date(),
                    cash=cash,
                    equity=mtm_open,
                    positions=dict(positions),
                    entry_prices=dict(entry_prices),
                    stop_prices=dict(stop_prices),
                )
                dv = DataView(bars, as_of=sig_dt, sector_map=sector_map)
                target: TargetPortfolio = strategy.generate_targets(sig_dt, dv, p_state)
                if target.hold_existing:
                    total_rebalances -= 1
                    desired_sh = None
                else:
                    # Compute whole-share targets
                    desired_sh = {}
                    any_unimplementable = False
                    for sym, w in target.target_weights.items():
                        if w <= 0 or sym not in bars or dt not in bars[sym].index:
                            continue
                        op = float(bars[sym].loc[dt, "Open"])
                        if op <= 0 or math.isnan(op):
                            continue
                        buy_px = op * (1.0 + slip)
                        sh_tgt = int((sizing_base * w) // buy_px)
                        if sh_tgt == 0 and (sizing_base * w) >= self.min_order_dollars:
                            any_unimplementable = True
                        elif sh_tgt > 0:
                            desired_sh[sym] = sh_tgt

                    if any_unimplementable:
                        unimplementable_rebalances += 1

                # Sells first
                if desired_sh is not None:
                    for sym in list(positions.keys()):
                        cur = positions[sym]
                        tgt = desired_sh.get(sym, 0)
                        if cur > tgt and sym in bars and dt in bars[sym].index:
                            qty = cur - tgt
                            op = float(bars[sym].loc[dt, "Open"])
                            sell_px = op * (1.0 - slip)
                            small = tgt > 0 and sizing_base > 0 and (qty * sell_px) / sizing_base < self.no_trade_band
                            if (qty * sell_px >= self.min_order_dollars or tgt == 0) and not small:
                                comm = ibkr_fixed_commission(qty, sell_px)
                                cash += qty * sell_px - comm
                                pnl = (sell_px - entry_prices[sym]) * qty - comm
                                realised_pnl_cum += pnl
                                trades.append({
                                    "ticker": sym, "action": "SELL", "date": dt.strftime("%Y-%m-%d"),
                                    "shares": qty, "price": round(sell_px, 4), "fees": comm,
                                    "pnl": round(pnl, 4), "reason": "rebalance_trim",
                                })
                                if tgt == 0:
                                    positions.pop(sym, None)
                                    entry_prices.pop(sym, None)
                                    stop_prices.pop(sym, None)
                                    target_prices.pop(sym, None)
                                else:
                                    positions[sym] = tgt

                    # Buys second
                    for sym, tgt in desired_sh.items():
                        cur = positions.get(sym, 0)
                        if tgt > cur and sym in bars and dt in bars[sym].index:
                            op = float(bars[sym].loc[dt, "Open"])
                            buy_px = op * (1.0 + slip)
                            if cur > 0 and sizing_base > 0 and ((tgt - cur) * buy_px) / sizing_base < self.no_trade_band:
                                continue
                            qty = min(tgt - cur, int(cash // buy_px))
                            while qty > 0 and (qty * buy_px + ibkr_fixed_commission(qty, buy_px)) > cash:
                                qty -= 1
                            if qty > 0 and (qty * buy_px) >= self.min_order_dollars:
                                comm = ibkr_fixed_commission(qty, buy_px)
                                cash -= qty * buy_px + comm
                                prev_cost = entry_prices.get(sym, 0.0) * cur
                                entry_prices[sym] = (prev_cost + qty * buy_px) / (cur + qty)
                                positions[sym] = cur + qty
                                if sym in target.stop_prices:
                                    stop_prices[sym] = target.stop_prices[sym]
                                if sym in target.target_prices:
                                    target_prices[sym] = target.target_prices[sym]
                                trades.append({
                                    "ticker": sym, "action": "BUY", "date": dt.strftime("%Y-%m-%d"),
                                    "shares": qty, "price": round(buy_px, 4), "fees": comm,
                                    "pnl": 0.0, "reason": target.reasons.get(sym, "rebalance_buy"),
                                })

            # 3. End-of-day equity
            if self.fixed_capital_mode:
                unrealised = sum(
                    sh * (float(px_close[s][i]) - entry_prices[s])
                    for s, sh in positions.items()
                    if s in px_close and not math.isnan(px_close[s][i])
                )
                eq_vals.append(self.initial_capital + realised_pnl_cum + unrealised)
            else:
                eod_pos = sum(
                    sh * float(px_close[s][i])
                    for s, sh in positions.items()
                    if s in px_close and not math.isnan(px_close[s][i])
                )
                eq_vals.append(cash + eod_pos)

        eq_series = pd.Series(eq_vals, index=dates[1:])
        return {
            "equity": eq_series,
            "trades_df": pd.DataFrame(trades),
            "total_rebalances": total_rebalances,
            "unimplementable_rebalances": unimplementable_rebalances,
            "unimplementable_pct": round((unimplementable_rebalances / max(total_rebalances, 1)) * 100.0, 2),
        }


def block_bootstrap_daily_returns(
    daily_returns: np.ndarray,
    initial_capital: float = 5400.0,
    block_size: int = 5,
    n_sims: int = 5000,
    seed: int = 42,
    shuffle: bool = True,
) -> pd.DataFrame:
    """
    Compounded block-bootstrap of daily portfolio returns.
    When shuffle=False, reproduces the exact compounded final equity.
    """
    rets = np.asarray(daily_returns, dtype=float)
    n = len(rets)
    if n == 0:
        return pd.DataFrame(columns=["sim", "final_equity", "max_drawdown_pct"])

    if not shuffle:
        path = initial_capital * np.cumprod(1.0 + rets)
        peaks = np.maximum.accumulate(np.insert(path, 0, initial_capital))[1:]
        dd = abs(float(np.min((path - peaks) / np.maximum(peaks, 1e-9)))) * 100.0
        return pd.DataFrame([{"sim": 0, "final_equity": round(float(path[-1]), 2), "max_drawdown_pct": round(dd, 2)}])

    rng = np.random.default_rng(seed)
    rows = []
    max_start = max(n - block_size + 1, 1)
    for k in range(n_sims):
        idxs = []
        while len(idxs) < n:
            st = int(rng.integers(0, max_start))
            idxs.extend(range(st, min(st + block_size, n)))
        samp = rets[idxs[:n]]
        path = initial_capital * np.cumprod(1.0 + samp)
        peaks = np.maximum.accumulate(np.insert(path, 0, initial_capital))[1:]
        dd = abs(float(np.min((path - peaks) / np.maximum(peaks, 1e-9)))) * 100.0
        rows.append({"sim": k, "final_equity": round(float(path[-1]), 2), "max_drawdown_pct": round(dd, 2)})
    return pd.DataFrame(rows)


def bootstrap_trades_compounded(
    trade_returns_pct: np.ndarray,
    initial_capital: float = 5400.0,
    n_sims: int = 5000,
    seed: int = 42,
    shuffle: bool = True,
) -> pd.DataFrame:
    """
    Compounded trade-level bootstrap (`equity * prod(1 + r_i)`).
    When shuffle=False, reproduces the exact compounded final equity.
    """
    r = np.asarray(trade_returns_pct, dtype=float) / 100.0
    n = len(r)
    if n == 0:
        return pd.DataFrame(columns=["sim", "final_equity", "max_drawdown_pct"])

    if not shuffle:
        path = initial_capital * np.cumprod(1.0 + r)
        peaks = np.maximum.accumulate(np.insert(path, 0, initial_capital))[1:]
        dd = abs(float(np.min((path - peaks) / np.maximum(peaks, 1e-9)))) * 100.0
        return pd.DataFrame([{"sim": 0, "final_equity": round(float(path[-1]), 2), "max_drawdown_pct": round(dd, 2)}])

    rng = np.random.default_rng(seed)
    rows = []
    for k in range(n_sims):
        samp = r[rng.integers(0, n, size=n)]
        path = initial_capital * np.cumprod(1.0 + samp)
        peaks = np.maximum.accumulate(np.insert(path, 0, initial_capital))[1:]
        dd = abs(float(np.min((path - peaks) / np.maximum(peaks, 1e-9)))) * 100.0
        rows.append({"sim": k, "final_equity": round(float(path[-1]), 2), "max_drawdown_pct": round(dd, 2)})
    return pd.DataFrame(rows)


def detect_price_outliers(df: pd.DataFrame, max_single_bar_jump_pct: float = 50.0) -> list[dict]:
    """Detect potential unadjusted splits or bad ticks where |Close/prev_Close - 1| > threshold."""
    if df is None or len(df) < 2:
        return []
    ret_pct = df["Close"].pct_change().abs() * 100.0
    hits = ret_pct[ret_pct > max_single_bar_jump_pct]
    return [{"date": idx.strftime("%Y-%m-%d"), "jump_pct": round(float(val), 2)} for idx, val in hits.items()]


def verify_truncation_invariance(
    strategy: Strategy,
    bars: dict[str, pd.DataFrame],
    as_of: pd.Timestamp,
    portfolio_state: PortfolioState,
    sector_map: dict[str, str] | None = None,
) -> bool:
    """Prove zero look-ahead: targets from full bars@as_of == targets from bars truncated at as_of."""
    full_dv = DataView(bars, as_of=as_of, sector_map=sector_map)
    truncated_bars = {sym: df.loc[df.index <= as_of].copy() for sym, df in bars.items()}
    trunc_dv = DataView(truncated_bars, as_of=as_of, sector_map=sector_map)

    t_full = strategy.generate_targets(as_of, full_dv, portfolio_state)
    t_trunc = strategy.generate_targets(as_of, trunc_dv, portfolio_state)
    return t_full.target_weights == t_trunc.target_weights and t_full.stop_prices == t_trunc.stop_prices
