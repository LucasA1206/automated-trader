# Deletion Log (Phase 5)

All deleted files remain recoverable from git tag `legacy-strategy-v1` (`60a4311`):

```bash
git show legacy-strategy-v1:<path>
```

## Deleted Files

| Path | Reason | Replacement / Notes |
| :--- | :--- | :--- |
| `backend/strategy/backtest_engine.py` | Superseded by unified `Strategy` + `HarnessEngine` (`backend/strategy/harness.py`); zero active imports anywhere in codebase. | `backend/strategy/harness.py` & `backend/strategy/strategy_base.py` |
| `scripts/check_industries.py` | One-off scratch script with zero references. | Recoverable via `legacy-strategy-v1` |
| `scripts/read_logs.py` | One-off scratch script with zero references. | Recoverable via `legacy-strategy-v1` |
| `scripts/scratch_finnhub.py` | One-off Finnhub scratch script with zero references. | Recoverable via `legacy-strategy-v1` |
| `scripts/scratch_strz.py` | One-off scratch script with zero references. | Recoverable via `legacy-strategy-v1` |
| `scripts/validation_post_fix.py` | One-off validation scratch script with zero references. | Recoverable via `legacy-strategy-v1` |

## Retained Legacy Modules (Active Callers / Tests)

The following legacy modules remain in the tree because they still have active callers in `backend/jobs.py`, `backend/strategy/exit_engine.py`, `backend/strategy/shadow_tracker.py`, or existing regression tests (`test_phase6_dual_engine_breakeven.py`, `test_phase_alignment_and_calendar.py`), and are gated off at runtime when `ACTIVE_STRATEGY=none` or `S1_sma8m_vol6_inverse_vol_core6`:

- `backend/strategy/universe_filter.py`
- `backend/strategy/entry_engine.py`
- `backend/strategy/mean_reversion_engine.py`
