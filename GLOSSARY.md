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
The configured strategy selector. Defaults to `T1_growth_defensive_v2` (active automatically in paper mode from the first run).
_Avoid_: strategy_mode, paper_strategy

**Sleeve**:
An independent return-source sub-portfolio within the systematic trader: `A-Growth` (momentum/trend ETFs), `B-Defensive` (gold + intermediate bonds with 10-month SMA filter), `C-Premium` (Tier 2 put credit spreads), and `D-Trend` (Tier 2 micro-futures trend following).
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

**DataView**:
Read-only point-in-time market data interface (`bars <= as_of`) shared identically by backtest (`HarnessEngine`) and live/paper execution (`AutomatedExecutor`).
_Avoid_: raw dataframe cache
