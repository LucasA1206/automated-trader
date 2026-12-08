"""
run_v2.py — Backtest verification for Amendment A3 (`S06_gem_plus_gold`) with HarnessEngine.

Evaluates:
  - Baseline `S06_gem_plus_gold` (monthly rebalance, 5% no-trade band) across slippage grid (0/0.05/0.10/0.30%)
  - Variants:
      1. Pure S06 (no breaker, no catastrophe stop)
      2. S06 + DrawdownBreaker (L1 15% / L2 25% / L3 40%)
      3. S06 + DrawdownBreaker + 6.0x ATR(20) GTC catastrophe stop
  - Crisis & IS/OOS splits (GFC, 2020, 2022, 2023+, IS 2008-2016, OOS 2017+)
  - 2,000-sim Monte Carlo block bootstrap (seed 42)
  - Preserves V2_RESULTS.md (V1) and V2_RESULTS_A2.md (A2) untouched; writes V2_RESULTS_A3.md and v2_a3_results.json.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from strategy.gem_gold_strategy import GemGoldStrategy
from strategy.harness import HarnessEngine, block_bootstrap_daily_returns

CACHE = Path(__file__).resolve().parent / ".cache" / "eodhd"
SYMS = ["SPY", "QQQ", "EFA", "EEM", "GLD", "IEF", "BIL"]
START = "2008-01-02"
CAPITAL = 5000.0
BAND_PCT = 5.0
OUT = Path(__file__).resolve().parents[2] / "benchmark_results_v3"


def load() -> dict[str, pd.DataFrame]:
    bars = {}
    for s in SYMS:
        df = pd.read_csv(CACHE / f"{s}.csv", parse_dates=["date"]).set_index("date")
        bars[s] = df[["Open", "High", "Low", "Close", "Volume"]].astype(float).dropna()
    return bars


def metrics(eq: pd.Series, spy: pd.Series, cash: pd.Series) -> dict:
    eq = eq.dropna()
    r = eq.pct_change().dropna()
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = (eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1 if yrs > 0 else float("nan")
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
        "cagr": cagr, "max_dd": maxdd, "sharpe": sharpe,
        "calmar": cagr / abs(maxdd) if maxdd < 0 else float("nan"),
        "beta": beta, "days_peak_to_recovery": ttr, "final": float(eq.iloc[-1]),
        "start": str(eq.index[0].date()), "end": str(eq.index[-1].date()),
    }


def benchmarks(bars, idx) -> dict[str, pd.Series]:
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


def month_end_signal_dates(dates: pd.DatetimeIndex) -> set[pd.Timestamp]:
    """Return prior month-end close dates (sig_dt) so orders execute at the 1st trading day open of each month."""
    out = set()
    for i in range(1, len(dates)):
        if dates[i].month != dates[i - 1].month:
            out.add(dates[i - 1])
    return out


def run(bars, dates, slippage=0.10, use_breaker=True, use_stop=False):
    strat = GemGoldStrategy(
        use_breaker=use_breaker,
        use_catastrophe_stop=use_stop,
        rebalance_signal_dates=month_end_signal_dates(dates),
    )
    eng = HarnessEngine(
        initial_capital=CAPITAL, slippage_pct=slippage, stop_slippage_pct=slippage,
        no_trade_band_pct=BAND_PCT,
    )
    res = eng.run(strat, bars, dates, rebalance_dates=set(dates))
    res["breaker_events"] = strat.breaker.events
    return res


def eval_variant(res, spy_c, cash_c) -> dict:
    eq = res["equity"]
    m_full = metrics(eq, spy_c, cash_c)
    m_oos = metrics(eq.loc["2017-01-01":], spy_c, cash_c)
    rets = eq.pct_change().dropna().to_numpy()
    mc = block_bootstrap_daily_returns(rets, CAPITAL, block_size=21, n_sims=2000, seed=42)
    mc_p50 = float(mc.max_drawdown_pct.quantile(0.50))
    mc_p95 = float(mc.max_drawdown_pct.quantile(0.95))
    oos_sh = m_oos["sharpe"]
    max_dd = abs(m_full["max_dd"])
    gate = {
        "oos_sharpe": oos_sh, "oos_sharpe_pass": bool(oos_sh >= 0.50),
        "max_dd": max_dd, "max_dd_pass": bool(max_dd < 0.40),
        "mc_p95_dd": mc_p95 / 100.0, "mc_p95_pass": bool(mc_p95 < 45.0),
        "passed": bool(oos_sh >= 0.50 and max_dd < 0.40 and mc_p95 < 45.0),
    }
    return {
        "full": m_full, "oos": m_oos,
        "trades": int(len(res["trades_df"])),
        "commissions": float(res["trades_df"]["fees"].sum()) if len(res["trades_df"]) else 0.0,
        "breaker_events": res["breaker_events"],
        "monte_carlo": {"max_dd_pct_p50": mc_p50, "max_dd_pct_p95": mc_p95},
        "gate": gate,
    }


def monthly_table(eq: pd.Series) -> pd.DataFrame:
    m = eq.resample("ME").last().pct_change().dropna() * 100
    t = m.to_frame("r")
    t["y"], t["m"] = t.index.year, t.index.month
    return t.pivot(index="y", columns="m", values="r").round(1)


def main():
    OUT.mkdir(exist_ok=True)
    bars = load()
    dates = bars["SPY"].index[bars["SPY"].index >= START]
    bm = benchmarks(bars, dates[1:])
    spy_c, cash_c = bars["SPY"]["Close"], bars["BIL"]["Close"]

    # Compare: pure S06 vs S06 + breaker vs S06 + breaker + 6x ATR stop
    r_pure = run(bars, dates, 0.10, use_breaker=False, use_stop=False)
    r_brk = run(bars, dates, 0.10, use_breaker=True, use_stop=False)
    r_brk_stop = run(bars, dates, 0.10, use_breaker=True, use_stop=True)

    v_pure = eval_variant(r_pure, spy_c, cash_c)
    v_brk = eval_variant(r_brk, spy_c, cash_c)
    v_brk_stop = eval_variant(r_brk_stop, spy_c, cash_c)

    # Primary production configuration: S06 + DrawdownBreaker (+ 6x ATR stop ONLY if it preserves Gate PASS)
    keep_stop = v_brk_stop["gate"]["passed"] and v_brk_stop["oos"]["sharpe"] >= v_brk["oos"]["sharpe"] - 0.05
    prim_res = r_brk_stop if keep_stop else r_brk
    prim_ev = v_brk_stop if keep_stop else v_brk
    prim_label = "S06 + Breaker + 6x ATR Stop" if keep_stop else "S06 + Breaker (no 6x ATR stop)"
    eq = prim_res["equity"]

    slip_grid = {}
    for slip in (0.0, 0.05, 0.10, 0.30):
        rr = prim_res if slip == 0.10 else run(bars, dates, slip, use_breaker=True, use_stop=keep_stop)
        slip_grid[str(slip)] = metrics(rr["equity"], spy_c, cash_c)

    periods = {
        "GFC 2008-07..2009-12": ("2008-07-01", "2009-12-31"),
        "2020": ("2020-01-01", "2020-12-31"),
        "2022": ("2022-01-01", "2022-12-31"),
        "2023+": ("2023-01-01", "2030-01-01"),
        "IS 2008-2016": ("2008-01-01", "2016-12-31"),
        "OOS 2017+": ("2017-01-01", "2030-01-01"),
    }
    period_rows = {}
    for name, (a, b) in periods.items():
        sl = eq.loc[a:b]
        row = {"strategy": metrics(sl, spy_c, cash_c)}
        for k, v in bm.items():
            row[k] = metrics(v.loc[a:b], spy_c, cash_c)
        period_rows[name] = row

    report = {
        "params": "PREREGISTRATION_V2.md (Amendment A3 — S06_gem_plus_gold)",
        "primary_config": prim_label,
        "use_catastrophe_stop": keep_stop,
        "capital": CAPITAL,
        "band_pct": BAND_PCT,
        "variants": {
            "S06_pure": v_pure,
            "S06_with_breaker": v_brk,
            "S06_with_breaker_and_6x_atr_stop": v_brk_stop,
        },
        "benchmarks": {k: metrics(v, spy_c, cash_c) for k, v in bm.items()},
        "slippage_grid": slip_grid,
        "periods": period_rows,
        "gate": prim_ev["gate"],
        "monte_carlo": prim_ev["monte_carlo"],
        "primary_trades": prim_ev["trades"],
        "primary_total_commissions": prim_ev["commissions"],
    }

    mt = monthly_table(eq)
    (OUT / "v2_a3_results.json").write_text(json.dumps(report, indent=2, default=str))
    mt.to_csv(OUT / "v2_a3_monthly_returns.csv")
    eq.to_csv(OUT / "v2_a3_equity.csv")

    verdict = "PASSED" if prim_ev["gate"]["passed"] else "FAILED"
    def line(n, m):
        return f"| {n} | {m['cagr']:.1%} | {m['max_dd']:.1%} | {m['sharpe']:.2f} | {m['calmar']:.2f} | {m['beta']:.2f} | {m['days_peak_to_recovery']} |"

    md = [
        f"# V2 Amendment A3 Backtest (`S06_gem_plus_gold`) — Gate: **{verdict}**",
        "",
        f"Primary config: **{prim_label}**. Capital ${CAPITAL:,.0f}, IBKR fixed commission, slippage 0.10%/side primary, 5% no-trade band. "
        f"{prim_ev['trades']} trades, ${prim_ev['commissions']:.0f} total commissions.",
        "Previous failures remain preserved in `V2_RESULTS.md` (V1) and `V2_RESULTS_A2.md` (A2).",
        "",
        "## Variant Comparison (0.10% Slippage — Breaker & 6× ATR Stop Ablation)",
        "| Variant | CAGR | OOS CAGR | MaxDD | Sharpe | OOS Sharpe | MC 95% DD | Trades / Fees | Gate |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for label, v in [("S06 pure (no breaker/stop)", v_pure), ("S06 + DrawdownBreaker", v_brk), ("S06 + Breaker + 6× ATR Stop", v_brk_stop)]:
        g = "**PASS**" if v["gate"]["passed"] else "FAIL"
        md.append(
            f"| {label} | {v['full']['cagr']:.1%} | {v['oos']['cagr']:.1%} | {v['full']['max_dd']:.1%} | "
            f"{v['full']['sharpe']:.2f} | {v['oos']['sharpe']:.2f} | {v['monte_carlo']['max_dd_pct_p95']:.1f}% | "
            f"{v['trades']} / ${v['commissions']:.0f} | {g} |"
        )
    md += [
        "",
        "## Primary Strategy vs Benchmarks",
        "| Series | CAGR | MaxDD | Sharpe(ex-cash) | Calmar | Beta | Days peak->recovery |",
        "|---|---|---|---|---|---|---|",
        line(f"**{prim_label}**", prim_ev["full"]),
    ]
    md += [line(k, v) for k, v in report["benchmarks"].items()]
    md += ["", "## Slippage Grid (Primary Config)", "| Slip | CAGR | MaxDD | Sharpe |", "|---|---|---|---|"]
    md += [f"| {k}% | {v['cagr']:.1%} | {v['max_dd']:.1%} | {v['sharpe']:.2f} |" for k, v in slip_grid.items()]
    md += ["", "## Periods (Strategy vs Benchmarks)", "| Period | Strategy CAGR / MaxDD / Sharpe | SPY | 60/40 |", "|---|---|---|---|"]
    for n, row in period_rows.items():
        s, sp, bf = row["strategy"], row["SPY"], row["60/40"]
        md.append(
            f"| {n} | {s['cagr']:.1%} / {s['max_dd']:.1%} / {s['sharpe']:.2f} | "
            f"{sp['cagr']:.1%} / {sp['max_dd']:.1%} | {bf['cagr']:.1%} / {bf['max_dd']:.1%} |"
        )
    md += [
        "",
        f"## Monte Carlo (2,000 block-bootstrap sims, 21d blocks): median max DD {prim_ev['monte_carlo']['max_dd_pct_p50']:.1f}%, "
        f"95th pct {prim_ev['monte_carlo']['max_dd_pct_p95']:.1f}% (Gate < 45%).",
        f"Breaker events (primary): {len(prim_ev['breaker_events'])}",
        "",
        "## Monthly returns (%)",
        "```",
        mt.to_string(),
        "```",
    ]
    (OUT / "V2_RESULTS_A3.md").write_text("\n".join(md))
    print("\n".join(md[:50]))


if __name__ == "__main__":
    main()
