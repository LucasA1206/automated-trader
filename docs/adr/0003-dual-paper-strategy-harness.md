# ADR 0003: Dual-Strategy Paper Testing Harness (`trader_skill_weekly` + `tauric_agents`) and Removal of `S06_gem_plus_gold`

Status: accepted (2026-12-10). Pre-change recovery tag: `pre-dual-paper-v3`.

## Context
The owner wants to paper-test two independent automated strategies simultaneously on the IBKR paper account while leaving the live account untouched:
1. **Strategy 1 (`trader_skill_weekly`)**: Weekly pre-open NASDAQ scan using vendored `jakeschincariol/trader-skill` scripts + Gemini (`GEMINI_API_KEY`) paired with the restored 5-minute legacy exit monitor (`exit_engine.py` + `mean_reversion_engine.py`), with all 4 documented exit caveats fixed.
2. **Strategy 2 (`tauric_agents`)**: Fully automated `TauricResearch/TradingAgents` / `https://api.tauric.ai` client (`TAURIC_API_KEY`, backend-only) with strict rate limiting and a 90% credit-budget circuit breaker (3,000 data credits, 7,000 AI credits).

At the same time, all `S06_gem_plus_gold` strategy logic, promotion gates, allocation rules, and banners are retired cleanly.

## Decisions
1. **DB-Tracked $50,000 USD Virtual Paper Sub-Accounts (`paper_accounts.py`)**:
   - Each paper strategy starts at `US$50,000.00` virtual equity tracked strictly in DB (`Trade.strategy_id` + `StrategyAccountSnapshot`), never pulling the shared IBKR paper account's combined `NetLiquidation`.
   - No global cap on total IBKR positions across both paper strategies.
   - **Shared-ticker isolation**: `cancel_strategy_stop_order()` cancels only that trade's `stop_order_id` if the other strategy also holds the same ticker, and exits sell only that strategy's DB share lot.
2. **Restored Exit Engine Caveat Fixes**:
   - `urgency == "next_open"` (`ma_trend_break`, `time_exit_hard`) persists `PendingExitIntent(scheduled_for_next_open=True)` and waits until the next session open.
   - `1.5R` partial exit preserves `>= entry * 1.002` breakeven cushion.
   - `partial_exit` gates on `market_open` and uses marketable limit orders.
   - Level 3 flatten invokes `liquidate_strategy_positions` cleanly.
3. **Tauric API Integration & Credit Safety (`tauric_strategy.py`)**:
   - Verified against live `https://api.tauric.ai/openapi.json`: uses `GET /v1/securities/{symbol}/thesis`, `GET /v1/securities/{symbol}/technicals`, and `POST /v1/chat/completions` (`model="tauric"`, `max_tokens=280`).
   - Paced at ≤20 req/min (under 60 req/min limit), logged in `TauricCreditLedger`, hard-paused at ≥90% of either 3,000 data credits or 7,000 AI credits (exits/stops never blocked).
4. **Honest Backtest Scope (`benchmark_results_v3/DUAL_PAPER_BACKTEST.md`)**:
   - Backtested Strategy 1's deterministic quantitative core (`2008–2026`, `$5k` & `$50k`, 0.10% slippage, IBKR fixed commission). Live LLM synthesis of 13F/PTR/news (Strategy 1) and Tauric multi-agent debates (Strategy 2) cannot be faithfully replayed back to 2008 without look-ahead bias and are validated via the forward paper run.
5. **Retired `S06_gem_plus_gold` & Promotion Gate**:
   - Deleted `gem_gold_strategy.py`, `promotion_gate.py`, `executor.py`, `universe_map.py`, `tiers.py`, `tier2_sleeves.py`, and all S06/promotion UI; added `POST /api/paper/liquidate-legacy-s06` to sell any leftover S06 paper holdings on IBKR.

## Consequences
- Frontend presents separate **Paper Screen** (2 virtual `$50k` tabs) and **Live Screen** (unchanged IBKR live monitoring).
- `TAURIC_API_KEY` must be configured only in Railway backend env / local `.env` (never Vercel / `NEXT_PUBLIC_*`).
