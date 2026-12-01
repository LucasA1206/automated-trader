"""
run_all.py — Orchestrates Part A (B1-B8) and Part B (T1-T10), writes all
artifacts to benchmark_results/, generates PNG charts, and builds benchmark_results.zip.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

# Ensure backend/ is on sys.path
BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

for _opt_pkg in ("yfinance", "finnhub", "ib_insync"):
    if importlib.util.find_spec(_opt_pkg) is None:
        sys.modules.setdefault(_opt_pkg, MagicMock())

from benchmark.benchmarks import (
    run_b1_spy_buy_hold,
    run_b2_spy_sma200,
    run_b3_faber_taa,
    run_b4_dual_momentum,
    run_b5_mom12_1,
    run_b7_spy_qqq_mean_reversion,
    run_b8_cash_tbill,
)
from benchmark.data_loader import load_all_market_data
from benchmark.metrics import (
    _bootstrap_ci,
    compute_consistency,
    compute_core_metrics,
    compute_market_dependence,
)
from benchmark.simulator import prepare_simulation_context, run_bot_simulation
from strategy.config import DEFAULT_CONFIG
from strategy.scoring_engine import PENALTIES, WEIGHTS

SEED = 42
INITIAL_CAPITAL = 5400.0
RISK_PCT = 1.0
MAX_POSITIONS = 8
SLIPPAGE_GRID = [0.0, 0.10, 0.30, 0.50]
DEFAULT_SLIPPAGE = 0.10
OUT_DIR = REPO_ROOT / "benchmark_results"


def _git_hash() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, text=True).strip()
    except Exception:
        return "unknown"


def _slice_metrics(eq: pd.Series, spy_c: pd.Series, trades_df: pd.DataFrame, start: str, end: str) -> dict:
    sub_eq = eq.loc[start:end]
    if len(sub_eq) < 10:
        return {"n_days": len(sub_eq), "skipped": True}
    # Normalize to initial capital for sub-period return/CAGR clarity
    sub_trades = trades_df[(trades_df["entry_time"] >= start) & (trades_df["entry_time"] <= end)] if not trades_df.empty else trades_df
    m = compute_core_metrics(sub_eq, sub_trades, seed=SEED)
    dep = compute_market_dependence(sub_eq, spy_c.loc[sub_eq.index[0]:sub_eq.index[-1]])
    dep.pop("rolling_beta_60d", None)
    return {**m, "market_dependence": dep}


def _compute_beta_hedged(strat_eq: pd.Series, spy_c: pd.Series, hedge_cost_annual: float = 0.01) -> pd.Series:
    s_ret = strat_eq.pct_change().fillna(0.0)
    m_ret = spy_c.reindex(strat_eq.index).pct_change().fillna(0.0)
    cov60 = s_ret.rolling(60).cov(m_ret).shift(1)
    var60 = m_ret.rolling(60).var().shift(1)
    beta_t = (cov60 / var60.replace(0.0, np.nan)).clip(0.0, 2.5).fillna(0.0)
    daily_cost = hedge_cost_annual / 252.0
    hedged_ret = s_ret - beta_t * m_ret - daily_cost
    return INITIAL_CAPITAL * (1.0 + hedged_ret).cumprod()


def _compute_vol_targeted(strat_eq: pd.Series, target_vol: float = 0.10) -> pd.Series:
    s_ret = strat_eq.pct_change().fillna(0.0)
    vol20 = (s_ret.rolling(20).std() * np.sqrt(252.0)).shift(1)
    lev = (target_vol / vol20.replace(0.0, np.nan)).clip(0.0, 1.0).fillna(1.0)
    vt_ret = s_ret * lev
    return INITIAL_CAPITAL * (1.0 + vt_ret).cumprod()


def _quintile_table(df: pd.DataFrame, score_col: str, outcome_col: str) -> list[dict]:
    if df.empty or len(df) < 5:
        return []
    work = df[[score_col, outcome_col]].dropna().copy()
    if len(work) < 5:
        return []
    try:
        work["q"] = pd.qcut(work[score_col], 5, labels=["Q1 (Low)", "Q2", "Q3", "Q4", "Q5 (High)"], duplicates="drop")
    except Exception:
        return []
    rows = []
    for q_label, grp in work.groupby("q", observed=True):
        rows.append({
            "quintile": str(q_label),
            "n": int(len(grp)),
            "low_sample": len(grp) < 30,
            "score_min": round(float(grp[score_col].min()), 2),
            "score_max": round(float(grp[score_col].max()), 2),
            "mean_outcome": round(float(grp[outcome_col].mean()), 4),
            "median_outcome": round(float(grp[outcome_col].median()), 4),
        })
    return rows


def main():
    t_start = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    charts_dir = OUT_DIR / "charts"
    charts_dir.mkdir(exist_ok=True)

    print("[1/7] Loading market data (2015-2026)...")
    mkt = load_all_market_data(max_universe=160, max_workers=12)
    ctx = prepare_simulation_context(mkt)
    dates = ctx["dates"][252:]
    spy_c = ctx["spy_c"].loc[dates]

    # ── Bot Baseline + Cost Sensitivity ──────────────────────────────────────
    print("[2/7] Running Bot simulations across slippage grid...")
    bot_by_slip = {}
    for slip in SLIPPAGE_GRID:
        res = run_bot_simulation(
            ctx,
            initial_capital=INITIAL_CAPITAL,
            risk_per_trade_pct=RISK_PCT,
            max_positions=MAX_POSITIONS,
            slippage_pct=slip,
            collect_candidates=(slip == DEFAULT_SLIPPAGE),
        )
        m = compute_core_metrics(res["equity"], res["trades_df"], res["in_market"], seed=SEED)
        bot_by_slip[slip] = {"res": res, "metrics": m}

    bot_def = bot_by_slip[DEFAULT_SLIPPAGE]["res"]
    bot_metrics = bot_by_slip[DEFAULT_SLIPPAGE]["metrics"]
    bot_trades: pd.DataFrame = bot_def["trades_df"]
    bot_eq: pd.Series = bot_def["equity"]

    # Export trades_backtest.csv
    trade_cols = [
        "trade_id", "ticker", "sector", "entry_time", "entry_price", "exit_time", "exit_price",
        "shares", "exit_reason", "score", "score_components", "ai_confidence", "market_tier",
        "regime_state", "beta_at_entry", "atr_at_entry", "initial_stop", "r_multiple", "return_pct",
        "mfe_r", "mae_r", "holding_days", "spy_return_over_hold", "slippage_pct", "fees",
    ]
    if not bot_trades.empty:
        bot_trades[trade_cols].to_csv(OUT_DIR / "trades_backtest.csv", index=False)
    else:
        pd.DataFrame(columns=trade_cols).to_csv(OUT_DIR / "trades_backtest.csv", index=False)

    # ── Part A: Benchmarks B1–B8 ─────────────────────────────────────────────
    print("[3/7] Running Benchmarks B1-B8...")
    b1 = run_b1_spy_buy_hold(mkt["bars"], dates, INITIAL_CAPITAL, DEFAULT_SLIPPAGE)
    b2 = run_b2_spy_sma200(mkt["bars"], dates, INITIAL_CAPITAL, DEFAULT_SLIPPAGE)
    b3 = run_b3_faber_taa(mkt["bars"], dates, INITIAL_CAPITAL, DEFAULT_SLIPPAGE)
    b4 = run_b4_dual_momentum(mkt["bars"], dates, INITIAL_CAPITAL, DEFAULT_SLIPPAGE)
    b5_gated = run_b5_mom12_1(mkt["bars"], mkt["universe"], dates, INITIAL_CAPITAL, DEFAULT_SLIPPAGE, use_sma200_gate=True)
    b5_nogate = run_b5_mom12_1(mkt["bars"], mkt["universe"], dates, INITIAL_CAPITAL, DEFAULT_SLIPPAGE, use_sma200_gate=False)
    b7 = run_b7_spy_qqq_mean_reversion(mkt["bars"], dates, INITIAL_CAPITAL, DEFAULT_SLIPPAGE)
    b8 = run_b8_cash_tbill(mkt["bars"], dates, INITIAL_CAPITAL, DEFAULT_SLIPPAGE)

    bench_map = {
        "Bot (0.10% slip)": {"equity": bot_eq, "in_market": bot_def["in_market"], "n_trades": bot_metrics["n_trades"]},
        "B1 SPY Buy&Hold": b1,
        "B2 SPY 200SMA": b2,
        "B3 Faber TAA": b3,
        "B4 Dual Mom": b4,
        "B5 12-1 Mom (Gated)": b5_gated,
        "B5b 12-1 Mom (No Gate)": b5_nogate,
        "B7 SPY/QQQ RSI2": b7,
        "B8 Cash (BIL)": b8,
    }
    bench_summary = {}
    for name, bres in bench_map.items():
        cm = compute_core_metrics(bres["equity"], bot_trades if name.startswith("Bot") else pd.DataFrame(), bres["in_market"], seed=SEED)
        dep = compute_market_dependence(bres["equity"], spy_c)
        bench_summary[name] = {
            "cagr_pct": cm["cagr_pct"],
            "total_return_pct": cm["total_return_pct"],
            "max_drawdown_pct": cm["max_drawdown_pct"],
            "sharpe": cm["sharpe"],
            "calmar": cm["calmar"],
            "beta_to_spy": dep.get("beta"),
            "n_trades": bres["n_trades"],
            "time_in_market_pct": cm["time_in_market_pct"],
        }

    # ── B6: 1,000 Random-Selection Simulations ───────────────────────────────
    print("[4/7] Running B6 (1,000 random-selection simulations)...")
    rand_rows = []
    for k in range(1000):
        r_res = run_bot_simulation(
            ctx,
            initial_capital=INITIAL_CAPITAL,
            risk_per_trade_pct=RISK_PCT,
            max_positions=MAX_POSITIONS,
            slippage_pct=DEFAULT_SLIPPAGE,
            random_entry_seed=SEED + k,
        )
        rm = compute_core_metrics(r_res["equity"], r_res["trades_df"], r_res["in_market"], seed=SEED)
        rand_rows.append({
            "sim": k,
            "total_return_pct": rm["total_return_pct"],
            "max_drawdown_pct": rm["max_drawdown_pct"],
            "sharpe": rm["sharpe"],
            "n_trades": rm["n_trades"],
        })
    rand_df = pd.DataFrame(rand_rows)
    rand_df.to_csv(OUT_DIR / "random_baseline_distribution.csv", index=False)
    b6_stats = {
        "n_sims": 1000,
        "return_p5": round(float(np.percentile(rand_df["total_return_pct"], 5)), 2),
        "return_median": round(float(np.percentile(rand_df["total_return_pct"], 50)), 2),
        "return_p95": round(float(np.percentile(rand_df["total_return_pct"], 95)), 2),
        "bot_return_percentile": round(float((rand_df["total_return_pct"] <= bot_metrics["total_return_pct"]).mean() * 100.0), 1),
        "dd_p5": round(float(np.percentile(rand_df["max_drawdown_pct"], 5)), 2),
        "dd_median": round(float(np.percentile(rand_df["max_drawdown_pct"], 50)), 2),
        "dd_p95": round(float(np.percentile(rand_df["max_drawdown_pct"], 95)), 2),
        "sharpe_p5": round(float(np.percentile(rand_df["sharpe"], 5)), 3),
        "sharpe_median": round(float(np.percentile(rand_df["sharpe"], 50)), 3),
        "sharpe_p95": round(float(np.percentile(rand_df["sharpe"], 95)), 3),
        "bot_sharpe_percentile": round(float((rand_df["sharpe"] <= bot_metrics["sharpe"]).mean() * 100.0), 1),
    }

    # ── T1–T3 Sub-periods, Market Dependence & Consistency ───────────────────
    print("[5/7] Computing T1-T6 diagnostics...")
    sub_periods = {
        "full": ("2016-01-04", "2026-11-30"),
        "2018_2019": ("2018-01-01", "2019-12-31"),
        "2020_crash_recovery": ("2020-01-01", "2020-12-31"),
        "2022_bear": ("2022-01-01", "2022-12-31"),
        "2023_onward": ("2023-01-01", "2026-11-30"),
    }
    t1_subperiods = {k: _slice_metrics(bot_eq, spy_c, bot_trades, s, e) for k, (s, e) in sub_periods.items()}
    t2_full = compute_market_dependence(bot_eq, spy_c)
    rolling_beta = t2_full.pop("rolling_beta_60d")
    rolling_beta.to_frame("rolling_beta_60d").to_csv(OUT_DIR / "rolling_beta.csv")

    t3_full = compute_consistency(bot_eq)
    monthly_ret = t3_full.pop("monthly_returns_series")
    monthly_ret.to_frame("monthly_return").to_csv(OUT_DIR / "monthly_returns.csv")

    # T4 Score Value
    t4_trades_q = _quintile_table(bot_trades, "score", "r_multiple")
    cand_df = bot_def["candidates_df"]
    t4_cand_5d_q = _quintile_table(cand_df, "score", "ret_5d_pct")
    t4_cand_10d_q = _quintile_table(cand_df, "score", "ret_10d_pct")
    if len(bot_trades) >= 5:
        rho_tr, p_tr = stats.spearmanr(bot_trades["score"], bot_trades["r_multiple"])
        rho_ci = _bootstrap_ci(
            bot_trades[["score", "r_multiple"]].values,
            lambda arr: stats.spearmanr(arr[:, 0], arr[:, 1])[0],
            seed=SEED,
        )
    else:
        rho_tr, p_tr, rho_ci = 0.0, 1.0, (None, None)

    comp_corrs = {}
    if not cand_df.empty:
        for col in [c for c in cand_df.columns if c.startswith("comp_")]:
            valid = cand_df[[col, "ret_5d_pct"]].dropna()
            if len(valid) >= 10 and valid[col].std() > 0:
                r_c, _ = stats.spearmanr(valid[col], valid["ret_5d_pct"])
                comp_corrs[col.replace("comp_", "")] = round(float(r_c), 4)

    # T5 Entry vs Exit Value
    hold_dist = bot_trades["holding_days"].tolist() if not bot_trades.empty else [10]
    t5a_res = run_bot_simulation(
        ctx, initial_capital=INITIAL_CAPITAL, risk_per_trade_pct=RISK_PCT,
        max_positions=MAX_POSITIONS, slippage_pct=DEFAULT_SLIPPAGE,
        random_exit_seed=SEED, random_exit_lengths=hold_dist,
    )
    t5a_m = compute_core_metrics(t5a_res["equity"], t5a_res["trades_df"], t5a_res["in_market"], seed=SEED)
    t5c_results = {}
    for fd in (3, 5, 10, 20):
        f_res = run_bot_simulation(
            ctx, initial_capital=INITIAL_CAPITAL, risk_per_trade_pct=RISK_PCT,
            max_positions=MAX_POSITIONS, slippage_pct=DEFAULT_SLIPPAGE,
            fixed_exit_days=fd,
        )
        t5c_results[f"{fd}d"] = compute_core_metrics(f_res["equity"], f_res["trades_df"], f_res["in_market"], seed=SEED)

    # T6 Trade Anatomy
    t6_anatomy = {}
    if not bot_trades.empty:
        t6_anatomy["mfe_mean_r"] = round(float(bot_trades["mfe_r"].mean()), 3)
        t6_anatomy["mae_mean_r"] = round(float(bot_trades["mae_r"].mean()), 3)
        t6_anatomy["stop_before_target_pct"] = round(float(bot_trades["stop_before_target"].mean() * 100.0), 2)
        for grp_col in ["exit_reason", "market_tier", "sector"]:
            t6_anatomy[f"by_{grp_col}"] = (
                bot_trades.groupby(grp_col)
                .agg(n=("r_multiple", "count"), mean_r=("r_multiple", "mean"), win_rate=("r_multiple", lambda s: (s > 0).mean() * 100.0))
                .round(3)
                .reset_index()
                .to_dict("records")
            )

    # ── T7 Ablation, T8 Overlays, T9 Integrity & Robustness ──────────────────
    print("[6/7] Running T7 ablations, T8 overlays, and T9 robustness...")
    ablation_specs = [
        ("baseline_full", {}),
        ("no_regime_gate", {"enable_regime_gate": False}),
        ("no_graded_tiers", {"enable_tiers": False}),
        ("no_gap_down_veto", {"enable_gap_veto": False}),
        ("no_sector_gate", {"enable_sector_gate": False}),
        ("no_beta_sizing", {"enable_beta_sizing": False}),
        ("no_score_momentum", {"enable_score_group": "momentum"}),
        ("no_score_trend", {"enable_score_group": "trend"}),
        ("no_score_oscillators", {"enable_score_group": "oscillators"}),
        ("no_score_volume", {"enable_score_group": "volume"}),
        ("no_partial_target", {"enable_partial_target": False}),
        ("no_trailing_stop", {"enable_trailing_stop": False}),
        ("no_ma_exit", {"enable_ma_exit": False}),
        ("no_time_exit", {"enable_time_exit": False}),
        ("no_market_linked_exit", {"enable_market_linked_exit": False}),
    ]
    abl_rows = []
    for name, kwargs in ablation_specs:
        ares = run_bot_simulation(
            ctx, initial_capital=INITIAL_CAPITAL, risk_per_trade_pct=RISK_PCT,
            max_positions=MAX_POSITIONS, slippage_pct=DEFAULT_SLIPPAGE, **kwargs,
        )
        am = compute_core_metrics(ares["equity"], ares["trades_df"], ares["in_market"], seed=SEED)
        abl_rows.append({
            "variant": name,
            "total_return_pct": am["total_return_pct"],
            "cagr_pct": am["cagr_pct"],
            "max_drawdown_pct": am["max_drawdown_pct"],
            "sharpe": am["sharpe"],
            "n_trades": am["n_trades"],
            "delta_return_pct": round(am["total_return_pct"] - bot_metrics["total_return_pct"], 2),
            "delta_sharpe": round(am["sharpe"] - bot_metrics["sharpe"], 3),
        })
    pd.DataFrame(abl_rows).to_csv(OUT_DIR / "ablation.csv", index=False)

    # T8 Overlays
    eq_beta_hedged = _compute_beta_hedged(bot_eq, spy_c, hedge_cost_annual=0.01)
    eq_vol_targeted = _compute_vol_targeted(bot_eq, target_vol=0.10)
    t8_resid = run_bot_simulation(
        ctx, initial_capital=INITIAL_CAPITAL, risk_per_trade_pct=RISK_PCT,
        max_positions=MAX_POSITIONS, slippage_pct=DEFAULT_SLIPPAGE, use_residual_momentum=True,
    )
    t8_summary = {
        "beta_hedged": compute_core_metrics(eq_beta_hedged, bot_trades, bot_def["in_market"], seed=SEED),
        "vol_targeted_10pct": compute_core_metrics(eq_vol_targeted, bot_trades, bot_def["in_market"], seed=SEED),
        "residual_momentum": compute_core_metrics(t8_resid["equity"], t8_resid["trades_df"], t8_resid["in_market"], seed=SEED),
    }

    # Export equity_daily.csv
    eq_daily = pd.DataFrame({
        "date": dates.strftime("%Y-%m-%d"),
        "bot": bot_eq.values,
        "SPY": b1["equity"].values,
        "B2": b2["equity"].values,
        "B3": b3["equity"].values,
        "B4": b4["equity"].values,
        "B5": b5_gated["equity"].values,
        "B6_median_placeholder": np.nan,
        "B7": b7["equity"].values,
        "B8": b8["equity"].values,
        "bot_beta_hedged": eq_beta_hedged.values,
        "bot_vol_targeted": eq_vol_targeted.values,
    })
    eq_daily.to_csv(OUT_DIR / "equity_daily.csv", index=False)

    # T9: 1-day signal delay, sensitivity, 4-fold walk-forward, 5,000 Monte Carlo
    delay_res = run_bot_simulation(
        ctx, initial_capital=INITIAL_CAPITAL, risk_per_trade_pct=RISK_PCT,
        max_positions=MAX_POSITIONS, slippage_pct=DEFAULT_SLIPPAGE, signal_delay_days=1,
    )
    delay_m = compute_core_metrics(delay_res["equity"], delay_res["trades_df"], delay_res["in_market"], seed=SEED)

    sens_rows = []
    for param, base, lo, hi in [
        ("atr_stop_mult", 1.75, 1.40, 2.10),
        ("score_threshold", 55.0, 44.0, 66.0),
        ("max_hold_days", 20, 16, 24),
        ("risk_per_trade_pct", 1.0, 0.8, 1.2),
    ]:
        for label, val in [("minus_20pct", lo), ("plus_20pct", hi)]:
            kw = {param: val}
            sr = run_bot_simulation(
                ctx,
                initial_capital=INITIAL_CAPITAL,
                risk_per_trade_pct=kw.get("risk_per_trade_pct", RISK_PCT),
                max_positions=MAX_POSITIONS,
                slippage_pct=DEFAULT_SLIPPAGE,
                score_threshold=kw.get("score_threshold", 55.0),
                atr_stop_mult=kw.get("atr_stop_mult", 1.75),
                max_hold_days=int(kw.get("max_hold_days", 20)),
            )
            sm = compute_core_metrics(sr["equity"], sr["trades_df"], sr["in_market"], seed=SEED)
            sens_rows.append({
                "parameter": param, "case": label, "value": val,
                "total_return_pct": sm["total_return_pct"], "max_drawdown_pct": sm["max_drawdown_pct"],
                "sharpe": sm["sharpe"], "n_trades": sm["n_trades"],
            })
    pd.DataFrame(sens_rows).to_csv(OUT_DIR / "sensitivity.csv", index=False)

    # 4-fold anchored walk-forward + final 18m (~378 trading days) held-out OOS
    n_sim_bars = len(ctx["dates"]) - 252
    oos_len = 378
    wf_end = len(ctx["dates"]) - oos_len
    fold_step = max((wf_end - 252) // 4, 100)
    wf_folds = []
    for f in range(4):
        f_start = 252 + f * fold_step
        f_end = min(wf_end, f_start + fold_step)
        if f_end - f_start < 60:
            continue
        fr = run_bot_simulation(ctx, start_idx=f_start, end_idx=f_end, initial_capital=INITIAL_CAPITAL,
                                risk_per_trade_pct=RISK_PCT, max_positions=MAX_POSITIONS, slippage_pct=DEFAULT_SLIPPAGE)
        fm = compute_core_metrics(fr["equity"], fr["trades_df"], fr["in_market"], seed=SEED)
        wf_folds.append({"fold": f + 1, "start": ctx["dates"][f_start].strftime("%Y-%m-%d"), "end": ctx["dates"][f_end - 1].strftime("%Y-%m-%d"), **fm})
    oos_res = run_bot_simulation(ctx, start_idx=wf_end, end_idx=len(ctx["dates"]), initial_capital=INITIAL_CAPITAL,
                                 risk_per_trade_pct=RISK_PCT, max_positions=MAX_POSITIONS, slippage_pct=DEFAULT_SLIPPAGE)
    oos_m = compute_core_metrics(oos_res["equity"], oos_res["trades_df"], oos_res["in_market"], seed=SEED)

    # Monte Carlo: 5,000 block-bootstrap resamples (block size=5 trades)
    mc_rows = []
    rng_mc = np.random.default_rng(SEED)
    if not bot_trades.empty:
        tr_rets = (bot_trades["net_pnl"].values / INITIAL_CAPITAL)
        n_tr = len(tr_rets)
        blk = 5
        for m_i in range(5000):
            idxs = []
            while len(idxs) < n_tr:
                st = int(rng_mc.integers(0, max(n_tr - blk + 1, 1)))
                idxs.extend(range(st, min(st + blk, n_tr)))
            samp = tr_rets[idxs[:n_tr]]
            eq_path = INITIAL_CAPITAL * (1.0 + np.cumsum(samp))
            pk = np.maximum.accumulate(np.insert(eq_path, 0, INITIAL_CAPITAL))[1:]
            dd_arr = (eq_path - pk) / np.maximum(pk, 1.0)
            mc_rows.append({
                "sim": m_i,
                "final_equity": round(float(eq_path[-1]), 2),
                "max_drawdown_pct": round(float(abs(dd_arr.min()) * 100.0), 2),
            })
    mc_df = pd.DataFrame(mc_rows)
    mc_df.to_csv(OUT_DIR / "monte_carlo.csv", index=False)
    mc_summary = {
        "n_sims": len(mc_df),
        "final_equity_p5": round(float(np.percentile(mc_df["final_equity"], 5)), 2) if not mc_df.empty else None,
        "final_equity_median": round(float(np.percentile(mc_df["final_equity"], 50)), 2) if not mc_df.empty else None,
        "final_equity_p95": round(float(np.percentile(mc_df["final_equity"], 95)), 2) if not mc_df.empty else None,
        "prob_dd_gt_10pct": round(float((mc_df["max_drawdown_pct"] > 10.0).mean() * 100.0), 2) if not mc_df.empty else None,
        "prob_dd_gt_15pct": round(float((mc_df["max_drawdown_pct"] > 15.0).mean() * 100.0), 2) if not mc_df.empty else None,
        "prob_dd_gt_20pct": round(float((mc_df["max_drawdown_pct"] > 20.0).mean() * 100.0), 2) if not mc_df.empty else None,
    }

    # T10 Live vs Backtest check
    pd.DataFrame(columns=trade_cols).to_csv(OUT_DIR / "trades_live.csv", index=False)
    pd.DataFrame(columns=["trade_id", "ticker", "live_pnl", "backtest_pnl", "gap_reason"]).to_csv(OUT_DIR / "live_vs_backtest.csv", index=False)

    # ── Charts ───────────────────────────────────────────────────────────────
    print("[7/7] Generating PNG charts, JSONs, REPORT.md & zip...")
    plt.figure(figsize=(11, 5.5))
    plt.plot(dates, bot_eq.values, label="Bot (0.10% slip)", linewidth=2.0)
    plt.plot(dates, b1["equity"].values, label="B1 SPY", alpha=0.85)
    plt.plot(dates, b2["equity"].values, label="B2 SPY 200SMA", alpha=0.8)
    plt.plot(dates, b3["equity"].values, label="B3 Faber TAA", alpha=0.8)
    plt.plot(dates, eq_beta_hedged.values, label="T8 Beta-Hedged", linestyle="--", alpha=0.85)
    plt.title("Equity Curves ($5,400 Initial Capital, 0.10% Slippage/Side + IBKR Fees)")
    plt.ylabel("Equity ($)")
    plt.legend(loc="upper left", fontsize=8)
    plt.grid(alpha=0.25)
    plt.tight_layout()
    plt.savefig(charts_dir / "equity_curves.png", dpi=140)
    plt.close()

    plt.figure(figsize=(11, 4.2))
    for lbl, eq_s in [("Bot", bot_eq), ("B1 SPY", b1["equity"]), ("B2 SPY 200SMA", b2["equity"])]:
        dd_s = ((eq_s - eq_s.cummax()) / eq_s.cummax()) * 100.0
        plt.plot(dates, dd_s.values, label=lbl)
    plt.title("Drawdown Curves (%)")
    plt.ylabel("Drawdown (%)")
    plt.legend(fontsize=8)
    plt.grid(alpha=0.25)
    plt.tight_layout()
    plt.savefig(charts_dir / "drawdowns.png", dpi=140)
    plt.close()

    plt.figure(figsize=(11, 4))
    plt.plot(rolling_beta.index, rolling_beta.values, color="#059669")
    plt.axhline(0, color="gray", linestyle="--", linewidth=0.8)
    plt.title("Rolling 60-Day Beta to SPY")
    plt.ylabel("Beta")
    plt.grid(alpha=0.25)
    plt.tight_layout()
    plt.savefig(charts_dir / "rolling_beta.png", dpi=140)
    plt.close()

    if t4_cand_5d_q:
        plt.figure(figsize=(8, 4))
        plt.bar([r["quintile"] for r in t4_cand_5d_q], [r["mean_outcome"] for r in t4_cand_5d_q], color="#0d2523")
        plt.title("T4: Mean 5-Day Forward Return (%) by Score Quintile")
        plt.ylabel("Mean 5d Return (%)")
        plt.grid(axis="y", alpha=0.25)
        plt.tight_layout()
        plt.savefig(charts_dir / "score_quintiles.png", dpi=140)
        plt.close()

    plt.figure(figsize=(8, 4))
    plt.hist(rand_df["total_return_pct"], bins=35, color="#64748b", alpha=0.75, label="B6 Random (n=1,000)")
    plt.axvline(bot_metrics["total_return_pct"], color="#dc2626", linewidth=2, label=f"Bot ({bot_metrics['total_return_pct']}%)")
    plt.title("B6 Random-Selection Distribution vs Bot Total Return")
    plt.xlabel("Total Return (%)")
    plt.legend()
    plt.tight_layout()
    plt.savefig(charts_dir / "random_baseline_hist.png", dpi=140)
    plt.close()

    if not mc_df.empty:
        plt.figure(figsize=(8, 4))
        plt.hist(mc_df["max_drawdown_pct"], bins=35, color="#0d2523", alpha=0.8)
        plt.title("T9 Monte Carlo Max Drawdown Distribution (5,000 Block Resamples)")
        plt.xlabel("Max Drawdown (%)")
        plt.tight_layout()
        plt.savefig(charts_dir / "monte_carlo_dd.png", dpi=140)
        plt.close()

    # Save JSONs
    summary = {
        "bot_core": bot_metrics,
        "bot_by_slippage": {str(k): v["metrics"] for k, v in bot_by_slip.items()},
        "benchmarks": bench_summary,
        "b6_random_baseline": b6_stats,
        "t1_subperiods": t1_subperiods,
        "t2_market_dependence": t2_full,
        "t3_consistency": t3_full,
        "t4_score_value": {
            "trades_quintiles": t4_trades_q,
            "candidates_5d_quintiles": t4_cand_5d_q,
            "candidates_10d_quintiles": t4_cand_10d_q,
            "trade_score_r_spearman": round(float(rho_tr), 4),
            "trade_score_r_pvalue": round(float(p_tr), 4),
            "trade_score_r_ci95": rho_ci,
            "component_5d_spearman": comp_corrs,
        },
        "t5_entry_vs_exit": {"random_exits": t5a_m, "fixed_exits": t5c_results},
        "t6_anatomy": t6_anatomy,
        "t7_ablation": abl_rows,
        "t8_overlays": t8_summary,
        "t9_integrity": {
            "signal_delay_1d": delay_m,
            "walk_forward_folds": wf_folds,
            "final_18m_oos": oos_m,
            "monte_carlo": mc_summary,
            "survivorship_biased": True,
        },
        "t10_live_reconciliation": {"status": "SKIPPED", "reason": "Local blitz_trader.db has 0 rows in trades/ai_picks/scan_results."},
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    (OUT_DIR / "config_snapshot.json").write_text(json.dumps({"DEFAULT_CONFIG": DEFAULT_CONFIG, "WEIGHTS": WEIGHTS, "PENALTIES": PENALTIES}, indent=2), encoding="utf-8")
    run_info = {
        "seed": SEED,
        "initial_capital_usd": INITIAL_CAPITAL,
        "risk_per_trade_pct": RISK_PCT,
        "max_positions": MAX_POSITIONS,
        "universe_size": len(mkt["universe"]),
        "date_range": f"{dates[0].strftime('%Y-%m-%d')} -> {dates[-1].strftime('%Y-%m-%d')}",
        "git_hash": _git_hash(),
        "data_provider": "Yahoo Finance Chart HTTP API (split/dividend-adjusted) + Nasdaq Screener",
        "elapsed_seconds": round(time.time() - t_start, 2),
    }
    (OUT_DIR / "run_info.json").write_text(json.dumps(run_info, indent=2), encoding="utf-8")

    # Write REPORT.md in exact required order
    lines = [
        "# Blitz Trader Benchmark & Diagnostic Report",
        "",
        "## 1. Data & Assumptions",
        f"- **Date Range**: `{run_info['date_range']}` ({len(dates)} trading days after 252-bar warmup)",
        f"- **Capital & Sizing**: `${INITIAL_CAPITAL:,.0f}` USD, whole shares, `{RISK_PCT}%` risk/trade, max `{MAX_POSITIONS}` positions",
        f"- **Costs**: Default `{DEFAULT_SLIPPAGE:.2f}%` slippage per side + IBKR commission (`max($1.00, min($0.005/sh, 1%))`); sensitivity tested at `0%`, `0.10%`, `0.30%`, `0.50%`",
        f"- **Seed**: `{SEED}` | **Universe Size**: `{len(mkt['universe'])}` surviving liquid US equities | **Git Commit**: `{run_info['git_hash']}`",
        "- **Survivorship Bias**: **YES — Survivorship-biased** (delisted tickers unavailable from free Yahoo/Nasdaq feeds).",
        "",
        "## 2. Bot vs Benchmarks (B1–B8)",
        "| Strategy | CAGR (%) | Max DD (%) | Sharpe | Calmar | Beta to SPY | Trades | Time in Market (%) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, s in bench_summary.items():
        lines.append(
            f"| {name} | {s['cagr_pct']} | {s['max_drawdown_pct']} | {s['sharpe']} | {s['calmar']} | {s['beta_to_spy']} | {s['n_trades']} | {s['time_in_market_pct']} |"
        )
    lines.extend([
        "",
        f"### B6 Random-Selection Baseline (1,000 sims)",
        f"- Return 5th / Median / 95th: `{b6_stats['return_p5']}%` / `{b6_stats['return_median']}%` / `{b6_stats['return_p95']}%` (Bot percentile: `{b6_stats['bot_return_percentile']}%`)",
        f"- Sharpe 5th / Median / 95th: `{b6_stats['sharpe_p5']}` / `{b6_stats['sharpe_median']}` / `{b6_stats['sharpe_p95']}` (Bot percentile: `{b6_stats['bot_sharpe_percentile']}%`)",
        "",
        "## 3. Diagnostic Tests (T1–T10)",
        f"### T1 Core Performance ({bot_metrics['sample_label']})",
        f"- Total Return: `{bot_metrics['total_return_pct']}%` | CAGR: `{bot_metrics['cagr_pct']}%` | Max DD: `{bot_metrics['max_drawdown_pct']}%` (`{bot_metrics['longest_dd_days']}` trading days)",
        f"- Sharpe: `{bot_metrics['sharpe']}` (95% CI `{bot_metrics['sharpe_ci95']}`) | Sortino: `{bot_metrics['sortino']}` | Calmar: `{bot_metrics['calmar']}` | Ulcer: `{bot_metrics['ulcer_index']}`",
        f"- Win Rate: `{bot_metrics['win_rate_pct']}%` | Profit Factor: `{bot_metrics['profit_factor']}` | Expectancy R: `{bot_metrics['expectancy_r']}` (95% CI `{bot_metrics['mean_r_ci95']}`, t=`{bot_metrics['mean_r_tstat']}`, p=`{bot_metrics['mean_r_pvalue_gt0']}`)",
        "",
        "### T2 Market Dependence",
        f"- Beta: `{t2_full['beta']}` | Ann. Alpha: `{t2_full['annualized_alpha_pct']}%` (t=`{t2_full['alpha_tstat']}`) | R²: `{t2_full['r_squared']}` | Corr: `{t2_full['correlation']}`",
        f"- Up Capture: `{t2_full['up_capture_pct']}%` | Down Capture: `{t2_full['down_capture_pct']}%` | SPY Up/Down Weeks Avg: `{t2_full['spy_up_weeks_avg_ret_pct']}%` / `{t2_full['spy_down_weeks_avg_ret_pct']}%`",
        "",
        "### T3 Consistency",
        f"- Positive Months: `{t3_full['pct_positive_months']}%` (`n={t3_full['n_months']}`) | Positive Weeks: `{t3_full['pct_positive_weeks']}%` | Worst Month/Week: `{t3_full['worst_month_pct']}%` / `{t3_full['worst_week_pct']}%` | Log-Eq Smoothness R²: `{t3_full['equity_smoothness_r2']}`",
        "",
        "### T4 Score Value",
        f"- Closed-Trade Score vs R Spearman: `{rho_tr:.4f}` (p=`{p_tr:.4f}`, 95% CI `{rho_ci}`)",
        "",
        "### T5 Entry vs Exit Value",
        f"- Random Exits (T5a): Return `{t5a_m['total_return_pct']}%`, Sharpe `{t5a_m['sharpe']}` | Fixed 3/5/10/20d (T5c): "
        + ", ".join(f"{k}={v['total_return_pct']}% (Sharpe {v['sharpe']})" for k, v in t5c_results.items()),
        "",
        "### T6 Trade Anatomy",
        f"- Mean MFE / MAE (R): `{t6_anatomy.get('mfe_mean_r')}` / `{t6_anatomy.get('mae_mean_r')}` | Stop hit before target: `{t6_anatomy.get('stop_before_target_pct')}%`",
        "",
        "### T7 Ablation & T8 What-If Overlays",
        f"- See `ablation.csv`. T8 Beta-Hedged: `{t8_summary['beta_hedged']['total_return_pct']}%` (Sharpe `{t8_summary['beta_hedged']['sharpe']}`), Vol-Targeted 10%: `{t8_summary['vol_targeted_10pct']['total_return_pct']}%` (Sharpe `{t8_summary['vol_targeted_10pct']['sharpe']}`), Residual Momentum: `{t8_summary['residual_momentum']['total_return_pct']}%` (Sharpe `{t8_summary['residual_momentum']['sharpe']}`).",
        "",
        "### T9 Integrity & Robustness",
        f"- 1-Day Signal Delay: Return `{delay_m['total_return_pct']}%` (Sharpe `{delay_m['sharpe']}`) vs Baseline `{bot_metrics['total_return_pct']}%`",
        f"- Final 18m OOS: Return `{oos_m['total_return_pct']}%`, Max DD `{oos_m['max_drawdown_pct']}%`, Sharpe `{oos_m['sharpe']}` (`{oos_m['sample_label']}`)",
        f"- Monte Carlo (5,000 block resamples): Final Eq p5/p50/p95 = `${mc_summary['final_equity_p5']}` / `${mc_summary['final_equity_median']}` / `${mc_summary['final_equity_p95']}`; P(DD>10%/15%/20%) = `{mc_summary['prob_dd_gt_10pct']}%` / `{mc_summary['prob_dd_gt_15pct']}%` / `{mc_summary['prob_dd_gt_20pct']}%`",
        "",
        "## 4. Limitations & Skipped Tests",
        "- **T10 (Live vs Backtest Reconciliation) & Live/Paper Sub-period**: **SKIPPED** — local `blitz_trader.db` has `0` rows in `trades`, `ai_picks`, and `scan_results`.",
        "- **Point-in-time Fundamentals & Historical AI Confidence (T4/T7/T9)**: **UNAVAILABLE** — no paid fundamental/earnings history or historical AI outputs exist locally; OHLCV-based scoring components ran strictly zero-look-ahead.",
        "- **10:00 ET Intraday Confirmation**: Approximated on daily bars (cannot evaluate 10:00 ET intraday VWAP without historical 1-minute bars).",
        "- **Survivorship Bias**: Universe uses currently listed liquid US equities; delisted stocks are not available from free providers.",
    ])
    (OUT_DIR / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")

    # Compress to benchmark_results.zip
    zip_path = REPO_ROOT / "benchmark_results.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(OUT_DIR.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=p.relative_to(REPO_ROOT))

    print(f"Done in {time.time() - t_start:.1f}s -> {zip_path}")


if __name__ == "__main__":
    main()
