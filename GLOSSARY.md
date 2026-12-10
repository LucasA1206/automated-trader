# Blitz Trader Domain Glossary

Canonical vocabulary for the systematic US equity swing-trading platform.

## Language

**RegimeState**:
The market-wide trading posture derived from SPY trend and VIX volatility: `risk_on`, `caution`, `risk_off`, or `unavailable`. Any missing or invalid market input resolves to `unavailable` and blocks new entries.
_Avoid_: market mode, market status, regime_flag

**GateMode**:
The enforcement level for a safety or confirmation filter: `off`, `shadow` (evaluate and log without blocking), or `enforce` (actively block or trigger).
_Avoid_: gate status, filter mode, toggle

**DeRiskLevel**:
The monotonic portfolio drawdown protection tier (`0` Normal, `1` Caution, `2` Pause, `3` Flatten & Halt). Escalation happens automatically on drawdown or rolling performance breaches; de-escalation requires explicit operator action.
_Avoid_: risk level, pause state, circuit breaker level

**PendingExitIntent**:
A persisted intent to close an open position when an exit signal fires while the market is closed or an order is still working. Ensures idempotent execution at the next open without duplicate sell orders.
_Avoid_: queued exit, retry sell, pending order

**StopCoverageStatus**:
The reconciliation state of a held position's protective stop at the broker: `live`, `queued_outside_hours`, `fractional_unprotected`, or `missing`.
_Avoid_: stop state, stop health, protection flag

**ActiveStrategy**:
The configured strategy selector. Defaults to `S06_gem_plus_gold` (Global Dual Momentum + Gold, Amendment A3), active automatically in paper mode from the first run.
_Avoid_: strategy_mode, paper_strategy

**Sleeve**:
A future Tier-2 sub-portfolio (`C-Premium` put credit spreads at ≥ US$50k, `D-Trend` micro-futures at ≥ US$100k, gated by runtime IBKR permission checks in `tier2_sleeves.py`). Tier 1 runs the unified 7-slot `S06_gem_plus_gold` allocation (Top-2 Risk-On + Safe-Haven).
_Avoid_: bucket, sub-strategy, leg

**CapitalTier**:
The capital-based capability tier auto-selected from live USD Net Liquidation Value: `Tier 1` (< US$50k: long-only ETFs, Sleeves A+B) and `Tier 2` (≥ US$50k: adds Sleeve C options and at ≥ US$100k Sleeve D micro-futures once IBKR permissions are verified at runtime).
_Avoid_: account level, size bracket

**PromotionGate**:
The 6-check automatic gate required before switching `trading_mode` from `paper` to `live` (8 weeks + ≥2 paper rebalances, 0 mismatches/duplicates/unprotected positions, broker-verified stops, tracking error ≤ 1.5%/yr vs harness replay, passed backtest gate, and verified operational drills).
_Avoid_: live toggle, manual promote

**UniverseMap**:
Configurable mapping from canonical asset-class slots (e.g. `EQ_US_LARGE`, `GOLD`, `TBILL`) to `US`, `ASX`, and `UCITS` exchange instruments, enabling the US$60k US-situs switch on rebalance days after IBKR tradability and market-data verification.
_Avoid_: ticker list, symbol table

**VirtualPaperAccount**:
A DB-tracked `$50,000.00 USD` virtual sub-account assigned to a single paper `strategy_id` (`trader_skill_weekly` or `tauric_agents`), computing Net Liq, Cash, Open/Realised P&L, and Fees strictly from that strategy's `Trade` rows rather than the shared IBKR paper `NetLiquidation`.
_Avoid_: ibkr_paper_balance, combined_paper_equity

**TauricCreditLedger**:
Persisted DB ledger tracking cumulative Tauric API data credits (3,000 cap) and AI token credits (7,000 cap) with a 90% hard circuit breaker for Strategy 2 (`tauric_agents`).
_Avoid_: api_counter, token_log

**DataView**:
Read-only point-in-time market data interface (`bars <= as_of`) shared identically by backtest (`HarnessEngine`) and live/paper execution (`AutomatedExecutor`).
_Avoid_: raw dataframe cache
