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

## S06 Cleanup Deletions (Recoverable via `pre-s06-cleanup`)

All files removed during the `S06_gem_plus_gold` switch and cleanup remain recoverable via:

```bash
git show pre-s06-cleanup:<path>
```

| Path | Reason | Replacement |
| :--- | :--- | :--- |
| `backend/strategy/tiered_strategy.py` | Superseded `T1_growth_defensive_v2` (failed A2 gate: 4.8% CAGR / 0.30 OOS Sharpe). | `backend/strategy/gem_gold_strategy.py` (`S06_gem_plus_gold`) |
| `backend/strategy/candidates.py` | Old Phase-2 S1–S4 candidates (zero live references). | `gem_gold_strategy.py` |
| `backend/strategy/baselines.py` | Legacy Phase-1 static baselines (inlined S06 A3 baseline in `weekly_report.py`). | `weekly_report.py` |
| `backend/strategy/sector_map.py` | Legacy stock sector map (zero live references). | Retired |
| `backend/strategy/market_state.py` | Legacy scanner regime/breadth/earnings checks (zero live references). | Retired |
| `backend/strategy/risk_engine.py` | Superseded by equity-curve `DrawdownBreaker` + `AutomatedExecutor`. | `breaker.py` + `executor.py` |
| `backend/strategy/ai_layer.py` | Unused Gemini/DeepSeek candidate veto module (zero live references). | Retired |
| `backend/benchmark/run_all.py`, `run_phase2.py`, `run_phase3_admission.py`, `simulator.py`, `benchmarks.py` | Superseded Phase 1–3 benchmark scripts. | `backend/benchmark/run_v2.py` & `run_16_strategies.py` |
| `backend/tests/test_phase2_candidates.py`, `test_regime_failsafe.py` | Tests exclusively covering deleted `candidates.py` and `risk_engine.py`. | `backend/tests/test_v2_core.py`, `test_v2_execution_and_gates.py` |

## Dual Paper Harness Deletions (Recoverable via `pre-dual-paper-v3`)

All files removed when retiring `S06_gem_plus_gold` and promotion gates remain recoverable via:

```bash
git show pre-dual-paper-v3:<path>
```

| Path | Reason | Replacement |
| :--- | :--- | :--- |
| `backend/strategy/gem_gold_strategy.py` | Retired `S06_gem_plus_gold` per Section 5. | `trader_skill_strategy.py` & `tauric_strategy.py` |
| `backend/strategy/promotion_gate.py` | Removed promotion gate flow per Section 5 (Kill Switch moved to `services/broker_actions.py`). | `services/broker_actions.py` |
| `backend/strategy/executor.py` | Retired S06 monthly rebalance executor. | `trader_skill_strategy.py` & `tauric_strategy.py` |
| `backend/strategy/universe_map.py`, `tiers.py`, `tier2_sleeves.py` | S06/Tiered-only universe & tier scaffolding. | Retired |
| `backend/tests/test_v2_core.py`, `test_v2_execution_and_gates.py` | S06 & promotion-gate tests. | `backend/tests/test_dual_paper_strategies.py` |
