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
