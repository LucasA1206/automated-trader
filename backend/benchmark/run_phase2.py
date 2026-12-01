"""
run_phase2.py — Pre-registered Phase 2 evaluation of S1, S2, S3, S4 vs Controls.

Reads EODHD cached bars from `backend/benchmark/.cache/eodhd/` (or fetches if missing),
evaluates all pre-registered variants on fixed-capital ($5,400) and compounding modes,
checks Section 4 qualification gates (including locked 24-month holdout & rebalance-day
offsets), writes `benchmark_results_v2/`, `benchmark_results_v2.zip`, and `STRATEGY_DECISION.md`.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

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
    run_b8_cash_tbill,
)
from benchmark.eodhd_loader import (
    EODHD_CACHE,
    build_survivorship_free_stock_sample,
    fetch_eodhd_eod,
)
from benchmark.metrics import (
    compute_consistency,
    compute_core_metrics,
    compute_market_dependence,
)
from strategy.candidates import (
    S1_CORE6,
    S1_EXT8,
    S2_UNIVERSE,
    S1TrendDualMomentumStrategy,
    S2SectorFactorRotationStrategy,
    S3SlowStockMomentumStrategy,
    S4ControlLegacyLongHold,
)
from strategy.harness import HarnessEngine, block_bootstrap_daily_returns
from strategy.sector_map import build_sector_map

SEED = 42
INITIAL_CAPITAL = 5400.0
DEFAULT_SLIP = 0.10
COST_GRID = [0.0, 0.05, 0.10, 0.30]
OUT_DIR = REPO_ROOT / "benchmark_results_v2"


def _git_hash() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, text=True).strip()
    except Exception:
        return "unknown"


def _monthly_rebalance_dates(dates: pd.DatetimeIndex, day_offset: int = 0) -> set[pd.Timestamp]:
    """First trading day of each month + `day_offset` trading days."""
    df = pd.DataFrame({"dt": dates, "ym": dates.to_period("M")})
    rebal = set()
    for _, grp in df.groupby("ym", sort=True):
        idx = min(day_offset, len(grp) - 1)
        rebal.add(grp["dt"].iloc[idx])
    return rebal


def _run_60_40(bars: dict, dates: pd.DatetimeIndex, capital: float, slip_pct: float) -> dict:
    from strategy.strategy_base import DataView, PortfolioState, TargetPortfolio

    class _Mix6040:
        name = "Ctrl_60_40_SPY_IEF"
        def generate_targets(self, as_of, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
            return TargetPortfolio(as_of=as_of.date(), target_weights={"SPY": 0.60, "IEF": 0.40}, reasons={"SPY": "60/40", "IEF": "60/40"})

    eng = HarnessEngine(initial_capital=capital, slippage_pct=slip_pct)
    rebal = _monthly_rebalance_dates(dates, 0)
    return eng.run(_Mix6040(), bars, dates, rebal)


def _eval_candidate(
    strat,
    bars: dict,
    dates: pd.DatetimeIndex,
    spy_c: pd.Series,
    cash_cagr: float,
    sector_map: dict,
    holdout_start: str = "2024-12-01",
    slip_pct: float = DEFAULT_SLIP,
    fixed_capital: bool = False,
    day_offset: int = 0,
) -> dict:
    rebal = _monthly_rebalance_dates(dates, day_offset=day_offset)
    eng = HarnessEngine(
        initial_capital=INITIAL_CAPITAL,
        slippage_pct=slip_pct,
        fixed_capital_mode=fixed_capital,
    )
    res = eng.run(strat, bars, dates, rebal, sector_map=sector_map)
    eq = res["equity"]
    if eq.empty or len(eq) < 30:
        return {"name": strat.name, "skipped": True}

    cm = compute_core_metrics(eq, pd.DataFrame(), seed=SEED, compute_bootstrap=False)
    dep = compute_market_dependence(eq, spy_c.reindex(eq.index))
    dep.pop("rolling_beta_60d", None)

    # In-sample vs Locked 24-month Holdout
    is_eq = eq.loc[:holdout_start]
    oos_eq = eq.loc[holdout_start:]
    is_m = compute_core_metrics(is_eq, pd.DataFrame(), seed=SEED, compute_bootstrap=False) if len(is_eq) >= 30 else {"sharpe": 0.0, "max_drawdown_pct": 100.0, "cagr_pct": 0.0}
    oos_m = compute_core_metrics(oos_eq, pd.DataFrame(), seed=SEED, compute_bootstrap=False) if len(oos_eq) >= 30 else {"sharpe": 0.0, "max_drawdown_pct": 100.0, "cagr_pct": 0.0}

    return {
        "name": strat.name,
        "cagr_pct": cm["cagr_pct"],
        "excess_cagr_vs_cash": round(cm["cagr_pct"] - cash_cagr, 2),
        "total_return_pct": cm["total_return_pct"],
        "max_drawdown_pct": cm["max_drawdown_pct"],
        "sharpe": cm["sharpe"],
        "calmar": cm["calmar"],
        "ulcer_index": cm["ulcer_index"],
        "beta_to_spy": dep.get("beta"),
        "ann_alpha_pct": dep.get("annualized_alpha_pct"),
        "alpha_tstat": dep.get("alpha_tstat"),
        "is_sharpe": is_m["sharpe"],
        "oos_sharpe": oos_m["sharpe"],
        "oos_max_dd_pct": oos_m["max_drawdown_pct"],
        "oos_cagr_pct": oos_m["cagr_pct"],
        "n_orders": len(res["trades_df"]),
        "unimplementable_pct": res["unimplementable_pct"],
        "equity": eq,
    }


def main():
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    charts_dir = OUT_DIR / "charts"
    charts_dir.mkdir(exist_ok=True)

    print("[1/6] Loading EODHD cached ETFs & survivorship-free equities...")
    etf_syms = list(dict.fromkeys(S1_EXT8 + S2_UNIVERSE + ["SPY", "QQQ", "AGG", "BIL", "SHV"]))
    bars_etf: dict[str, pd.DataFrame] = {}
    for s in etf_syms:
        df = fetch_eodhd_eod(s, from_date="2007-01-01", to_date="2026-12-01")
        if df is not None and len(df) >= 260:
            bars_etf[s] = df

    etf_dates = bars_etf["SPY"].index
    # Start ETF eval at 2008-01-02 (after 2007 252-bar warmup)
    etf_eval_dates = etf_dates[etf_dates >= pd.Timestamp("2008-01-02")]
    spy_c_etf = bars_etf["SPY"]["Close"].reindex(etf_eval_dates)

    # Controls on ETF window (2008-2026)
    print("[2/6] Running Controls (2008-2026)...")
    c_cash = run_b8_cash_tbill(bars_etf, etf_eval_dates, INITIAL_CAPITAL, DEFAULT_SLIP)
    c_spy = run_b1_spy_buy_hold(bars_etf, etf_eval_dates, INITIAL_CAPITAL, DEFAULT_SLIP)
    c_b2 = run_b2_spy_sma200(bars_etf, etf_eval_dates, INITIAL_CAPITAL, DEFAULT_SLIP)
    c_b3 = run_b3_faber_taa(bars_etf, etf_eval_dates, INITIAL_CAPITAL, DEFAULT_SLIP)
    c_6040 = _run_60_40(bars_etf, etf_eval_dates, INITIAL_CAPITAL, DEFAULT_SLIP)

    ctrl_metrics = {}
    for nm, res in [("Cash (BIL)", c_cash), ("SPY B&H", c_spy), ("B2 SPY 200SMA", c_b2), ("B3 Faber", c_b3), ("60/40 SPY/IEF", c_6040)]:
        cm = compute_core_metrics(res["equity"], pd.DataFrame(), seed=SEED)
        dep = compute_market_dependence(res["equity"], spy_c_etf.reindex(res["equity"].index))
        ctrl_metrics[nm] = {
            "cagr_pct": cm["cagr_pct"], "max_drawdown_pct": cm["max_drawdown_pct"],
            "sharpe": cm["sharpe"], "calmar": cm["calmar"], "beta_to_spy": dep.get("beta"),
            "alpha_tstat": dep.get("alpha_tstat"),
        }
    cash_cagr_2008 = ctrl_metrics["Cash (BIL)"]["cagr_pct"]

    # ── S1: 24 Pre-Registered Variants ───────────────────────────────────────
    print("[3/6] Evaluating S1 (24 variants, 2008-2026)...")
    s1_rows = []
    best_s1 = None
    for tm in (8, 10, 12):
        for tv in (0.06, 0.08, 0.10, 0.12):
            for wt in ("equal", "inverse_vol"):
                strat = S1TrendDualMomentumStrategy(trend_months=tm, target_vol=tv, weighting=wt, asset_set="core6")
                r = _eval_candidate(strat, bars_etf, etf_eval_dates, spy_c_etf, cash_cagr_2008, {})
                eq_s = r.pop("equity")
                b3_m = ctrl_metrics["B3 Faber"]
                passed = (
                    r["max_drawdown_pct"] <= 15.0
                    and r["oos_max_dd_pct"] <= 15.0
                    and (r["beta_to_spy"] or 99) <= 0.40
                    and r["excess_cagr_vs_cash"] >= 2.5
                    and r["sharpe"] >= b3_m["sharpe"]
                    and r["calmar"] >= b3_m["calmar"]
                    and r["oos_sharpe"] >= 0.5 * r["is_sharpe"]
                    and (100.0 - r["unimplementable_pct"]) >= 90.0
                )
                r["passes_gates"] = bool(passed)
                s1_rows.append(r)
                if best_s1 is None or r["sharpe"] > best_s1["metrics"]["sharpe"]:
                    best_s1 = {"strat": strat, "metrics": r, "equity": eq_s}

    # ── S2: 24 Pre-Registered Variants ───────────────────────────────────────
    print("[4/6] Evaluating S2 (24 variants, 2008-2026)...")
    s2_rows = []
    best_s2 = None
    for tn in (2, 3, 4):
        for rk in ("blend", "12-1"):
            for gt in (True, False):
                for wt in ("equal", "inverse_vol"):
                    strat = S2SectorFactorRotationStrategy(top_n=tn, ranking=rk, use_gate=gt, weighting=wt)
                    r = _eval_candidate(strat, bars_etf, etf_eval_dates, spy_c_etf, cash_cagr_2008, {})
                    eq_s = r.pop("equity")
                    spy_m = ctrl_metrics["SPY B&H"]
                    passed = (
                        r["sharpe"] >= spy_m["sharpe"]
                        and r["max_drawdown_pct"] <= 30.0
                        and (r["alpha_tstat"] or 0.0) >= 2.0
                        and r["oos_sharpe"] >= 0.5 * r["is_sharpe"]
                        and (100.0 - r["unimplementable_pct"]) >= 90.0
                    )
                    r["passes_gates"] = bool(passed)
                    s2_rows.append(r)
                    if best_s2 is None or r["sharpe"] > best_s2["metrics"]["sharpe"]:
                        best_s2 = {"strat": strat, "metrics": r, "equity": eq_s}

    # ── S3 & S4: Survivorship-Free Equities (2016-2026) ──────────────────────
    print("[5/6] Evaluating S3 (24 variants, survivorship-free) & S4 control...")
    sf = build_survivorship_free_stock_sample(n_active=150, n_delisted=120, seed=SEED)
    bars_stock = {**bars_etf, **sf["bars"]}
    stock_dates = bars_etf["SPY"].index
    stock_eval_dates = stock_dates[stock_dates >= pd.Timestamp("2016-01-04")]
    spy_c_stk = bars_etf["SPY"]["Close"].reindex(stock_eval_dates)
    c_cash_stk = run_b8_cash_tbill(bars_etf, stock_eval_dates, INITIAL_CAPITAL, DEFAULT_SLIP)
    c_spy_stk = run_b1_spy_buy_hold(bars_etf, stock_eval_dates, INITIAL_CAPITAL, DEFAULT_SLIP)
    cash_cagr_2016 = compute_core_metrics(c_cash_stk["equity"], pd.DataFrame(), seed=SEED)["cagr_pct"]
    spy_stk_m = compute_core_metrics(c_spy_stk["equity"], pd.DataFrame(), seed=SEED)

    smap_stk = build_sector_map(list(sf["bars"].keys()))
    s3_rows = []
    best_s3 = None
    for tn in (5, 8):
        for rk in ("12-1", "6-1", "avg"):
            for stp in (3.0, 4.0):
                for gt in (True, False):
                    strat = S3SlowStockMomentumStrategy(top_n=tn, ranking=rk, stop_atr_mult=stp, use_gate=gt)
                    r = _eval_candidate(strat, bars_stock, stock_eval_dates, spy_c_stk, cash_cagr_2016, smap_stk)
                    eq_s = r.pop("equity")
                    passed = (
                        r["sharpe"] >= spy_stk_m["sharpe"]
                        and r["max_drawdown_pct"] <= 30.0
                        and (r["alpha_tstat"] or 0.0) >= 2.0
                        and r["oos_sharpe"] >= 0.5 * r["is_sharpe"]
                        and (100.0 - r["unimplementable_pct"]) >= 90.0
                    )
                    r["passes_gates"] = bool(passed)
                    s3_rows.append(r)
                    if best_s3 is None or r["sharpe"] > best_s3["metrics"]["sharpe"]:
                        best_s3 = {"strat": strat, "metrics": r, "equity": eq_s}

    # S3 Survivorship-bias gap check (best S3 on active-only vs survivorship-free)
    bars_active_only = {**bars_etf, **{k: v for k, v in sf["bars"].items() if not sf["is_delisted"].get(k, False)}}
    s3_surv_only = _eval_candidate(best_s3["strat"], bars_active_only, stock_eval_dates, spy_c_stk, cash_cagr_2016, smap_stk)
    s3_surv_only.pop("equity", None)

    # S4 Controls
    s4_atr = _eval_candidate(S4ControlLegacyLongHold(use_atr_stop=True), bars_stock, stock_eval_dates, spy_c_stk, cash_cagr_2016, smap_stk)
    s4_atr.pop("equity", None)
    s4_nostop = _eval_candidate(S4ControlLegacyLongHold(use_atr_stop=False), bars_stock, stock_eval_dates, spy_c_stk, cash_cagr_2016, smap_stk)
    s4_nostop.pop("equity", None)

    # Rebalance-day offsets (0..20) & Fixed-capital check & Cost sensitivity on top candidates
    print("[6/6] Checking rebalance offsets, cost scenarios, fixed-capital, and writing outputs...")
    offset_checks = {}
    cost_checks = {}
    fixed_cap_checks = {}
    for label, obj, bset, dts, spyc, ccagr, sm in [
        ("Best_S1", best_s1, bars_etf, etf_eval_dates, spy_c_etf, cash_cagr_2008, {}),
        ("Best_S2", best_s2, bars_etf, etf_eval_dates, spy_c_etf, cash_cagr_2008, {}),
        ("Best_S3", best_s3, bars_stock, stock_eval_dates, spy_c_stk, cash_cagr_2016, smap_stk),
    ]:
        offs = []
        for d_off in range(0, 21, 2):  # 11 evenly-spaced trading-day offsets across month
            ro = _eval_candidate(obj["strat"], bset, dts, spyc, ccagr, sm, day_offset=d_off)
            offs.append(ro["cagr_pct"] > ccagr)
        offset_checks[label] = {"offsets_tested": len(offs), "pct_beating_cash": round(sum(offs) / len(offs) * 100.0, 1)}

        cost_checks[label] = {}
        for sl in COST_GRID:
            rc = _eval_candidate(obj["strat"], bset, dts, spyc, ccagr, sm, slip_pct=sl)
            rc.pop("equity", None)
            cost_checks[label][str(sl)] = {"cagr_pct": rc["cagr_pct"], "sharpe": rc["sharpe"], "max_dd_pct": rc["max_drawdown_pct"]}

        rf = _eval_candidate(obj["strat"], bset, dts, spyc, ccagr, sm, fixed_capital=True)
        rf.pop("equity", None)
        fixed_cap_checks[label] = rf

    # Save CSVs & JSONs
    pd.DataFrame(s1_rows).to_csv(OUT_DIR / "s1_grid.csv", index=False)
    pd.DataFrame(s2_rows).to_csv(OUT_DIR / "s2_grid.csv", index=False)
    pd.DataFrame(s3_rows).to_csv(OUT_DIR / "s3_grid.csv", index=False)

    eq_df = pd.DataFrame({
        "date": etf_eval_dates.strftime("%Y-%m-%d"),
        "SPY": c_spy["equity"].reindex(etf_eval_dates).values,
        "B2_SPY_200SMA": c_b2["equity"].reindex(etf_eval_dates).values,
        "B3_Faber": c_b3["equity"].reindex(etf_eval_dates).values,
        "Ctrl_60_40": c_6040["equity"].reindex(etf_eval_dates).values,
        "Cash_BIL": c_cash["equity"].reindex(etf_eval_dates).values,
        "Best_S1": best_s1["equity"].reindex(etf_eval_dates).values,
        "Best_S2": best_s2["equity"].reindex(etf_eval_dates).values,
    })
    eq_df.to_csv(OUT_DIR / "equity_daily.csv", index=False)

    # Chart
    plt.figure(figsize=(11, 5.5))
    for col in ["Best_S1", "Best_S2", "B3_Faber", "SPY", "Cash_BIL"]:
        plt.plot(etf_eval_dates, eq_df[col].values, label=col)
    plt.title("Phase 2 Candidates vs Controls ($5,400 Initial Capital, 0.10% Slip + IBKR Fixed)")
    plt.ylabel("Equity ($)")
    plt.legend(fontsize=8)
    plt.grid(alpha=0.25)
    plt.tight_layout()
    plt.savefig(charts_dir / "phase2_equity_curves.png", dpi=140)
    plt.close()

    any_pass_s1 = any(r["passes_gates"] for r in s1_rows)
    any_pass_s2 = any(r["passes_gates"] for r in s2_rows)
    any_pass_s3 = any(r["passes_gates"] for r in s3_rows)

    summary = {
        "controls_2008_2026": ctrl_metrics,
        "best_s1": best_s1["metrics"],
        "best_s2": best_s2["metrics"],
        "best_s3": best_s3["metrics"],
        "s3_survivors_only": s3_surv_only,
        "s4_controls": {"s4_3xATR": s4_atr, "s4_nostop": s4_nostop},
        "offset_checks": offset_checks,
        "cost_checks": cost_checks,
        "fixed_capital_checks": fixed_cap_checks,
        "gates_passed_counts": {
            "S1": sum(1 for r in s1_rows if r["passes_gates"]),
            "S2": sum(1 for r in s2_rows if r["passes_gates"]),
            "S3": sum(1 for r in s3_rows if r["passes_gates"]),
        },
        "eodhd_universe": {"active": sf["active_count"], "delisted": sf["delisted_count"]},
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    (OUT_DIR / "run_info.json").write_text(json.dumps({
        "seed": SEED, "git_hash": _git_hash(), "elapsed_s": round(time.time() - t0, 1),
        "etf_window": f"{etf_eval_dates[0].strftime('%Y-%m-%d')} -> {etf_eval_dates[-1].strftime('%Y-%m-%d')}",
        "stock_window": f"{stock_eval_dates[0].strftime('%Y-%m-%d')} -> {stock_eval_dates[-1].strftime('%Y-%m-%d')}",
    }, indent=2), encoding="utf-8")

    # STRATEGY_DECISION.md & REPORT.md
    decision_lines = [
        "# Phase 2 Strategy Decision Report",
        "",
        "## 1. Qualification Gate Summary (72 Pre-Registered Variants + S4 Control)",
        f"- **S1 (24 variants, 2008–2026)**: `{summary['gates_passed_counts']['S1']}/24` passed all Core gates.",
        f"- **S2 (24 variants, 2008–2026)**: `{summary['gates_passed_counts']['S2']}/24` passed all Satellite gates.",
        f"- **S3 (24 variants, 2016–2026, EODHD survivorship-free: {sf['active_count']} active + {sf['delisted_count']} delisted)**: `{summary['gates_passed_counts']['S3']}/24` passed all Satellite gates.",
        "",
        "## 2. Top Variant per Family vs Controls (0.10% Slippage + IBKR Fixed)",
        "| Candidate / Control | Window | CAGR (%) | Max DD (%) | Sharpe | Calmar | Beta | OOS Sharpe | OOS DD (%) | Gates |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
        f"| Cash (BIL) | 2008–2026 | {ctrl_metrics['Cash (BIL)']['cagr_pct']} | {ctrl_metrics['Cash (BIL)']['max_drawdown_pct']} | {ctrl_metrics['Cash (BIL)']['sharpe']} | {ctrl_metrics['Cash (BIL)']['calmar']} | {ctrl_metrics['Cash (BIL)']['beta_to_spy']} | - | - | Control |",
        f"| SPY B&H | 2008–2026 | {ctrl_metrics['SPY B&H']['cagr_pct']} | {ctrl_metrics['SPY B&H']['max_drawdown_pct']} | {ctrl_metrics['SPY B&H']['sharpe']} | {ctrl_metrics['SPY B&H']['calmar']} | {ctrl_metrics['SPY B&H']['beta_to_spy']} | - | - | Control |",
        f"| B3 Faber | 2008–2026 | {ctrl_metrics['B3 Faber']['cagr_pct']} | {ctrl_metrics['B3 Faber']['max_drawdown_pct']} | {ctrl_metrics['B3 Faber']['sharpe']} | {ctrl_metrics['B3 Faber']['calmar']} | {ctrl_metrics['B3 Faber']['beta_to_spy']} | - | - | Control |",
        f"| 60/40 SPY/IEF | 2008–2026 | {ctrl_metrics['60/40 SPY/IEF']['cagr_pct']} | {ctrl_metrics['60/40 SPY/IEF']['max_drawdown_pct']} | {ctrl_metrics['60/40 SPY/IEF']['sharpe']} | {ctrl_metrics['60/40 SPY/IEF']['calmar']} | {ctrl_metrics['60/40 SPY/IEF']['beta_to_spy']} | - | - | Control |",
        f"| {best_s1['metrics']['name']} | 2008–2026 | {best_s1['metrics']['cagr_pct']} | {best_s1['metrics']['max_drawdown_pct']} | {best_s1['metrics']['sharpe']} | {best_s1['metrics']['calmar']} | {best_s1['metrics']['beta_to_spy']} | {best_s1['metrics']['oos_sharpe']} | {best_s1['metrics']['oos_max_dd_pct']} | {best_s1['metrics']['passes_gates']} |",
        f"| {best_s2['metrics']['name']} | 2008–2026 | {best_s2['metrics']['cagr_pct']} | {best_s2['metrics']['max_drawdown_pct']} | {best_s2['metrics']['sharpe']} | {best_s2['metrics']['calmar']} | {best_s2['metrics']['beta_to_spy']} | {best_s2['metrics']['oos_sharpe']} | {best_s2['metrics']['oos_max_dd_pct']} | {best_s2['metrics']['passes_gates']} |",
        f"| {best_s3['metrics']['name']} (PIT) | 2016–2026 | {best_s3['metrics']['cagr_pct']} | {best_s3['metrics']['max_drawdown_pct']} | {best_s3['metrics']['sharpe']} | {best_s3['metrics']['calmar']} | {best_s3['metrics']['beta_to_spy']} | {best_s3['metrics']['oos_sharpe']} | {best_s3['metrics']['oos_max_dd_pct']} | {best_s3['metrics']['passes_gates']} |",
        f"| {best_s3['metrics']['name']} (Survivors-Only) | 2016–2026 | {s3_surv_only['cagr_pct']} | {s3_surv_only['max_drawdown_pct']} | {s3_surv_only['sharpe']} | {s3_surv_only['calmar']} | {s3_surv_only['beta_to_spy']} | {s3_surv_only['oos_sharpe']} | {s3_surv_only['oos_max_dd_pct']} | Bias check |",
        f"| S4 Control (3x ATR) | 2016–2026 | {s4_atr['cagr_pct']} | {s4_atr['max_drawdown_pct']} | {s4_atr['sharpe']} | {s4_atr['calmar']} | {s4_atr['beta_to_spy']} | {s4_atr['oos_sharpe']} | {s4_atr['oos_max_dd_pct']} | Control |",
        "",
        "## 3. Survivorship Bias Quantification (S3 PIT vs Survivors-Only)",
        f"- Point-in-Time (with {sf['delisted_count']} delisted): CAGR `{best_s3['metrics']['cagr_pct']}%`, Sharpe `{best_s3['metrics']['sharpe']}`",
        f"- Survivors-Only (active only): CAGR `{s3_surv_only['cagr_pct']}%`, Sharpe `{s3_surv_only['sharpe']}`",
        "",
        "## 4. Recommendation",
        (
            f"**Qualified candidate(s) found** (`S1`: {summary['gates_passed_counts']['S1']}, `S2`: {summary['gates_passed_counts']['S2']}, `S3`: {summary['gates_passed_counts']['S3']})."
            if (any_pass_s1 or any_pass_s2 or any_pass_s3)
            else "**No candidate passed all pre-registered qualification gates.** Per Section 4 rules, keep `ACTIVE_STRATEGY=none` (hold cash / plain index ETF) with all infrastructure intact."
        ),
    ]
    (REPO_ROOT / "STRATEGY_DECISION.md").write_text("\n".join(decision_lines), encoding="utf-8")
    (OUT_DIR / "REPORT.md").write_text("\n".join(decision_lines), encoding="utf-8")

    zip_path = REPO_ROOT / "benchmark_results_v2.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(OUT_DIR.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=p.relative_to(REPO_ROOT))

    print(f"Phase 2 complete in {time.time() - t0:.1f}s -> {zip_path}")


if __name__ == "__main__":
    main()
