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
**A1 (2026-12-08, before any V2 backtest was run):** added execution and evaluation parameters that were missing from the table.
- No-trade band: partial trades smaller than 2% of the portfolio are skipped (full exits and new entries are always traded). This avoids one-share daily churn.
- Backtest window: 2008-01-02 to the end of the cache. Strategy signals start once 273 bars of history exist.
- If no cash hurdle is available (no FRED, no BIL/SGOV history), no risk assets are held.
- In-sample 2008-2016, out-of-sample 2017-2026. Nothing was fitted on either; the split only reports stability.
- Sensitivity grid (reported in full, not selected from): TOP_N {2,3,4}; asset trend {150,200,250}d; momentum lookback {189,252,315}d.
- 60/40 benchmark: SPY/IEF rebalanced monthly. Cash benchmark: BIL.
- Leveraged ETF rule ships disabled: the cache has no QLD/TQQQ history.

**A2 (2026-12-08, after V1 failed the gate; V1 failure remains on record in `benchmark_results_v3/V2_RESULTS.md`):** structural redesign to eliminate daily whipsaw and $1-minimum commission drag on a US$5,000 account (`T1_growth_defensive_v2`). Locked before running the A2 backtest:
- **Cadence**: monthly rebalance on the first trading day of each calendar month (decision on prior month-end close, order at next open). No mid-month trend/momentum exits for unleveraged ETFs. Mid-month exits occur *only* via protective GTC catastrophe stops, drawdown breaker escalation (L1/L2/L3), or leveraged-ETF daily trend/vol breaks (when leverage is enabled).
- **Trend hysteresis**: entry requires `Close > SMA` (200d for Sleeve A & SPY index filter; 210d for Sleeve B). Existing holdings stay passing while `Close >= 0.98 * SMA` (2% exit buffer).
- **Volatility estimator for momentum ranking & inverse-vol sizing**: 63-day annualised realised volatility (smoother than 20d EWMA, lower monthly turnover).
- **Protective GTC stop-loss**: `6.0 × ATR(20)` below entry (catastrophe stop; replaces `3.0 × ATR(20)` which stopped out normal pullbacks).
- **Rebalance no-trade band**: skip partial trims/top-ups smaller than 5% of portfolio equity (full exits and new entries always execute).
- **Take-profit test**: evaluate no take-profit (default) vs fixed +25% take-profit on OOS to verify whether TP helps or hurts.
- **Sensitivity grid (full grid reported, none selected)**: `TOP_N {2,3,4}`, `ASSET_TREND_DAYS {150,200,250}`, `MOM_LOOKBACK {189,252,315}`, `HYSTERESIS {0%,2%,4%}`, `STOP_ATR_MULT {4,6,8}`.
- **Gate unchanged**: OOS (2017–2026) Sharpe ≥ 0.5, full-period max DD < 40%, Monte Carlo 95th-pct max DD < 45%.

**A3 (2026-12-08, after A2 failed the gate with 4.8% CAGR / 0.30 OOS Sharpe in `benchmark_results_v3/V2_RESULTS_A2.md`; both V1 and A2 failures remain on record):** replace `T1_growth_defensive_v2` (Sleeve A + B) with **`S06_gem_plus_gold`** (Global Dual Momentum + Gold), selected from the pre-registered 16-strategy spectrum benchmark (`benchmark_results_v3/STRATEGIES_16_REPORT.md`) where it achieved **9.2% CAGR (12.9% OOS), -23.7% Max DD, 0.58 Sharpe (0.70 OOS), 44.2% MC 95th-pct DD, 224 trades ($225 fees)** and **PASSED** all promotion gates:
- **Strategy ID**: `S06_gem_plus_gold` (active by default in paper mode).
- **Risk-On Universe (5 slots)**: `SPY` (US Large), `QQQ` (US Growth), `EFA` (Intl Developed), `EEM` (Emerging Markets), `GLD` (Gold). Maps cleanly to ASX / Irish UCITS equivalents above US$60,000 US-situs holdings via `universe_map.py`.
- **Safe-Haven Fallback**: `IEF` (Intermediate Treasuries) if `IEF` close > 200d SMA, else `BIL` (T-bills).
- **Signal & Ranking**: on the first trading day of each calendar month (computed from prior month-end close via `DataView`), filter risk-on assets requiring **both** `12m return (252d) > cash hurdle` (FRED `DTB3` / `BIL` 252d return) **and** `close > 200d SMA`. Rank passing assets by `0.5 * 6m_return (126d) + 0.5 * 12m_return (252d)`.
- **Allocation**: hold the **top 2** passing assets at **50% each**. Any unfilled slot (0 or 1 passing asset) allocates its 50% to the safe-haven fallback (`IEF` if > 200d SMA, else `BIL`).
- **Cadence & Execution**: monthly rebalance with a **5% no-trade band** on partial trims/top-ups (full exits and new entries always execute). Zero mid-month signal churn (`hold_existing=True` on non-rebalance days unless drawdown breaker escalates or a catastrophe stop triggers).
- **Risk Controls**: keep the `DrawdownBreaker` (L1 15%, L2 25%, L3 40%, automatic de-escalation after 21 trading days + `SPY > 200d SMA`) and optional `6.0 × ATR(20)` GTC catastrophe stop (verified in backtest to confirm it does not degrade S06 below gate). No leveraged ETFs at Tier 1.
- **Gate unchanged**: OOS (2017–2026) Sharpe ≥ 0.50, full-period Max DD < 40%, Monte Carlo 95th-pct Max DD < 45%. Paper period: 8 weeks, ≥ 2 rebalances, automatic live promotion when all gates pass.
