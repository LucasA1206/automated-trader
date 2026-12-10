"""
run_dual_paper_backtest.py — Honest 2008-2026 backtest of Strategy 1's deterministic quantitative core.

Uses the survivorship-free EODHD cache (liquid US/NASDAQ names + benchmarks SPY/IEF/BIL) via
`HarnessEngine`:
  - Window: 2008-01-02 to 2026-11-30
  - Primary Capital: US$5,000 (also reports US$50,000 virtual paper capital alongside)
  - Costs: IBKR fixed commission ($0.005/sh, $1 min, 1% cap), slippage grid 0/0.05/0.10/0.30%
  - Strategy 1 Deterministic Core:
      * Weekly rebalance (Mondays / first trading day of each week)
      * Long-only, max 5 positions, 15% cash buffer, 15% max per position (85% max invested)
      * Filter: Close > 50d SMA, 252d return > 0, 126d return > 0, price >= $5
      * Rank by blended 6m/12m momentum; stop = max(entry - 2*ATR14, 10d swing low)
      * Exit on 20d SMA trend break (held >= 5d) or 20-trading-day hard time limit
  - Clearly documents what CANNOT be historically replayed without look-ahead bias:
      * Strategy 1 live 13F / House PTR / 24-72h news LLM synthesis
      * Strategy 2 Tauric multi-agent LLM debate sessions
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from strategy.harness import HarnessEngine, block_bootstrap_daily_returns
from strategy.strategy_base import DataView, PortfolioState, TargetPortfolio

CACHE = Path(__file__).resolve().parent / ".cache" / "eodhd"
OUT = Path(__file__).resolve().parents[2] / "benchmark_results_v3"
START = "2008-01-02"
# Liquid NASDAQ-heavy universe present in the survivorship-free EODHD cache (with 2007+ history)
NASDAQ_CORE = [
    "AAPL", "MSFT", "AMZN", "GOOGL", "NVDA", "CSCO", "INTC", "ADBE", "QCOM", "AMGN",
    "GILD", "COST", "SBUX", "INTU", "TXN", "ADP", "AMAT", "KLAC", "LRCX", "ORLY",
    "ROST", "FAST", "CTAS", "PAYX", "IDXX", "BIIB", "ISRG", "EBAY", "EA", "CTSH",
]
BENCH_SYMS = ["SPY", "IEF", "BIL"]


def load_bars() -> tuple[dict[str, pd.DataFrame], list[str]]:
    CACHE.mkdir(parents=True, exist_ok=True)
    bars = {}
    avail = []
    missing = [s for s in BENCH_SYMS + NASDAQ_CORE if not (CACHE / f"{s}.csv").exists()]
    if missing:
        import yfinance as yf
        raw = yf.download(missing, start="2007-01-01", end="2026-12-01", auto_adjust=True, group_by="ticker", progress=False, threads=True)
        for s in missing:
            try:
                sub = raw[s] if len(missing) > 1 else raw
                sub = sub[["Open", "High", "Low", "Close", "Volume"]].dropna()
                if len(sub) > 300:
                    sub.index.name = "date"
                    sub.to_csv(CACHE / f"{s}.csv")
            except Exception:
                pass
    for s in BENCH_SYMS + NASDAQ_CORE:
        p = CACHE / f"{s}.csv"
        if not p.exists():
            continue
        df = pd.read_csv(p, parse_dates=["date"]).set_index("date")
        df = df[["Open", "High", "Low", "Close", "Volume"]].astype(float).dropna()
        if len(df) > 300:
            bars[s] = df
            if s in NASDAQ_CORE:
                avail.append(s)
    return bars, avail


class TraderSkillQuantCore:
    """Deterministic quantitative core of Strategy 1 (weekly NASDAQ swing + ATR/swing-low stop + 20d exits)."""

    def __init__(self, symbols: list[str]):
        self.name = "trader_skill_quant_core"
        self.symbols = symbols
        self.entry_bar_idx: dict[str, int] = {}
        self._bar_counter = 0

    def _atr14(self, df: pd.DataFrame) -> float:
        sub = df.iloc[-15:]
        h, l, c = sub["High"].to_numpy(), sub["Low"].to_numpy(), sub["Close"].to_numpy()
        tr = np.maximum(h[1:] - l[1:], np.maximum(np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])))
        return float(np.mean(tr))

    def generate_targets(self, as_of: pd.Timestamp, dv: DataView, ps: PortfolioState) -> TargetPortfolio:
        self._bar_counter += 1
        held = {s for s, sh in ps.positions.items() if sh > 0}
        for s in list(self.entry_bar_idx):
            if s not in held:
                self.entry_bar_idx.pop(s, None)
        for s in held:
            self.entry_bar_idx.setdefault(s, self._bar_counter)

        # Weekly rebalance check (Monday / new ISO week)
        spy_idx = dv.history("SPY", lookback=2).index
        is_weekly = len(spy_idx) == 2 and spy_idx[-1].isocalendar().week != spy_idx[-2].isocalendar().week

        w: dict[str, float] = {}
        stops: dict[str, float] = {}
        reasons: dict[str, str] = {}
        exited = set()

        # Check software exit rules on held positions (20d SMA break after >=5d, or 20d hard time exit)
        for s in held:
            df = dv.history(s, lookback=60)
            if df.empty or len(df) < 20:
                continue
            held_days = self._bar_counter - self.entry_bar_idx.get(s, self._bar_counter)
            px = float(df["Close"].iloc[-1])
            sma20 = float(df["Close"].iloc[-20:].mean())
            if held_days >= 20:
                exited.add(s)
                reasons[s] = "time_exit_hard_20d"
            elif held_days >= 5 and px < sma20:
                exited.add(s)
                reasons[s] = "ma_trend_break_sma20"
            else:
                w[s] = 0.15
                reasons[s] = "hold"

        if not is_weekly and not exited:
            return TargetPortfolio(as_of=as_of.date(), target_weights=w, hold_existing=True)

        # Weekly scan for new slots (up to 5 total, 15% each, 15% cash buffer)
        if is_weekly and len(w) < 5:
            scored = []
            for s in self.symbols:
                if s in w or s in exited:
                    continue
                df = dv.history(s, lookback=260)
                if df.empty or len(df) < 253:
                    continue
                closes = df["Close"]
                px = float(closes.iloc[-1])
                if px < 5.0:
                    continue
                sma50 = float(closes.iloc[-50:].mean())
                r6 = px / float(closes.iloc[-127]) - 1.0
                r12 = px / float(closes.iloc[-253]) - 1.0
                if px > sma50 and r6 > 0.0 and r12 > 0.0:
                    scored.append((0.5 * r6 + 0.5 * r12, s, px, df))
            scored.sort(reverse=True)
            for score, s, px, df in scored:
                if len(w) >= 5:
                    break
                atr14 = self._atr14(df)
                swing_low = float(df["Low"].iloc[-10:].min())
                stop = max(px - 2.0 * atr14, swing_low * 0.995)
                if stop >= px or stop <= 0:
                    stop = px * 0.95
                w[s] = 0.15
                stops[s] = round(stop, 2)
                reasons[s] = f"weekly_quant_core (score {score:.2f})"

        return TargetPortfolio(as_of=as_of.date(), target_weights=w, stop_prices=stops, reasons=reasons)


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
    }


def benchmarks(bars, idx, cap: float) -> dict[str, pd.Series]:
    spy, ief, bil = (bars[s]["Close"].reindex(idx).ffill() for s in ("SPY", "IEF", "BIL"))
    out = {"SPY": cap * spy / spy.iloc[0], "Cash(BIL)": cap * bil / bil.iloc[0]}
    rets = pd.DataFrame({"s": spy.pct_change(), "i": ief.pct_change()}).fillna(0.0)
    s_v, i_v, vals, last_m = 0.6 * cap, 0.4 * cap, [], None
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
    OUT.mkdir(exist_ok=True)
    bars, avail = load_bars()
    dates = bars["SPY"].index[bars["SPY"].index >= START]
    spy_c, cash_c = bars["SPY"]["Close"], bars["BIL"]["Close"]
    bm5 = benchmarks(bars, dates[1:], 5000.0)

    slip_grid = {}
    prim_5k = None
    for slip in (0.0, 0.05, 0.10, 0.30):
        res = HarnessEngine(initial_capital=5000.0, slippage_pct=slip, stop_slippage_pct=slip).run(
            TraderSkillQuantCore(avail), bars, dates, rebalance_dates=set(dates)
        )
        slip_grid[str(slip)] = {
            **metrics(res["equity"], spy_c, cash_c),
            "trades": int(len(res["trades_df"])),
            "commissions": float(res["trades_df"]["fees"].sum()) if len(res["trades_df"]) else 0.0,
        }
        if slip == 0.10:
            prim_5k = res

    # Also run at $50,000 virtual paper capital (0.10% slippage) for comparison
    prim_50k = HarnessEngine(initial_capital=50000.0, slippage_pct=0.10, stop_slippage_pct=0.10).run(
        TraderSkillQuantCore(avail), bars, dates, rebalance_dates=set(dates)
    )
    m50 = metrics(prim_50k["equity"], spy_c, cash_c)
    m50["trades"] = int(len(prim_50k["trades_df"]))
    m50["commissions"] = float(prim_50k["trades_df"]["fees"].sum()) if len(prim_50k["trades_df"]) else 0.0

    eq = prim_5k["equity"]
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
        period_rows[name] = {
            "strategy_5k": metrics(eq.loc[a:b], spy_c, cash_c),
            "SPY": metrics(bm5["SPY"].loc[a:b], spy_c, cash_c),
            "60/40": metrics(bm5["60/40"].loc[a:b], spy_c, cash_c),
        }

    rets = eq.pct_change().dropna().to_numpy()
    mc = block_bootstrap_daily_returns(rets, 5000.0, block_size=21, n_sims=2000, seed=42)
    mc_summary = {
        "max_dd_pct_p50": float(mc.max_drawdown_pct.quantile(0.50)),
        "max_dd_pct_p95": float(mc.max_drawdown_pct.quantile(0.95)),
    }

    report = {
        "universe_count": len(avail),
        "symbols": avail,
        "slippage_grid_5k": slip_grid,
        "paper_50k_010": m50,
        "benchmarks_5k": {k: metrics(v, spy_c, cash_c) for k, v in bm5.items()},
        "periods": period_rows,
        "monte_carlo_5k": mc_summary,
    }
    (OUT / "dual_paper_backtest.json").write_text(json.dumps(report, indent=2, default=str))
    mt = monthly_table(eq)
    mt.to_csv(OUT / "dual_paper_monthly_returns.csv")

    def line(n, m):
        return f"| {n} | {m['cagr']:.1%} | {m['max_dd']:.1%} | {m['sharpe']:.2f} | {m['calmar']:.2f} | {m['beta']:.2f} | {m['days_peak_to_recovery']} |"

    md = [
        "# Dual-Strategy Paper Harness — Honest Deterministic Backtest (2008–2026)",
        "",
        f"Tested on `{len(avail)}` liquid NASDAQ names from the EODHD cache via `HarnessEngine` (`2008-01-02`–`2026-11-30`), IBKR fixed commission, 0.10%/side slippage.",
        "",
        "## Honesty & Backtesting Scope Limitations",
        "- **What IS backtested here**: Strategy 1's deterministic quantitative core (weekly NASDAQ trend/momentum screen `Close > SMA50 & 6m/12m > 0`, 15% cash buffer, 15% max position, max 5 holdings, `max(entry - 2×ATR14, 10d swing low)` stop, 20d SMA trend-break & 20d hard time exit).",
        "- **What CANNOT be faithfully replayed back to 2008 without look-ahead bias**:",
        "  1. Strategy 1's live LLM synthesis of quarterly 13F filings, 45-day Congressional PTR PDFs, and 24–72h news/8-K catalysts.",
        "  2. Strategy 2's (`tauric_agents`) live Tauric multi-agent LLM debate sessions (would also exhaust the 7,000 AI-credit quota instantly).",
        "  3. Both full LLM pipelines must therefore be validated via the **forward $50,000 virtual paper run** rather than fabricated historical simulations.",
        "",
        "## Primary Results (0.10% Slippage)",
        "| Series | CAGR | MaxDD | Sharpe (ex-cash) | Calmar | Beta | Peak->Rec (d) |",
        "|---|---:|---:|---:|---:|---:|---:|",
        line(f"**Strategy 1 Quant Core ($5k)** ({slip_grid['0.1']['trades']} trades, ${slip_grid['0.1']['commissions']:.0f} fees)", slip_grid["0.1"]),
        line(f"**Strategy 1 Quant Core ($50k)** ({m50['trades']} trades, ${m50['commissions']:.0f} fees)", m50),
    ]
    md += [line(k, v) for k, v in report["benchmarks_5k"].items()]
    md += ["", "## Slippage Grid ($5,000)", "| Slip | CAGR | MaxDD | Sharpe | Trades / Fees |", "|---|---:|---:|---:|---:|"]
    md += [f"| {k}% | {v['cagr']:.1%} | {v['max_dd']:.1%} | {v['sharpe']:.2f} | {v['trades']} / ${v['commissions']:.0f} |" for k, v in slip_grid.items()]
    md += ["", "## Periods ($5k vs Benchmarks)", "| Period | Strategy 1 Core (CAGR/DD/Sharpe) | SPY | 60/40 |", "|---|---|---|---|"]
    for n, r in period_rows.items():
        s, sp, bf = r["strategy_5k"], r["SPY"], r["60/40"]
        md.append(f"| {n} | {s['cagr']:.1%} / {s['max_dd']:.1%} / {s['sharpe']:.2f} | {sp['cagr']:.1%} / {sp['max_dd']:.1%} | {bf['cagr']:.1%} / {bf['max_dd']:.1%} |")
    md += [
        "",
        f"## Monte Carlo ($5k, 2,000 block-bootstrap sims): median Max DD {mc_summary['max_dd_pct_p50']:.1f}%, 95th pct {mc_summary['max_dd_pct_p95']:.1f}%.",
        "",
        "## Monthly Returns (%) — $5k Primary",
        "```",
        mt.to_string(),
        "```",
    ]
    (OUT / "DUAL_PAPER_BACKTEST.md").write_text("\n".join(md))
    print("\n".join(md[:42]))


if __name__ == "__main__":
    main()
