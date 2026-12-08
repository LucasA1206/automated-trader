"""
run_v2.py — Backtest the Tier 1 strategy (Sleeve A + B) with HarnessEngine. Parameters are
pre-registered (PREREGISTRATION_V2.md). Prints/writes results as-is; never tuned toward a target.

Usage (from backend/):  python -m benchmark.run_v2
Data: EODHD cache (backtest-only). Adjusted OHLC. Leveraged ETFs are NOT in the cache, so the
leverage rule is off and the volatility-drag study is not run (stated in the report).
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from strategy import tiered_strategy as ts
from strategy.harness import HarnessEngine, block_bootstrap_daily_returns
from strategy.tiered_strategy import TieredTrendStrategy

CACHE = Path(__file__).resolve().parent / ".cache" / "eodhd"
SYMS = ["SPY", "QQQ", "XLK", "EFA", "EEM", "GLD", "IEF", "BIL"]
START = "2008-01-02"
CAPITAL = 5000.0
BAND_PCT = 2.0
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
    # time to recover from the max-drawdown trough (days; None if never recovered)
    trough = dd.idxmin()
    peak = eq.loc[:trough].idxmax()
    rec = eq.loc[trough:][eq.loc[trough:] >= eq.loc[peak]]
    ttr = (rec.index[0] - peak).days if len(rec) else None
    return {"cagr": cagr, "max_dd": maxdd, "sharpe": sharpe,
            "calmar": cagr / abs(maxdd) if maxdd < 0 else float("nan"),
            "beta": beta, "days_peak_to_recovery": ttr, "final": float(eq.iloc[-1]),
            "start": str(eq.index[0].date()), "end": str(eq.index[-1].date())}


def benchmarks(bars, idx) -> dict[str, pd.Series]:
    spy, ief, bil = (bars[s]["Close"].reindex(idx).ffill() for s in ("SPY", "IEF", "BIL"))
    out = {"SPY": CAPITAL * spy / spy.iloc[0], "Cash(BIL)": CAPITAL * bil / bil.iloc[0]}
    rets = pd.DataFrame({"s": spy.pct_change(), "i": ief.pct_change()}).fillna(0.0)
    w_s, eq, vals, last_m = 0.6, CAPITAL, [], None
    s_v, i_v = 0.6 * CAPITAL, 0.4 * CAPITAL
    for dt, row in rets.iterrows():
        s_v *= 1 + row.s; i_v *= 1 + row.i
        if last_m is not None and dt.month != last_m:
            tot = s_v + i_v; s_v, i_v = 0.6 * tot, 0.4 * tot
        last_m = dt.month
        vals.append(s_v + i_v)
    out["60/40"] = pd.Series(vals, index=idx)
    return out


def run(bars, dates, slippage=0.10, params=None):
    saved = {k: getattr(ts, k) for k in (params or {})}
    for k, v in (params or {}).items():
        setattr(ts, k, v)
    try:
        strat = TieredTrendStrategy()
        eng = HarnessEngine(initial_capital=CAPITAL, slippage_pct=slippage, stop_slippage_pct=slippage,
                            no_trade_band_pct=BAND_PCT)
        res = eng.run(strat, bars, dates, rebalance_dates=set(dates))
        res["breaker_events"] = strat.breaker.events
        return res
    finally:
        for k, v in saved.items():
            setattr(ts, k, v)


def monthly_table(eq: pd.Series) -> pd.DataFrame:
    m = eq.resample("ME").last().pct_change().dropna() * 100
    t = m.to_frame("r"); t["y"], t["m"] = t.index.year, t.index.month
    return t.pivot(index="y", columns="m", values="r").round(1)


def main():
    OUT.mkdir(exist_ok=True)
    bars = load()
    dates = bars["SPY"].index[bars["SPY"].index >= START]
    bm = benchmarks(bars, dates[1:])
    spy_c, cash_c = bars["SPY"]["Close"], bars["BIL"]["Close"]
    report = {"params": "PREREGISTRATION_V2.md", "capital": CAPITAL, "band_pct": BAND_PCT}

    report["slippage_grid"] = {}
    runs = {}
    for slip in (0.0, 0.05, 0.10, 0.30):
        r = run(bars, dates, slip); runs[slip] = r
        eq = r["equity"]
        report["slippage_grid"][str(slip)] = metrics(eq, spy_c, cash_c)
    prim = runs[0.10]; eq = prim["equity"]
    live_start = eq[eq > 0].index[0]
    report["benchmarks"] = {k: metrics(v, spy_c, cash_c) for k, v in bm.items()}
    report["primary_trades"] = int(len(prim["trades_df"]))
    report["primary_total_commissions"] = float(prim["trades_df"]["fees"].sum()) if len(prim["trades_df"]) else 0.0
    report["breaker_events"] = prim["breaker_events"]

    periods = {"GFC 2008-07..2009-12": ("2008-07-01", "2009-12-31"), "2020": ("2020-01-01", "2020-12-31"),
               "2022": ("2022-01-01", "2022-12-31"), "2023+": ("2023-01-01", "2030-01-01"),
               "IS 2008-2016": ("2008-01-01", "2016-12-31"), "OOS 2017+": ("2017-01-01", "2030-01-01")}
    report["periods"] = {}
    for name, (a, b) in periods.items():
        sl = eq.loc[a:b]
        if len(sl) > 20:
            row = {"strategy": metrics(sl, spy_c, cash_c)}
            for k, v in bm.items():
                s2 = v.loc[a:b]
                if len(s2) > 20:
                    row[k] = metrics(s2, spy_c, cash_c)
            report["periods"][name] = row

    # Sensitivity (full grid reported, no selection)
    grid = {}
    for top_n in (2, 3, 4):
        grid[f"TOP_N={top_n}"] = {"TOP_N": top_n}
    for d in (150, 200, 250):
        grid[f"ASSET_TREND={d}"] = {"ASSET_TREND_DAYS": d}
    for lb in (189, 252, 315):
        grid[f"MOM_LOOKBACK={lb}"] = {"MOM_LOOKBACK": lb}
    report["sensitivity"] = {}
    for name, p in grid.items():
        m = metrics(run(bars, dates, 0.10, p)["equity"], spy_c, cash_c)
        report["sensitivity"][name] = {k: m[k] for k in ("cagr", "max_dd", "sharpe", "calmar")}

    # Monte Carlo (block bootstrap of daily returns)
    rets = eq.pct_change().dropna().to_numpy()
    mc = block_bootstrap_daily_returns(rets, CAPITAL, block_size=21, n_sims=2000, seed=42)
    report["monte_carlo"] = {"max_dd_pct_p50": float(mc.max_drawdown_pct.quantile(0.5)),
                             "max_dd_pct_p95": float(mc.max_drawdown_pct.quantile(0.95)),
                             "final_p05": float(mc.final_equity.quantile(0.05)),
                             "final_p50": float(mc.final_equity.quantile(0.5))}

    mt = monthly_table(eq)
    (OUT / "v2_results.json").write_text(json.dumps(report, indent=2, default=str))
    mt.to_csv(OUT / "v2_monthly_returns.csv")
    eq.to_csv(OUT / "v2_equity.csv")

    def line(n, m):
        return f"| {n} | {m['cagr']:.1%} | {m['max_dd']:.1%} | {m['sharpe']:.2f} | {m['calmar']:.2f} | {m['beta']:.2f} | {m['days_peak_to_recovery']} |"
    md = ["# V2 Tier-1 backtest (Sleeve A + B), pre-registered parameters", "",
          f"Capital ${CAPITAL:,.0f}, IBKR fixed commission, slippage 0.10%/side primary. {report['primary_trades']} trades, "
          f"${report['primary_total_commissions']:.0f} commissions.", "",
          "| Series | CAGR | MaxDD | Sharpe(ex-cash) | Calmar | Beta | Days peak->recovery |", "|---|---|---|---|---|---|---|",
          line("**Strategy (0.10%)**", report["slippage_grid"]["0.1"])]
    md += [line(k, v) for k, v in report["benchmarks"].items()]
    md += ["", "## Slippage grid", "| slip | CAGR | MaxDD | Sharpe |", "|---|---|---|---|"]
    md += [f"| {k}% | {v['cagr']:.1%} | {v['max_dd']:.1%} | {v['sharpe']:.2f} |" for k, v in report["slippage_grid"].items()]
    md += ["", "## Periods (strategy vs benchmarks)", "| Period | Strategy CAGR/MaxDD | SPY | 60/40 |", "|---|---|---|---|"]
    for n, row in report["periods"].items():
        f = lambda m: f"{m['cagr']:.1%} / {m['max_dd']:.1%}" if m else "n/a"
        md.append(f"| {n} | {f(row.get('strategy'))} | {f(row.get('SPY'))} | {f(row.get('60/40'))} |")
    md += ["", "## Sensitivity (full grid)", "| Variant | CAGR | MaxDD | Sharpe | Calmar |", "|---|---|---|---|---|"]
    md += [f"| {k} | {v['cagr']:.1%} | {v['max_dd']:.1%} | {v['sharpe']:.2f} | {v['calmar']:.2f} |" for k, v in report["sensitivity"].items()]
    md += ["", f"## Monte Carlo: median max DD {report['monte_carlo']['max_dd_pct_p50']:.1f}%, 95th pct {report['monte_carlo']['max_dd_pct_p95']:.1f}%.",
           "", f"Breaker events (primary): {len(report['breaker_events'])}", "", "## Monthly returns (%)", '`\n' + mt.to_string() + '\n`']
    (OUT / "V2_RESULTS.md").write_text("\n".join(md))
    print("\n".join(md[:60]))


if __name__ == "__main__":
    main()
