# ADR 0002: Switch to `S06_gem_plus_gold` (Amendment A3) and Prune Superseded Code

Status: accepted (2026-12-08). Recovery tag prior to cleanup: `pre-s06-cleanup`.

## Context
Both `T1_growth_defensive_v1` (−1.0% CAGR, −0.38 Sharpe) and Amendment A2 `T1_growth_defensive_v2` (4.8% CAGR, 0.30 OOS Sharpe) failed the pre-registered promotion gate (OOS Sharpe ≥ 0.50, Max DD < 40%, MC 95th-pct DD < 45%). In the 16-strategy spectrum benchmark (`benchmark_results_v3/STRATEGIES_16_REPORT.md`), `S06_gem_plus_gold` (Global Dual Momentum + Gold) passed all promotion gates cleanly at US$5,000 capital with whole-share IBKR costs.

## Decisions
1. **Production Strategy (`S06_gem_plus_gold`)**: Replace `TieredTrendStrategy` (Sleeve A/B) with `GemGoldStrategy` (`backend/strategy/gem_gold_strategy.py`).
   - 5 Risk-On slots (`SPY, QQQ, EFA, EEM, GLD`) + 2 Safe-Haven slots (`IEF`, `BIL`), mapped to ASX/UCITS equivalents ≥ US$60k via `universe_map.py`.
   - Monthly rebalance on the first trading day of each month (evaluated on prior month-end close via zero-look-ahead `DataView`): require `252d return > cash hurdle` AND `close > 200d SMA`, rank by `0.5 * 126d + 0.5 * 252d`, hold Top 2 at 50% each; unfilled slots route to `IEF` (> 200d SMA) else `BIL`.
   - Keep `DrawdownBreaker` (L1 15% / L2 25% / L3 40%) active daily; it preserved **Gate: PASSED** while reducing Monte Carlo 95th-pct DD from 44.5% to 43.4% (9.0% CAGR, 12.5% OOS CAGR, −23.6% Max DD, 0.70 OOS Sharpe).
   - **Disable 6.0× ATR(20) catastrophe stop** (`use_catastrophe_stop=False`): A3 ablation showed adding the 6× ATR stop degraded CAGR (7.7% vs 9.0%) and pushed MC 95th-pct DD above the 45% gate (46.1%).
2. **Tier 2 Scaffolding**: Retain lightweight `tiers.py` (25 LOC) and `tier2_sleeves.py` (88 LOC) as runtime-gated stubs for future $50k+ Sleeve C / $100k+ Sleeve D expansion; no dead Tier-2 execution code ships at Tier 1.
3. **Aggressive Pruning**: Remove superseded backend modules (`tiered_strategy.py`, `candidates.py`, `baselines.py`, `sector_map.py`, `market_state.py`, `risk_engine.py`, `ai_layer.py`, and legacy benchmark scripts) and simplify `SettingsTab.tsx` / `PortfolioTab.tsx` to S06 monitoring + 7-slot trend/momentum table + Promotion Gate + Kill Switch.

## Consequences
- Backtest promotion gate now **PASSES** (`v2_a3_results.json`), so the bot is armed in paper mode (`S06_gem_plus_gold`) ready for its 8-week / ≥2-rebalance automatic live promotion run.
- All deleted files remain recoverable via `git show pre-s06-cleanup:<path>`.
