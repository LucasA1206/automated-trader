"""
simulator.py — Vectorized zero-look-ahead simulator for Blitz Trader & T4-T9 diagnostics.

Precomputes t-1 shifted NumPy feature matrices and composite score matrices so
1,000+ random-baseline and ablation/sensitivity runs complete in seconds while
preserving exact zero-look-ahead bar-by-bar execution.
"""

from __future__ import annotations

import json
import math
from typing import Optional

import numpy as np
import pandas as pd

from benchmark.metrics import ibkr_commission
from strategy.config import DEFAULT_CONFIG
from strategy.exit_engine import (
    COMMISSION_CUSHION_PCT,
    INITIAL_STOP_ATR_MULTIPLIER_DEFAULT,
    INITIAL_STOP_ATR_MULTIPLIER_STRONG,
    PARTIAL_EXIT_R_MULTIPLE,
    PROGRESSIVE_BREAKEVEN_R,
    TIME_EXIT_HARD_DAYS,
    TRAIL_ATR_MULTIPLIER,
)
from strategy.scoring_engine import PENALTIES, SCORE_MARGINAL, WEIGHTS

_SECTOR_TO_ETF = {
    "Technology": "XLK",
    "Health Care": "XLV",
    "Finance": "XLF",
    "Consumer Discretionary": "XLY",
    "Consumer Staples": "XLP",
    "Energy": "XLE",
    "Industrials": "XLI",
    "Basic Materials": "XLB",
    "Utilities": "XLU",
    "Real Estate": "XLRE",
    "Telecommunications": "XLC",
}


def _wilder_atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    prev_c = close.shift(1)
    tr = pd.concat([(high - low), (high - prev_c).abs(), (low - prev_c).abs()], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def _rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.where(delta > 0, 0.0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(period).mean()
    rs = gain / loss.replace(0.0, np.nan)
    return (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)


def _adx(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    up = high.diff()
    dn = -low.diff()
    plus_dm = up.where((up > dn) & (up > 0), 0.0)
    minus_dm = dn.where((dn > up) & (dn > 0), 0.0)
    tr = _wilder_atr(high, low, close, 1)
    atr_s = tr.rolling(period).mean().replace(0.0, np.nan)
    plus_di = 100.0 * (plus_dm.rolling(period).mean() / atr_s)
    minus_di = 100.0 * (minus_dm.rolling(period).mean() / atr_s)
    dx = (100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0.0, np.nan)).fillna(0.0)
    return dx.rolling(period).mean().fillna(20.0)


def prepare_simulation_context(
    market_data: dict,
    sma_short: int = 20,
    sma_long: int = 200,
) -> dict:
    """Precompute strictly t-1 shifted NumPy matrices for fast zero-look-ahead simulation."""
    bars = market_data["bars"]
    universe = market_data["universe"]
    sector_map = market_data["sector_map"]

    spy_df = bars["SPY"]
    vix_df = bars["^VIX"]
    dates = spy_df.index.intersection(vix_df.index)
    spy_df = spy_df.reindex(dates)
    vix_c = vix_df["Close"].reindex(dates).ffill()

    spy_c = spy_df["Close"]
    spy_o = spy_df["Open"]
    spy_prev_c = spy_c.shift(1)
    spy_1d_prev = (spy_c.shift(1) / spy_c.shift(2) - 1.0) * 100.0
    spy_gap_open_pct = ((spy_o - spy_prev_c) / spy_prev_c) * 100.0
    spy_sma50_prev = spy_c.rolling(50).mean().shift(1)
    spy_sma200_prev = spy_c.rolling(sma_long).mean().shift(1)
    spy_10d_low_prev = spy_c.rolling(10).min().shift(1)
    spy_ret_63_prev = spy_c.shift(1) / spy_c.shift(64) - 1.0
    spy_daily_ret = spy_c.pct_change()

    vix_prev = vix_c.shift(1)
    vix_3d_spike_prev = ((vix_c.shift(1) / vix_c.shift(4)) - 1.0) * 100.0

    sec_ret_63 = {}
    for etf in market_data.get("sector_etfs", []):
        ec = bars[etf]["Close"].reindex(dates)
        sec_ret_63[etf] = ec.shift(1) / ec.shift(64) - 1.0
    sec_df = pd.DataFrame(sec_ret_63, index=dates)

    opens = pd.DataFrame({t: bars[t]["Open"] for t in universe}).reindex(dates)
    highs = pd.DataFrame({t: bars[t]["High"] for t in universe}).reindex(dates)
    lows = pd.DataFrame({t: bars[t]["Low"] for t in universe}).reindex(dates)
    closes = pd.DataFrame({t: bars[t]["Close"] for t in universe}).reindex(dates)
    vols = pd.DataFrame({t: bars[t]["Volume"] for t in universe}).reindex(dates)

    prev_close = closes.shift(1)
    sma_short_prev = closes.rolling(sma_short).mean().shift(1)
    sma_50_prev = closes.rolling(50).mean().shift(1)
    sma_long_prev = closes.rolling(sma_long).mean().shift(1)
    dvol_20_prev = (closes * vols).rolling(20).mean().shift(1)
    vol_20_prev = vols.rolling(20).mean().shift(1)
    rel_vol_prev = (vols.shift(1) / vol_20_prev.replace(0.0, np.nan)).fillna(1.0)
    high_52w_prev = highs.rolling(252).max().shift(1)
    prox_52w_prev = (prev_close / high_52w_prev.replace(0.0, np.nan)).clip(0.0, 1.0)

    mom_63_prev = closes.shift(1) / closes.shift(64) - 1.0
    mom_126_prev = closes.shift(1) / closes.shift(127) - 1.0
    mom_blend_prev = 0.5 * mom_63_prev + 0.5 * mom_126_prev

    atr_dict, rsi_dict, adx_dict, macd_dict, bbw_dict, bbp_dict, beta_dict, gap_pen_dict = (
        {}, {}, {}, {}, {}, {}, {}, {}
    )
    spy_var_252 = spy_daily_ret.rolling(252).var().shift(1)

    for t in universe:
        h, l, c, o = highs[t], lows[t], closes[t], opens[t]
        atr_dict[t] = _wilder_atr(h, l, c, 14).shift(1)
        rsi_dict[t] = _rsi(c, 14).shift(1)
        adx_dict[t] = _adx(h, l, c, 14).shift(1)

        ema12 = c.ewm(span=12, adjust=False).mean()
        ema26 = c.ewm(span=26, adjust=False).mean()
        macd_line = ema12 - ema26
        sig_line = macd_line.ewm(span=9, adjust=False).mean()
        macd_dict[t] = (macd_line - sig_line).shift(1)

        ma20 = c.rolling(20).mean()
        sd20 = c.rolling(20).std()
        bbw_dict[t] = ((4.0 * sd20) / ma20.replace(0.0, np.nan)).shift(1)
        bbp_dict[t] = ((c - (ma20 - 2.0 * sd20)) / (4.0 * sd20).replace(0.0, np.nan)).shift(1)

        t_ret = c.pct_change()
        cov_252 = t_ret.rolling(252).cov(spy_daily_ret).shift(1)
        beta_dict[t] = (cov_252 / spy_var_252.replace(0.0, np.nan)).clip(0.5, 3.0).fillna(1.0)

        overnight_gap = ((o - c.shift(1)) / c.shift(1)).abs()
        gap_pen_dict[t] = (overnight_gap > 0.04).rolling(60).sum().shift(1).fillna(0.0)

    atr_df = pd.DataFrame(atr_dict, index=dates)
    rsi_df = pd.DataFrame(rsi_dict, index=dates)
    adx_df = pd.DataFrame(adx_dict, index=dates)
    macd_df = pd.DataFrame(macd_dict, index=dates)
    bbw_df = pd.DataFrame(bbw_dict, index=dates)
    bbp_df = pd.DataFrame(bbp_dict, index=dates)
    beta_df = pd.DataFrame(beta_dict, index=dates)
    gap_pen_df = pd.DataFrame(gap_pen_dict, index=dates)
    resid_mom_df = mom_63_prev.sub(beta_df.mul(spy_ret_63_prev, axis=0))
    breadth_series = ((prev_close > sma_50_prev).sum(axis=1) / max(len(universe), 1)) * 100.0

    # Vectorized sub-scores (T x N NumPy arrays)
    T_len, N_len = len(dates), len(universe)
    sec_etfs_per_col = [_SECTOR_TO_ETF.get(sector_map.get(t, "Unknown"), "") for t in universe]
    sec_leaders_per_day = []
    sec_in_top6 = np.full((T_len, N_len), 0.3, dtype=float)
    sec_allowed_mask = np.ones((T_len, N_len), dtype=bool)
    for idx_t in range(T_len):
        row = sec_df.iloc[idx_t].dropna().sort_values(ascending=False)
        leaders = set(row.index[:6])
        sec_leaders_per_day.append(leaders)
        if leaders:
            for j, se in enumerate(sec_etfs_per_col):
                if se in leaders:
                    sec_in_top6[idx_t, j] = 1.0
                elif se:
                    sec_allowed_mask[idx_t, j] = False

    rsi_arr = rsi_df.to_numpy(dtype=float)
    rsi_sub = np.where((rsi_arr >= 40.0) & (rsi_arr <= 55.0), 1.0, np.where((rsi_arr >= 35.0) & (rsi_arr <= 65.0), 0.6, 0.2))
    adx_arr = adx_df.to_numpy(dtype=float)
    adx_sub = np.where(adx_arr >= 15.0, np.clip((adx_arr - 15.0) / 25.0, 0.0, 1.0), 0.0)
    beta_arr = beta_df.to_numpy(dtype=float)
    beta_sub = np.where((beta_arr >= 0.8) & (beta_arr <= 1.8), 1.0, 0.5)
    macd_arr = macd_df.to_numpy(dtype=float)
    macd_sub = np.where(macd_arr > 0.0, 1.0, 0.2)

    sub_arrays = {
        "relative_strength": np.nan_to_num(np.clip((mom_blend_prev.to_numpy(dtype=float) + 0.10) / 0.50, 0.0, 1.0), nan=0.0),
        "high_52w_proximity": np.nan_to_num(np.clip((prox_52w_prev.to_numpy(dtype=float) - 0.70) / 0.30, 0.0, 1.0), nan=0.0),
        "relative_volume": np.nan_to_num(np.clip((rel_vol_prev.to_numpy(dtype=float) - 0.5) / 2.0, 0.0, 1.0), nan=0.5),
        "rsi_zone": rsi_sub,
        "sector_rs": sec_in_top6,
        "adx_trend": adx_sub,
        "breakout_quality": np.nan_to_num(np.clip(1.0 - (bbw_df.to_numpy(dtype=float) / 0.25), 0.0, 1.0), nan=0.5),
        "macd_histogram": macd_sub,
        "bollinger_position": np.nan_to_num(np.clip(bbp_df.to_numpy(dtype=float), 0.0, 1.0), nan=0.5),
        "beta": beta_sub,
        "gap_history": np.clip(gap_pen_df.to_numpy(dtype=float) / 4.0, 0.0, 1.0),
    }

    opens_np = opens.to_numpy(dtype=float)
    highs_np = highs.to_numpy(dtype=float)
    lows_np = lows.to_numpy(dtype=float)
    closes_np = closes.to_numpy(dtype=float)
    prev_close_np = prev_close.to_numpy(dtype=float)
    sma_short_np = sma_short_prev.to_numpy(dtype=float)
    sma_long_np = sma_long_prev.to_numpy(dtype=float)
    dvol_np = dvol_20_prev.to_numpy(dtype=float)
    atr_np = atr_df.to_numpy(dtype=float)
    atr_pct_np = (atr_np / np.where(prev_close_np > 0, prev_close_np, np.nan)) * 100.0

    # Precompute mandatory filter eligibility matrix (T x N)
    elig_base_np = (
        np.isfinite(prev_close_np) & np.isfinite(sma_long_np) & np.isfinite(dvol_np) & np.isfinite(atr_pct_np)
        & (prev_close_np >= 3.0)
        & (dvol_np >= 3_000_000.0)
        & (prev_close_np > sma_long_np)
        & (atr_pct_np >= 1.5) & (atr_pct_np <= 12.0)
    )

    return {
        "dates": dates,
        "universe": universe,
        "sector_map": sector_map,
        "sectors_list": [sector_map.get(t, "Unknown") for t in universe],
        "spy_o": spy_o,
        "spy_c": spy_c,
        "spy_o_np": spy_o.to_numpy(dtype=float),
        "spy_c_np": spy_c.to_numpy(dtype=float),
        "spy_prev_c_np": spy_prev_c.to_numpy(dtype=float),
        "spy_1d_prev_np": spy_1d_prev.fillna(0.0).to_numpy(dtype=float),
        "spy_gap_open_np": spy_gap_open_pct.fillna(0.0).to_numpy(dtype=float),
        "spy_sma50_np": spy_sma50_prev.to_numpy(dtype=float),
        "spy_sma200_np": spy_sma200_prev.to_numpy(dtype=float),
        "spy_10d_low_np": spy_10d_low_prev.to_numpy(dtype=float),
        "vix_prev_np": vix_prev.to_numpy(dtype=float),
        "vix_spike_np": vix_3d_spike_prev.fillna(0.0).to_numpy(dtype=float),
        "breadth_np": breadth_series.to_numpy(dtype=float),
        "sec_allowed_np": sec_allowed_mask,
        "opens_np": opens_np,
        "highs_np": highs_np,
        "lows_np": lows_np,
        "closes_np": closes_np,
        "prev_close_np": prev_close_np,
        "sma_short_np": sma_short_np,
        "atr_np": atr_np,
        "atr_pct_np": atr_pct_np,
        "adx_np": adx_arr,
        "beta_np": beta_arr,
        "resid_mom_np": resid_mom_df.to_numpy(dtype=float),
        "elig_base_np": elig_base_np,
        "sub_arrays": sub_arrays,
    }


def _compute_score_matrix(ctx: dict, enable_score_group: Optional[str]) -> np.ndarray:
    ohlcv_keys = [
        "relative_strength", "high_52w_proximity", "relative_volume", "rsi_zone",
        "sector_rs", "adx_trend", "breakout_quality", "macd_histogram",
        "bollinger_position", "beta",
    ]
    disabled_map = {
        "momentum": {"relative_strength", "high_52w_proximity", "sector_rs"},
        "trend": {"adx_trend", "breakout_quality"},
        "oscillators": {"rsi_zone", "macd_histogram", "bollinger_position"},
        "volume": {"relative_volume", "beta"},
    }
    skip_keys = disabled_map.get(enable_score_group, set()) if enable_score_group else set()
    active_keys = [k for k in ohlcv_keys if k not in skip_keys]
    avail_weight = max(float(sum(WEIGHTS[k] for k in active_keys)), 1.0)

    raw_pts = np.zeros_like(ctx["opens_np"], dtype=float)
    for k in active_keys:
        raw_pts += ctx["sub_arrays"][k] * WEIGHTS[k]
    raw_pts += ctx["sub_arrays"]["gap_history"] * PENALTIES["gap_history"]
    return np.round(np.clip((raw_pts / avail_weight) * 100.0, 0.0, 100.0), 2)


def run_bot_simulation(
    ctx: dict,
    start_idx: int = 252,
    end_idx: Optional[int] = None,
    initial_capital: float = 5400.0,
    risk_per_trade_pct: float = 1.0,
    max_positions: int = 8,
    slippage_pct: float = 0.10,
    score_threshold: float = SCORE_MARGINAL,
    atr_stop_mult: float = INITIAL_STOP_ATR_MULTIPLIER_DEFAULT,
    max_hold_days: int = TIME_EXIT_HARD_DAYS,
    enable_regime_gate: bool = True,
    enable_tiers: bool = True,
    enable_gap_veto: bool = True,
    enable_sector_gate: bool = True,
    enable_beta_sizing: bool = True,
    enable_partial_target: bool = True,
    enable_trailing_stop: bool = True,
    enable_ma_exit: bool = True,
    enable_time_exit: bool = True,
    enable_market_linked_exit: bool = True,
    enable_score_group: Optional[str] = None,
    signal_delay_days: int = 0,
    use_residual_momentum: bool = False,
    random_entry_seed: Optional[int] = None,
    fixed_exit_days: Optional[int] = None,
    random_exit_seed: Optional[int] = None,
    random_exit_lengths: Optional[list[int]] = None,
    collect_candidates: bool = False,
    _cached_scores: Optional[np.ndarray] = None,
) -> dict:
    """Run vectorized-backed zero-look-ahead simulation over ctx['dates'][start_idx:end_idx]."""
    dates = ctx["dates"]
    n_total = len(dates)
    end_idx = n_total if end_idx is None else min(end_idx, n_total)
    universe = ctx["universe"]
    sectors_list = ctx["sectors_list"]
    slip = slippage_pct / 100.0

    score_mat = _cached_scores if _cached_scores is not None else _compute_score_matrix(ctx, enable_score_group)
    opens_np = ctx["opens_np"]
    highs_np = ctx["highs_np"]
    lows_np = ctx["lows_np"]
    closes_np = ctx["closes_np"]
    prev_close_np = ctx["prev_close_np"]
    sma_short_np = ctx["sma_short_np"]
    atr_np = ctx["atr_np"]
    atr_pct_np = ctx["atr_pct_np"]
    adx_np = ctx["adx_np"]
    beta_np = ctx["beta_np"]
    resid_np = ctx["resid_mom_np"]
    elig_base_np = ctx["elig_base_np"]
    sec_allowed_np = ctx["sec_allowed_np"]
    sub_arrays = ctx["sub_arrays"]

    spy_c_np = ctx["spy_c_np"]
    spy_prev_c_np = ctx["spy_prev_c_np"]
    spy_1d_np = ctx["spy_1d_prev_np"]
    spy_gap_np = ctx["spy_gap_open_np"]
    spy_sma50_np = ctx["spy_sma50_np"]
    spy_sma200_np = ctx["spy_sma200_np"]
    spy_10d_low_np = ctx["spy_10d_low_np"]
    vix_np = ctx["vix_prev_np"]
    vix_spike_np = ctx["vix_spike_np"]
    breadth_np = ctx["breadth_np"]

    rng_entry = np.random.default_rng(random_entry_seed) if random_entry_seed is not None else None
    rng_exit = np.random.default_rng(random_exit_seed) if random_exit_seed is not None else None
    fast_mode = (random_entry_seed is not None) and (not collect_candidates)

    cash = initial_capital
    open_positions: dict[int, dict] = {}
    closed_trades: list[dict] = []
    candidate_records: list[dict] = []
    eq_vals, eq_dates, in_mkt, tier_hist, regime_hist = [], [], [], [], []
    trade_seq = 0

    for i in range(start_idx, end_idx):
        sig_i = i - signal_delay_days
        if sig_i < 252:
            continue

        dt = dates[i]
        spy_close = float(spy_c_np[i])
        spy_prev_c = float(spy_prev_c_np[sig_i])
        spy_1d = float(spy_1d_np[sig_i])
        spy_sma50 = float(spy_sma50_np[sig_i])
        spy_sma200 = float(spy_sma200_np[sig_i])
        spy_10d_low = float(spy_10d_low_np[sig_i])
        vix_val = float(vix_np[sig_i])
        vix_spike = float(vix_spike_np[sig_i])
        gap_open_pct = float(spy_gap_np[sig_i])
        breadth = float(breadth_np[sig_i])

        black_swan = abs(spy_1d) > 3.0
        if enable_regime_gate:
            if spy_prev_c < spy_sma200 or vix_val > 30.0 or vix_spike > 20.0 or black_swan:
                regime_state = "risk_off"
            elif abs(spy_prev_c - spy_sma200) / max(spy_sma200, 1.0) <= 0.02 or vix_val >= 25.0:
                regime_state = "caution"
            else:
                regime_state = "risk_on"
        else:
            regime_state = "risk_on"

        gap_vetoed = enable_gap_veto and (gap_open_pct <= -DEFAULT_CONFIG["gap_down_threshold_pct"])

        if regime_state == "risk_off" or gap_vetoed:
            tier, size_mult, score_bump = "C", 0.0, 999.0
        elif enable_tiers and (regime_state == "caution" or spy_prev_c < spy_sma50 or breadth < DEFAULT_CONFIG["breadth_threshold_pct"]):
            tier, size_mult, score_bump = "B", DEFAULT_CONFIG["tier_b_size_multiplier"], DEFAULT_CONFIG["tier_b_score_bump"]
        else:
            tier, size_mult, score_bump = "A", 1.0, 0.0

        tier_hist.append(tier)
        regime_hist.append(regime_state)

        # ── Check Exits on Open Positions ────────────────────────────────────
        for j in list(open_positions.keys()):
            pos = open_positions[j]
            op = float(opens_np[i, j])
            hi = float(highs_np[i, j])
            lo = float(lows_np[i, j])
            cl = float(closes_np[i, j])
            if math.isnan(op) or math.isnan(hi) or math.isnan(lo) or math.isnan(cl):
                continue

            pos["holding_days"] += 1
            if hi > pos["highest_high"]:
                pos["highest_high"] = hi
            if lo < pos["lowest_low"]:
                pos["lowest_low"] = lo
            r_unit = max(pos["entry_px"] - pos["orig_stop"], 0.01)

            exit_reason = None
            exit_px = None

            if pos["planned_exit_days"] is not None:
                if pos["holding_days"] >= pos["planned_exit_days"]:
                    exit_reason = "fixed_exit"
                    exit_px = cl
            else:
                if lo <= pos["stop_px"]:
                    exit_reason = "trailing_stop" if pos["trail_active"] else "stop_loss"
                    exit_px = min(op, pos["stop_px"])
                    pos["stop_before_target"] = not pos["partial_taken"]

                if exit_reason is None and enable_partial_target and not pos["partial_taken"]:
                    tgt_15r = pos["entry_px"] + PARTIAL_EXIT_R_MULTIPLE * r_unit
                    if hi >= tgt_15r and pos["shares"] >= 2:
                        half_sh = pos["shares"] // 2
                        fill_p = max(op, tgt_15r) * (1.0 - slip)
                        comm = ibkr_commission(half_sh, fill_p)
                        cash += half_sh * fill_p - comm
                        pos["realised_partial_pnl"] += (fill_p - pos["entry_px"]) * half_sh - comm
                        pos["fees"] += comm
                        pos["shares"] -= half_sh
                        pos["partial_taken"] = True
                        be_px = round(pos["entry_px"] * (1.0 + COMMISSION_CUSHION_PCT), 4)
                        if be_px > pos["stop_px"]:
                            pos["stop_px"] = be_px

                if exit_reason is None and hi >= pos["entry_px"] + PROGRESSIVE_BREAKEVEN_R * r_unit:
                    be_px = round(pos["entry_px"] * (1.0 + COMMISSION_CUSHION_PCT), 4)
                    if be_px > pos["stop_px"]:
                        pos["stop_px"] = be_px

                if exit_reason is None and enable_trailing_stop:
                    trail = pos["highest_high"] - TRAIL_ATR_MULTIPLIER * pos["atr"]
                    if trail > pos["stop_px"]:
                        pos["stop_px"] = round(trail, 4)
                        pos["trail_active"] = True

                if exit_reason is None and enable_market_linked_exit:
                    if spy_prev_c < spy_sma50 or spy_prev_c < spy_10d_low:
                        tightened = cl - pos["atr"]
                        if tightened > pos["stop_px"]:
                            pos["stop_px"] = round(tightened, 4)

                sma20_val = float(sma_short_np[i, j])
                if exit_reason is None and enable_ma_exit and pos["holding_days"] >= 5 and not math.isnan(sma20_val) and cl < sma20_val:
                    exit_reason = "ma_trend_break"
                    exit_px = cl

                if exit_reason is None and enable_time_exit and pos["holding_days"] >= max_hold_days:
                    exit_reason = "time_exit"
                    exit_px = cl

            if exit_reason is not None and exit_px is not None:
                sell_px = exit_px * (1.0 - slip)
                comm = ibkr_commission(pos["shares"], sell_px)
                cash += pos["shares"] * sell_px - comm
                rem_pnl = (sell_px - pos["entry_px"]) * pos["shares"] - comm
                total_net_pnl = rem_pnl + pos["realised_partial_pnl"]
                total_fees = pos["fees"] + comm
                orig_risk = max((pos["entry_px"] - pos["orig_stop"]) * pos["orig_shares"], 1e-6)
                r_mult = total_net_pnl / orig_risk

                trade_seq += 1
                if fast_mode:
                    closed_trades.append({
                        "r_multiple": r_mult,
                        "net_pnl": total_net_pnl,
                        "holding_days": pos["holding_days"],
                    })
                else:
                    ret_pct = (total_net_pnl / (pos["entry_px"] * pos["orig_shares"])) * 100.0
                    mfe_r = (pos["highest_high"] - pos["entry_px"]) / r_unit
                    mae_r = (pos["lowest_low"] - pos["entry_px"]) / r_unit
                    spy_ret_hold = ((spy_close / pos["spy_entry"]) - 1.0) * 100.0
                    sub_json = json.dumps({k: round(float(sub_arrays[k][sig_i, j]), 3) for k in sub_arrays})
                    closed_trades.append({
                        "trade_id": trade_seq,
                        "ticker": universe[j],
                        "sector": sectors_list[j],
                        "entry_time": pos["entry_date"].strftime("%Y-%m-%d"),
                        "entry_price": round(pos["entry_px"], 4),
                        "exit_time": dt.strftime("%Y-%m-%d"),
                        "exit_price": round(sell_px, 4),
                        "shares": pos["orig_shares"],
                        "exit_reason": exit_reason,
                        "score": pos["score"],
                        "score_components": sub_json,
                        "ai_confidence": None,
                        "market_tier": pos["tier"],
                        "regime_state": pos["regime"],
                        "beta_at_entry": round(pos["beta"], 3),
                        "atr_at_entry": round(pos["atr"], 4),
                        "initial_stop": round(pos["orig_stop"], 4),
                        "r_multiple": round(r_mult, 4),
                        "return_pct": round(ret_pct, 4),
                        "net_pnl": round(total_net_pnl, 4),
                        "mfe_r": round(mfe_r, 4),
                        "mae_r": round(mae_r, 4),
                        "holding_days": pos["holding_days"],
                        "spy_return_over_hold": round(spy_ret_hold, 4),
                        "slippage_pct": slippage_pct,
                        "fees": round(total_fees, 4),
                        "stop_before_target": pos["stop_before_target"],
                        "gap_at_entry_pct": round(pos["gap_at_entry_pct"], 3),
                        "atr_pct_at_entry": round(pos["atr_pct"], 2),
                    })
                del open_positions[j]

        # ── Entries at bar i Open ────────────────────────────────────────────
        mtm_equity = cash
        for j, p in open_positions.items():
            op_j = float(opens_np[i, j])
            if not math.isnan(op_j):
                mtm_equity += p["shares"] * op_j

        if tier != "C" and size_mult > 0 and len(open_positions) < max_positions:
            mask = elig_base_np[sig_i] & np.isfinite(opens_np[i]) & (opens_np[i] > 0)
            if enable_sector_gate:
                mask = mask & sec_allowed_np[sig_i]
            if open_positions:
                for oj in open_positions:
                    mask[oj] = False

            cand_idx = np.flatnonzero(mask)
            if len(cand_idx) > 0:
                if collect_candidates and i + 10 < end_idx:
                    c5_arr = closes_np[i + 5, cand_idx]
                    c10_arr = closes_np[i + 10, cand_idx]
                    op_arr = opens_np[i, cand_idx]
                    sc_arr = score_mat[sig_i, cand_idx]
                    valid_f = np.isfinite(c5_arr) & np.isfinite(c10_arr)
                    for idx_k in np.flatnonzero(valid_f):
                        jj = int(cand_idx[idx_k])
                        rec = {
                            "date": dt.strftime("%Y-%m-%d"),
                            "ticker": universe[jj],
                            "score": float(sc_arr[idx_k]),
                            "ret_5d_pct": float((c5_arr[idx_k] / op_arr[idx_k] - 1.0) * 100.0),
                            "ret_10d_pct": float((c10_arr[idx_k] / op_arr[idx_k] - 1.0) * 100.0),
                        }
                        for k in sub_arrays:
                            rec[f"comp_{k}"] = float(sub_arrays[k][sig_i, jj])
                        candidate_records.append(rec)

                if rng_entry is not None:
                    ordered = rng_entry.permutation(cand_idx)
                else:
                    eff_thresh = score_threshold + score_bump
                    sc_sub = score_mat[sig_i, cand_idx]
                    keep = cand_idx[sc_sub >= eff_thresh]
                    if len(keep) > 0:
                        rank_arr = resid_np[sig_i, keep] if use_residual_momentum else score_mat[sig_i, keep]
                        rank_arr = np.nan_to_num(rank_arr, nan=-999.0)
                        ordered = keep[np.argsort(-rank_arr)]
                    else:
                        ordered = np.empty(0, dtype=int)

                slots = max_positions - len(open_positions)
                for j in ordered[:slots]:
                    j = int(j)
                    op_t = float(opens_np[i, j])
                    pc = float(prev_close_np[sig_i, j])
                    buy_px = op_t * (1.0 + slip)
                    atr = float(atr_np[sig_i, j])
                    adx = float(adx_np[sig_i, j])
                    mult = INITIAL_STOP_ATR_MULTIPLIER_STRONG if (adx > 25 and atr_stop_mult == INITIAL_STOP_ATR_MULTIPLIER_DEFAULT) else atr_stop_mult
                    orig_stop = round(max(buy_px - atr * mult, buy_px * 0.85), 4)
                    risk_per_sh = max(0.05, buy_px - orig_stop)
                    beta = float(beta_np[sig_i, j])
                    beta_scalar = float(np.clip(1.0 / max(beta, 1.0), 0.5, 1.0)) if enable_beta_sizing else 1.0

                    dollar_risk = mtm_equity * (risk_per_trade_pct / 100.0) * size_mult * beta_scalar
                    raw_sh = int(dollar_risk // risk_per_sh)
                    max_sh = int(min(cash, mtm_equity * 0.25) // buy_px)
                    shares = min(raw_sh, max_sh)
                    while shares > 0 and (shares * buy_px + ibkr_commission(shares, buy_px)) > cash:
                        shares -= 1
                    if shares <= 0:
                        continue

                    comm = ibkr_commission(shares, buy_px)
                    cash -= shares * buy_px + comm
                    planned_exit = fixed_exit_days
                    if rng_exit is not None and random_exit_lengths:
                        planned_exit = int(rng_exit.choice(random_exit_lengths))

                    open_positions[j] = {
                        "entry_px": buy_px,
                        "orig_stop": orig_stop,
                        "stop_px": orig_stop,
                        "orig_shares": shares,
                        "shares": shares,
                        "entry_date": dt,
                        "atr": atr,
                        "atr_pct": float(atr_pct_np[sig_i, j]),
                        "beta": beta,
                        "tier": tier,
                        "regime": regime_state,
                        "score": float(score_mat[sig_i, j]),
                        "spy_entry": spy_close,
                        "highest_high": float(highs_np[i, j]),
                        "lowest_low": float(lows_np[i, j]),
                        "holding_days": 0,
                        "realised_partial_pnl": 0.0,
                        "fees": comm,
                        "partial_taken": False,
                        "trail_active": False,
                        "stop_before_target": False,
                        "gap_at_entry_pct": ((op_t - pc) / pc) * 100.0,
                        "planned_exit_days": planned_exit,
                    }

        eod_val = cash
        for j, p in open_positions.items():
            cl_j = float(closes_np[i, j])
            if not math.isnan(cl_j):
                eod_val += p["shares"] * cl_j
        eq_vals.append(eod_val)
        eq_dates.append(dt)
        in_mkt.append(len(open_positions) > 0)

    return {
        "equity": pd.Series(eq_vals, index=pd.DatetimeIndex(eq_dates)),
        "in_market": pd.Series(in_mkt, index=pd.DatetimeIndex(eq_dates)),
        "tiers": pd.Series(tier_hist, index=pd.DatetimeIndex(eq_dates)),
        "regimes": pd.Series(regime_hist, index=pd.DatetimeIndex(eq_dates)),
        "trades_df": pd.DataFrame(closed_trades),
        "candidates_df": pd.DataFrame(candidate_records),
    }
