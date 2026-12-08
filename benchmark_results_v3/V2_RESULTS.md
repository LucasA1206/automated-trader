# V2 Tier-1 backtest: Sleeve A + B, pre-registered parameters (PREREGISTRATION_V2.md + A1)

**Result: the pre-registered design FAILS the promotion gate at US$5,000.** No parameter was changed after seeing this.

Setup: 2008-01-03 to 2026-11-30, US$5,000, IBKR fixed commission, 0.10% slippage per side, EODHD adjusted bars (SPY, QQQ, XLK, EFA, EEM, GLD, IEF, BIL), leverage rule off (no leveraged-ETF history in the cache). Raw data: `v2_results.json`, `v2_equity.csv`, `v2_monthly_returns.csv`. Re-run with `python -m benchmark.run_v2` from `backend/` (about 15 minutes).

| Series | CAGR | Max DD | Sharpe (ex-cash) | Calmar | Beta | Days peak to recovery |
|---|---|---|---|---|---|---|
| **Strategy (0.10%)** | -1.0% | -32.1% | -0.38 | -0.03 | 0.11 | not recovered |
| SPY buy and hold | 10.9% | -51.9% | 0.56 | 0.21 | 1.00 | 1210 |
| 60/40 (SPY/IEF, monthly) | 8.1% | -31.4% | 0.64 | 0.26 | 0.54 | 854 |
| Cash (BIL) | 1.3% | -0.8% | n/a | n/a | 0 | n/a |

Slippage grid (strategy): 0% → 1.6% CAGR, -11.8% max DD; 0.05% → 0.1%, -19.2%; 0.10% → -1.0%, -32.1%; 0.30% → -2.0%, -40.0%.

Periods (CAGR / max DD): strategy | SPY | 60/40

| Period | Strategy | SPY | 60/40 |
|---|---|---|---|
| GFC (2008-07 to 2009-12) | 7.1% / -4.7% | -6.7% / -47.2% | -0.7% / -28.2% |
| 2020 | 3.7% / -5.9% | 17.3% / -33.7% | 15.8% / -18.7% |
| 2022 | -7.9% / -9.0% | -18.8% / -24.5% | -16.8% / -20.9% |
| 2023+ | -0.1% / -6.8% | 19.7% / -18.8% | 12.5% / -10.6% |
| In-sample 2008-2016 | -0.5% / -18.3% | 7.2% / -51.9% | 6.8% / -31.4% |
| Out-of-sample 2017+ | -1.5% / -20.3% | 14.4% / -33.7% | 9.3% / -21.2% |

Sensitivity (full grid, none selected): CAGR between -2.0% and -0.7% and Sharpe between -0.62 and -0.27 for every variant. The result is stable, and stably negative.

Monte Carlo (block bootstrap, 2,000 sims): median max DD 31.6%, 95th percentile 50.9%. This exceeds the pre-registered 45% limit.

Breaker events: L1 at 2015-12, released 2016-03; L1 at 2022-02, released 2022-03.

## Why it fails (diagnosis, not a fix)
- **Cost drag.** 3,401 trades and US$3,401 commissions on a US$5,000 account (0.10% slippage on top). At 0% slippage CAGR is only 1.6%, so costs are not the only problem.
- **Whipsaw.** Daily exit rules with no hysteresis, and re-entry only at month end, produce frequent round trips. For example GLD was bought on 2009-01-05 and sold on 2009-01-06. Each trade pays the US$1 minimum.
- **Mostly in T-bills.** The absolute-momentum and 200d filters keep the book in BIL for long stretches, so it captures little equity return.
- **Protection works, return doesn't.** It was far shallower than SPY in 2008 and 2022 and avoided the large drawdowns, but gave up the upside.

## What this means
Targets of 20-30% a year are not supported by this design, and it doesn't clear the pre-registered gate (OOS Sharpe ≥ 0.5). Any redesign (for example hysteresis bands, monthly-only exits, fewer instruments) must be a new dated amendment in `PREREGISTRATION_V2.md`. It would be a new hypothesis tested against its own OOS split. This result stays on record.

Not done: leveraged-ETF validation and volatility-drag study (no data), Tier 2 sleeves C/D (need IBKR permissions and option/futures data), and 2008 H1 (strategy needs 273 bars of history).
