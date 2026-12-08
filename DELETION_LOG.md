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

## V2 Rebuild Deletions (Recoverable via `pre-rebuild-v2`)

All files removed during the V2 rebuild remain recoverable via:

```bash
git show pre-rebuild-v2:<path>
```

| Path | Reason | Replacement |
| :--- | :--- | :--- |
| `backend/strategy/scoring_engine.py` | Legacy 11-component stock scorer (0/11 predictive). | `backend/strategy/tiered_strategy.py` |
| `backend/strategy/universe_filter.py` | Legacy stock-screener filter. | `backend/strategy/universe_map.py` |
| `backend/strategy/entry_engine.py` | Legacy intraday breakout entry engine. | `backend/strategy/executor.py` |
| `backend/strategy/exit_engine.py` | Legacy short-hold exit engine. | `backend/strategy/executor.py` + `PendingExitIntent` |
| `backend/strategy/mean_reversion_engine.py` | Unreferenced legacy mean-reversion sleeve. | Retired |
| `backend/strategy/rebalance_engine.py` | Two-step manual approval proposal engine. | `backend/strategy/executor.py` (fully automated) |
| `run_scan.py` | Legacy CLI scanner entrypoint. | Retired |
| `frontend/components/AIAnalysisTab.tsx` | Legacy AI stock picks & scan candidate UI. | Removed (read-only monitoring in `PortfolioTab.tsx`) |
| `backend/tests/test_phase2_market_state.py` … `test_phase_alignment_and_calendar.py` (8 files) | Tests exclusively covering deleted legacy scan/score/approval modules. | `backend/tests/test_v2_core.py`, `backend/tests/test_v2_execution_and_gates.py` |
| Legacy DB tables (`ai_picks`, `scan_results`, `shadow_evaluations`) | Archived & dropped via explicit SQL migration (never dropped silently). | `backend/migrations/001_retire_legacy_tables.sql` |
