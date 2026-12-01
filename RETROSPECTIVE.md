# Strategy Rebuild Retrospective

- **Branch**: `strategy-rebuild` (from tag `legacy-strategy-v1` at `60a4311`)
- **Capital & Pricing**: `$5,400 USD`, IBKR Fixed US Equity pricing (`$0.005/share`, `$1.00` min, `1%` cap), long-only, unleveraged, whole-share sizing.
- **Data**: EODHD Historian API (28 ETFs 2007–2026 + 147 active and 120 delisted US stocks), cached locally under `backend/benchmark/.cache/eodhd/`.

## Phase Outcomes

1. **Phase 0 (`c908b69`)**: Locked `PREREGISTRATION.md` and `ARCHITECTURE_CURRENT.md` before viewing any new strategy results. Documented `T10` live/paper DB export block (`postgres.railway.internal` unreachable locally; local `blitz_trader.db` had 0 trade rows).
2. **Phase 1 (`8c3955d`)**: Replaced the divergent backtest engine with a unified `Strategy` interface (`strategy_base.py`), strictly point-in-time `DataView`, gap-aware stop-first `HarnessEngine`, and compounded Monte Carlo validation (`HARNESS_VALIDATION.md`).
3. **Phase 2 (`e59ff84`)**: Evaluated 72 pre-registered variants across `S1`–`S3` plus `S4` control (`STRATEGY_DECISION.md`):
   - `S1`: **1 / 24** passed (`S1_sma8m_vol6_inverse_vol_core6`, full-period CAGR `3.90%`, Max DD `14.49%`, Sharpe `0.626`, Beta `0.101`, OOS Sharpe `0.935`).
   - `S2`: **0 / 24** passed.
   - `S3`: **0 / 24** passed (survivorship-free PIT evaluation showed `63.47%` Max DD vs `28.14%` survivors-only).
   - `S4` (legacy control): CAGR `-20.97%`, Max DD `99.77%`.
4. **Phase 3 (`94fa3d9`)**: Ran PIT monthly rank IC admission on all 11 legacy scoring components (`phase3_component_admission.json`): **0 / 11** passed. Replaced `WEIGHTS` with plain `momentum_rank` (`100`), set Gemini AI to advisory/logging-only (`proceed=True`, no veto), and added `ai_advisory_summary` to `weekly_report.py`.
5. **Phase 4 (`2503681`)**: Integrated `RebalanceEngine` with `ACTIVE_STRATEGY=none` default, two-step manual approval gate, `IBKRClient.verify_paper_account()` (`DU*` account ID + paper port fail-closed check), `/api/strategy/*` endpoints, and frontend UI controls in `PortfolioTab.tsx`.
6. **Phase 5 (`90c4d34`)**: Removed 6 unreferenced dead files (`DELETION_LOG.md`, all recoverable from `legacy-strategy-v1`), restored and updated `test_feature3_data_quality.py`, updated `GLOSSARY.md` and `.githooks/pre-commit`, and refreshed Graphify (`1,544` nodes, `3,642` edges, `104` communities).

## Operational Recommendation

- Keep `ACTIVE_STRATEGY=none` by default until you explicitly choose to enable `S1_sma8m_vol6_inverse_vol_core6` in paper mode.
- Even with `S1_sma8m_vol6_inverse_vol_core6` selected, all rebalances require manual preview and approval (`pending_approval` -> `Approve & Execute (Paper)`), and broker calls remain locked to `DU*` paper accounts on paper ports.
