"""
run_v2.py — Backtest Amendment A2 (T1_growth_defensive_v2) with HarnessEngine.

Tests:
  - Combined portfolio (Sleeve A + B) across slippage grid (0, 0.05, 0.10, 0.30%)
  - Sleeve A alone and Sleeve B alone (at primary 0.10% slippage)
  - Take-profit test: no TP (default) vs +25% fixed TP
  - Crisis & IS/OOS splits (GFC, 2020, 2022, 2023+, IS 2008-2016, OOS 2017+)
  - Full pre-registered sensitivity grid (TOP_N, ASSET_TREND_DAYS, MOM_LOOKBACK, HYSTERESIS_PCT, STOP_ATR_MULT)
  - Monte Carlo block bootstrap (2,000 sims, seed 42)

Preserves V1 failure report in benchmark_results_v3/V2_RESULTS.md; writes A2 results to
benchmark_results_v3/V2_RESULTS_A2.md and v2_a2_results.json.
"""
from __future__ import annotations

import json
import math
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
BAND_PCT = 5.0  # pre-registered in Amendment A2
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
        "start": str(eq.index[0].date()), "end": str(eq.index[0].date()) if len(eq) < 2 else str(eq.index[-1].date()),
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


def run(bars, dates, slippage=0.10, params=None, sleeve_mode="combined"):
    saved = {k: getattr(ts, k) for k in (params or {})}
    for k, v in (params or {}).items():
        setattr(ts, k, v)
    try:
        strat = TieredTrendStrategy(sleeve_mode=sleeve_mode)
        eng = HarnessEngine(
            initial_capital=CAPITAL, slippage_pct=slippage, stop_slippage_pct=slippage,
            no_trade_band_pct=BAND_PCT,
        )
        res = eng.run(strat, bars, dates, rebalance_dates=set(dates))
        res["breaker_events"] = strat.breaker.events
        return res
    finally:
        for k, v in saved.items():
            setattr(ts, k, v)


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
    report: dict = {"params": "PREREGISTRATION_V2.md (Amendment A2)", "capital": CAPITAL, "band_pct": BAND_PCT}

    report["slippage_grid"] = {}
    runs = {}
    for slip in (0.0, 0.05, 0.10, 0.30):
        r = run(bars, dates, slip)
        runs[slip] = r
        report["slippage_grid"][str(slip)] = metrics(r["equity"], spy_c, cash_c)

    prim = runs[0.10]
    eq = prim["equity"]
    report["benchmarks"] = {k: metrics(v, spy_c, cash_c) for k, v in bm.items()}
    report["primary_trades"] = int(len(prim["trades_df"]))
    report["primary_total_commissions"] = float(prim["trades_df"]["fees"].sum()) if len(prim["trades_df"]) else 0.0
    report["breaker_events"] = prim["breaker_events"]

    # Per-sleeve breakdown
    report["sleeves"] = {}
    for mode in ("sleeve_a", "sleeve_b"):
        sr = run(bars, dates, 0.10, sleeve_mode=mode)
        report["sleeves"][mode] = {
            **metrics(sr["equity"], spy_c, cash_c),
            "trades": int(len(sr["trades_df"])),
            "commissions": float(sr["trades_df"]["fees"].sum()) if len(sr["trades_df"]) else 0.0,
        }

    # With vs without fixed take-profit (+25%)
    tp_run = run(bars, dates, 0.10, params={"TAKE_PROFIT_PCT": 0.25})
    report["take_profit_test"] = {
        "no_tp_full": metrics(eq, spy_c, cash_c),
        "tp_25pct_full": metrics(tp_run["equity"], spy_c, cash_c),
        "no_tp_oos": metrics(eq.loc["2017-01-01":], spy_c, cash_c),
        "tp_25pct_oos": metrics(tp_run["equity"].loc["2017-01-01":], spy_c, cash_c),
    }

    periods = {
        "GFC 2008-07..2009-12": ("2008-07-01", "2009-12-31"),
        "2020": ("2020-01-01", "2020-12-31"),
        "2022": ("2022-01-01", "2022-12-31"),
        "2023+": ("2023-01-01", "2030-01-01"),
        "IS 2008-2016": ("2008-01-01", "2016-12-31"),
        "OOS 2017+": ("2017-01-01", "2030-01-01"),
    }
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

    grid = {}
    for top_n in (2, 3, 4):
        grid[f"TOP_N={top_n}"] = {"TOP_N": top_n}
    for d in (150, 200, 250):
        grid[f"ASSET_TREND={d}"] = {"ASSET_TREND_DAYS": d}
    for lb in (189, 252, 315):
        grid[f"MOM_LOOKBACK={lb}"] = {"MOM_LOOKBACK": lb}
    for h in (0.0, 0.02, 0.04):
        grid[f"HYSTERESIS={int(h*100)}%"] = {"HYSTERESIS_PCT": h}
    for s in (4.0, 6.0, 8.0):
        grid[f"STOP_ATR={s}"] = {"STOP_ATR_MULT": s}
    report["sensitivity"] = {}
    for name, p in grid.items():
        m = metrics(run(bars, dates, 0.10, p)["equity"], spy_c, cash_c)
        report["sensitivity"][name] = {k: m[k] for k in ("cagr", "max_dd", "sharpe", "calmar")}

    rets = eq.pct_change().dropna().to_numpy()
    mc = block_bootstrap_daily_returns(rets, CAPITAL, block_size=21, n_sims=2000, seed=42)
    report["monte_carlo"] = {
        "max_dd_pct_p50": float(mc.max_drawdown_pct.quantile(0.5)),
        "max_dd_pct_p95": float(mc.max_drawdown_pct.quantile(0.95)),
        "final_p05": float(mc.final_equity.quantile(0.05)),
        "final_p50": float(mc.final_equity.quantile(0.5)),
    }

    # Gate verdict
    oos_sh = report["periods"]["OOS 2017+"]["strategy"]["sharpe"]
    max_dd = abs(report["slippage_grid"]["0.1"]["max_dd"])
    mc_p95 = report["monte_carlo"]["max_dd_pct_p95"] / 100.0
    report["gate"] = {
        "oos_sharpe": oos_sh,
        "oos_sharpe_pass": bool(oos_sh >= 0.5),
        "max_dd": max_dd,
        "max_dd_pass": bool(max_dd < 0.40),
        "mc_p95_dd": mc_p95,
        "mc_p95_pass": bool(mc_p95 < 0.45),
        "passed": bool(oos_sh >= 0.5 and max_dd < 0.40 and mc_p95 < 0.45),
    }

    mt = monthly_table(eq)
    (OUT / "v2_a2_results.json").write_text(json.dumps(report, indent=2, default=str))
    mt.to_csv(OUT / "v2_a2_monthly_returns.csv")
    eq.to_csv(OUT / "v2_a2_equity.csv")

    def line(n, m):
        return f"| {n} | {m['cagr']:.1%} | {m['max_dd']:.1%} | {m['sharpe']:.2f} | {m['calmar']:.2f} | {m['beta']:.2f} | {m['days_peak_to_recovery']} |"

    verdict = "PASSED" if report["gate"]["passed"] else "FAILED"
    md = [
        f"# V2 Amendment A2 Backtest (`T1_growth_defensive_v2`) — Gate: **{verdict}**",
        "",
        f"Capital ${CAPITAL:,.0f}, IBKR fixed commission, slippage 0.10%/side primary, 5% rebalance band. "
        f"{report['primary_trades']} trades, ${report['primary_total_commissions']:.0f} total commissions.",
        "Original V1 failure remains preserved in `benchmark_results_v3/V2_RESULTS.md`.",
        "",
        "| Series | CAGR | MaxDD | Sharpe(ex-cash) | Calmar | Beta | Days peak->recovery |",
        "|---|---|---|---|---|---|---|",
        line("**Combined A+B (0.10%)**", report["slippage_grid"]["0.1"]),
        line("Sleeve A only (Growth)", report["sleeves"]["sleeve_a"]),
        line("Sleeve B only (Defensive)", report["sleeves"]["sleeve_b"]),
    ]
    md += [line(k, v) for k, v in report["benchmarks"].items()]
    md += ["", "## Slippage grid", "| Slip | CAGR | MaxDD | Sharpe |", "|---|---|---|---|"]
    md += [f"| {k}% | {v['cagr']:.1%} | {v['max_dd']:.1%} | {v['sharpe']:.2f} |" for k, v in report["slippage_grid"].items()]
    md += ["", "## Take-profit comparison (OOS 2017+)", "| Variant | Full CAGR/Sharpe | OOS CAGR/Sharpe | OOS MaxDD |", "|---|---|---|---|"]
    tp = report["take_profit_test"]
    md.append(f"| No TP (default) | {tp['no_tp_full']['cagr']:.1%} / {tp['no_tp_full']['sharpe']:.2f} | {tp['no_tp_oos']['cagr']:.1%} / {tp['no_tp_oos']['sharpe']:.2f} | {tp['no_tp_oos']['max_dd']:.1%} |")
    md.append(f"| +25% Fixed TP | {tp['tp_25pct_full']['cagr']:.1%} / {tp['tp_25pct_full']['sharpe']:.2f} | {tp['tp_25pct_oos']['cagr']:.1%} / {tp['tp_25pct_oos']['sharpe']:.2f} | {tp['tp_25pct_oos']['max_dd']:.1%} |")
    md += ["", "## Periods (Strategy vs Benchmarks)", "| Period | Strategy CAGR / MaxDD / Sharpe | SPY | 60/40 |", "|---|---|---|---|"]
    for n, row in report["periods"].items():
        s = row["strategy"]
        sp, bf = row.get("SPY"), row.get("60/40")
        md.append(
            f"| {n} | {s['cagr']:.1%} / {s['max_dd']:.1%} / {s['sharpe']:.2f} | "
            f"{sp['cagr']:.1%} / {sp['max_dd']:.1%} | {bf['cagr']:.1%} / {bf['max_dd']:.1%} |"
        )
    md += ["", "## Sensitivity (full grid)", "| Variant | CAGR | MaxDD | Sharpe | Calmar |", "|---|---|---|---|---|"]
    md += [f"| {k} | {v['cagr']:.1%} | {v['max_dd']:.1%} | {v['sharpe']:.2f} | {v['calmar']:.2f} |" for k, v in report["sensitivity"].items()]
    md += [
        "",
        f"## Monte Carlo (2,000 block-bootstrap sims): median max DD {report['monte_carlo']['max_dd_pct_p50']:.1f}%, "
        f"95th pct {report['monte_carlo']['max_dd_pct_p95']:.1f}%.",
        "",
        f"Breaker events (primary): {len(report['breaker_events'])}",
        "",
        "## Monthly returns (%)",
        "```",
        mt.to_string(),
        "```",
    ]
    (OUT / "V2_RESULTS_A2.md").write_text("\n".join(md))
    print("\n".join(md[:55]))


if __name__ == "__main__":
    main()
