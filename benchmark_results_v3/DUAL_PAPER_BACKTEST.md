# Dual-Strategy Paper Harness — Honest Deterministic Backtest (2008–2026)

Tested on `29` liquid NASDAQ names from the EODHD cache via `HarnessEngine` (`2008-01-02`–`2026-11-30`), IBKR fixed commission, 0.10%/side slippage.

## Honesty & Backtesting Scope Limitations
- **What IS backtested here**: Strategy 1's deterministic quantitative core (weekly NASDAQ trend/momentum screen `Close > SMA50 & 6m/12m > 0`, 15% cash buffer, 15% max position, max 5 holdings, `max(entry - 2×ATR14, 10d swing low)` stop, 20d SMA trend-break & 20d hard time exit).
- **What CANNOT be faithfully replayed back to 2008 without look-ahead bias**:
  1. Strategy 1's live LLM synthesis of quarterly 13F filings, 45-day Congressional PTR PDFs, and 24–72h news/8-K catalysts.
  2. Strategy 2's (`tauric_agents`) live Tauric multi-agent LLM debate sessions (would also exhaust the 7,000 AI-credit quota instantly).
  3. Both full LLM pipelines must therefore be validated via the **forward $50,000 virtual paper run** rather than fabricated historical simulations.

## Primary Results (0.10% Slippage)
| Series | CAGR | MaxDD | Sharpe (ex-cash) | Calmar | Beta | Peak->Rec (d) |
|---|---:|---:|---:|---:|---:|---:|
| **Strategy 1 Quant Core ($5k)** (3494 trades, $3494 fees) | 0.0% | -32.7% | -0.04 | 0.00 | 0.32 | 4772 |
| **Strategy 1 Quant Core ($50k)** (5724 trades, $8164 fees) | 3.1% | -25.9% | 0.19 | 0.12 | 0.34 | None |
| SPY | 10.9% | -51.9% | 0.56 | 0.21 | 1.00 | 1210 |
| Cash(BIL) | 1.3% | -0.8% | 0.00 | 1.70 | -0.00 | 3357 |
| 60/40 | 8.1% | -31.4% | 0.64 | 0.26 | 0.54 | 854 |

## Slippage Grid ($5,000)
| Slip | CAGR | MaxDD | Sharpe | Trades / Fees |
|---|---:|---:|---:|---:|
| 0.0% | 3.3% | -24.0% | 0.21 | 3614 / $3614 |
| 0.05% | 1.6% | -25.5% | 0.09 | 3570 / $3570 |
| 0.1% | 0.0% | -32.7% | -0.04 | 3494 / $3494 |
| 0.3% | -6.9% | -76.9% | -0.69 | 3085 / $3085 |

## Periods ($5k vs Benchmarks)
| Period | Strategy 1 Core (CAGR/DD/Sharpe) | SPY | 60/40 |
|---|---|---|---|
| GFC 2008-07..2009-12 | -4.4% / -18.2% / -0.46 | -6.7% / -47.2% | -0.7% / -28.2% |
| 2020 | 12.8% / -16.6% / 0.73 | 17.3% / -33.7% | 15.8% / -18.7% |
| 2022 | -7.4% / -13.4% / -0.89 | -18.8% / -24.5% | -16.8% / -20.9% |
| 2023+ | 3.0% / -23.9% / -0.01 | 19.7% / -18.8% | 12.5% / -10.6% |
| IS 2008-2016 | -2.7% / -29.7% / -0.22 | 7.2% / -51.9% | 6.8% / -31.4% |
| OOS 2017+ | 2.5% / -25.4% / 0.08 | 14.4% / -33.7% | 9.3% / -21.2% |

## Monte Carlo ($5k, 2,000 block-bootstrap sims): median Max DD 45.9%, 95th pct 70.6%.

## Monthly Returns (%) — $5k Primary
```
m       1    2    3     4    5     6     7    8    9     10    11   12
y                                                                     
2008   NaN -1.4 -0.6   0.5  2.8  -3.1   2.4 -4.7 -6.2  -0.6  -1.6 -0.1
2009  -0.1  0.0  0.0   0.1 -2.9  -0.9   5.5  1.2 -0.5  -5.1   5.5  2.0
2010  -2.6  0.4  3.1   0.8 -4.5  -1.8  -0.8 -0.1  5.3   4.1  -0.5  3.7
2011  -1.6  3.0 -0.1   4.1 -2.8  -0.1  -0.0 -4.4 -1.9   0.8   0.2  0.7
2012   2.8  0.1  4.0   2.2 -5.3   3.3  -1.9  2.7  2.0  -3.7   1.0 -3.1
2013   3.8  1.6  4.9   0.6 -1.6  -4.7   2.8 -4.9  3.7  -1.2   0.5  0.1
2014  -1.9  3.5 -3.0  -4.9  0.3   4.1  -2.2  4.1 -0.1   0.6   2.5 -6.0
2015  -3.1  5.3 -4.9  -2.4  0.1  -0.8   5.0 -5.3 -0.8   4.5  -1.7 -3.7
2016  -4.5 -3.8  3.1  -3.3  1.1  -0.1   1.8  2.4  0.1  -4.4  -1.3 -4.2
2017   2.1  3.5  3.2   3.6  3.2  -4.7   0.7  0.9 -0.3   4.5  -1.8  0.4
2018   8.5  0.4 -8.6  -1.5  2.7  -1.3   1.4  4.3 -1.8  -4.9   1.3 -6.4
2019   0.4  4.5  2.7   0.9 -5.4   1.6   0.8 -0.9 -2.0  -0.3  -4.5  5.0
2020  -0.9 -3.1 -7.9   6.2  2.5   6.5   5.2  2.8 -7.3   0.2  11.4 -0.4
2021   0.1 -1.5  1.5  -0.9 -2.2   2.6   0.8  0.3 -7.1   3.3   3.2 -3.2
2022  -6.6 -0.6  2.6  -7.7  0.3  -0.7   3.0 -0.9 -2.2   5.6   4.9 -3.8
2023  -2.0 -3.0  0.9   0.1  3.7   3.3   1.3 -3.7 -8.3  -3.9   5.6  4.0
2024  -1.4  6.9  2.5  -7.0  5.0   1.6  -4.7  0.2  0.2  -0.5   2.7 -1.8
2025  -0.8 -1.7 -3.8  -4.2 -0.4  -0.7   4.0 -1.5  4.3  10.1   3.8 -2.1
2026  10.8 -2.2 -7.4  14.0  3.6  14.6 -14.6 -4.7  0.6  -5.0  -0.0  NaN
```