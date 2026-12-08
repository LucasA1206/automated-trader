# Pre-Registration V2 (LOCKED before any V2 backtest is run)

Locked 2026-12-08. These are design values, not tuned. Changing one after results are seen requires a dated amendment section below, with the reason, and the original result must still be reported.

| Parameter | Value |
|---|---|
| Tier boundary (USD NLV) | 50,000 |
| Sleeve A / B weight at Tier 1 | 75% / 25% |
| Momentum score | (return t-252 → t-21) / EWMA(20d) annualised vol |
| Absolute momentum hurdle | 12-1m return > T-bill 12m return |
| Index trend filter | SPY close > 200d SMA |
| Growth holdings | top 3 passing, inverse-vol weighted |
| Leveraged ETF rule | close > 200d SMA and 20d realised vol < 45% annualised, else T-bill ETF |
| Max weight per leveraged ETF | 20% of portfolio |
| Defensive trend | close > 10-month (210d) SMA, else T-bill ETF |
| Rebalance cadence | monthly, first trading day after month end (decision on close, order next open) |
| Breaker thresholds | L1 15%, L2 25%, L3 40% peak-to-trough |
| Breaker de-escalation | 21 trading days cool-off AND SPY > 200d SMA, one level at a time |
| Protective stop | 3 × ATR(20) below entry, GTC |
| Max one-day move without corroboration | 25% |
| Cross-source close tolerance | 1.0% |
| Costs | IBKR fixed $0.005/sh, $1 min; slippage 0.10% per side (grid 0/0.05/0.10/0.30) |
| Backtest gate for promotion | OOS Sharpe ≥ 0.5, max DD < 40%, MC 95th-pct max DD < 45% |
| Paper tracking tolerance | daily return tracking error ≤ 1.5% annualised vs harness replay |
| Paper period | 8 weeks, ≥ 2 rebalances |
| Take-profit orders | none by default; adopt only if the with/without test shows improvement on OOS |
| Universe-switch threshold | US-situs holdings USD 60,000, hysteresis ±10% |
| Seed | 42 |

## Amendments
(none)
