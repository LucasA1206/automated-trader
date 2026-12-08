# Graph Report - automated-trader  (2026-12-08)

## Corpus Check
- 108 files · ~99,361 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 15 file(s) not represented in the graph (top: (none) 6, .csv 4, .css 2)

## Summary
- 1351 nodes · 3020 edges · 123 communities (63 shown, 60 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 229 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `8599653b`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- test_v2_execution_and_gates.py
- IBKRClient
- ai_layer.py
- reconciliation.py
- weekly_report.py
- login
- Batch OHLCV Downloader & Cache
- Docker Infrastructure & Compose
- DataView
- auth.py
- typing
- fetch_next_earnings_date
- test_phase1_harness.py
- Market Breadth & Sector Leadership
- log_event
- API Alpha & System Logs Endpoints
- broker_actions.py
- Backtest Engine & Historical Simulation
- executor.py
- RiskEngine
- fetch_ohlcv
- Trailing Breakeven Stop Tests
- candidates.py
- json
- FredProvider
- MarketDataProvider
- DrawdownBreaker
- page.tsx
- check_market_linked_exit_trigger
- pandas
- fetch_spy_regime
- Portfolio Metrics & Settings API
- get_setting
- market_calendar.py
- tiered_strategy.py
- data_layer.py
- run_all.py
- 3. Diagnostic Tests (T1–T10)
- HTTP Resiliency & Retries
- Next.js Environment Declarations
- Sidebar.tsx
- Strategy Package Metadata
- json
- api_server.py
- Position Sizing & Risk Docs
- test_ibkr_order_cleanup.py
- test_v2_core.py
- Frontend Agent Guidelines
- Claude Assistant Prompt Spec
- File SVG Icon Asset
- Globe SVG Icon Asset
- Next.js SVG Logo Asset
- Vercel SVG Logo Asset
- Window SVG Icon Asset
- Blitz Trader Repository Overview
- Claude Module
- File Module
- Globe Module
- Next Module
- Vercel Module
- Window Module
- Readme Module
- Readme Module
- Architecture Deepening & Cleanup Spec
- layout.tsx
- numpy
- universe_map.py
- data_loader.py
- _run_60_40
- sector_map.py
- main
- run_v2.py
- 3. Pre-Registered Candidates & Grids (<= 24 Variants Each)
- validate_for_rebalance
- ProviderChain
- Blitz Trader — Design System (`Operate` Mode)
- Blitz Trader — Product Context
- fetch_vix
- Blitz Trader Domain Glossary
- AuthContext.tsx
- scripts
- Phase 2 Strategy Decision Report
- _finnhub_get
- V2 Amendment A2 Backtest (`T1_growth_defensive_v2`) — Gate: **FAILED**
- trader.py
- test_regime_failsafe.py
- Live Database Export & T10 Reconciliation Report
- select_tier
- ADR 0001: Rebuild as a fully automated, capital-tiered systematic trader
- TimeoutHTTPAdapter
- V2 Tier-1 backtest: Sleeve A + B, pre-registered parameters (PREREGISTRATION_V2.md + A1)
- Deletion Log (Phase 5)
- Pre-Registration V2 (LOCKED before any V2 backtest is run)

## God Nodes (most connected - your core abstractions)
1. `DataView` - 86 edges
2. `PortfolioState` - 67 edges
3. `TargetPortfolio` - 55 edges
4. `IBKRClient` - 48 edges
5. `get_setting()` - 31 edges
6. `main()` - 26 edges
7. `HarnessEngine` - 24 edges
8. `TieredTrendStrategy` - 23 edges
9. `main()` - 22 edges
10. `generate_weekly_report()` - 22 edges

## Surprising Connections (you probably didn't know these)
- `V2 Rebuild Deletions (Recoverable via `pre-rebuild-v2`)` --references--> `PendingExitIntent`  [INFERRED]
  DELETION_LOG.md → backend/models.py
- `Decisions` --references--> `ProviderChain`  [INFERRED]
  docs/adr/0001-capital-tiered-automated-trader.md → backend/strategy/data_providers.py
- `1. Entry Points` --references--> `AutomatedExecutor`  [INFERRED]
  ARCHITECTURE_CURRENT.md → backend/strategy/executor.py
- `Language` --references--> `AutomatedExecutor`  [INFERRED]
  GLOSSARY.md → backend/strategy/executor.py
- `Decisions` --references--> `HarnessEngine`  [INFERRED]
  docs/adr/0001-capital-tiered-automated-trader.md → backend/strategy/harness.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Systematic Trading Bot Core Strategy Pipeline** — systematic_trading_bot_blueprint_momentum_swing_trading, systematic_trading_bot_blueprint_market_regime_filter, systematic_trading_bot_blueprint_gap_down_veto, systematic_trading_bot_blueprint_position_sizing_risk, systematic_trading_bot_blueprint_atr_exit_engine [EXTRACTED 0.95]

## Communities (123 total, 60 thin omitted)

### Community 0 - "test_v2_execution_and_gates.py"
Cohesion: 0.11
Nodes (10): AutomatedExecutor, ensure_protective_stops(), _bars_all_up(), FakeIBKR, test_ensure_protective_stops_skips_cash_etf(), test_executor_idempotency_prevents_duplicate_orders(), test_executor_skips_and_alerts_on_stale_data(), test_kill_switch_flattens_and_halts_executor() (+2 more)

### Community 1 - "IBKRClient"
Cohesion: 0.05
Nodes (6): start_persistent_keepalive(), _fetch_ohlcv_ibkr(), IBKRClient, _loop(), round_to_tick(), safe_float()

### Community 2 - "ai_layer.py"
Cohesion: 0.14
Nodes (9): analyze_candidate(), analyze_candidates_batch(), _build_analysis_prompt(), _call_crosscheck(), _call_gemini(), _extract_json_from_response(), _fetch_news_summaries(), _get_crosscheck_config() (+1 more)

### Community 3 - "reconciliation.py"
Cohesion: 0.25
Nodes (4): DataHealthCheck, classify_stop_coverage(), reconcile_broker_state(), ReconciliationReport

### Community 4 - "weekly_report.py"
Cohesion: 0.12
Nodes (12): get_active_baseline(), get_system_config(), classify_market_tier(), _bucket_stats(), compute_ai_advisory_summary(), _confidence_bucket(), _entry_time_bucket(), _fetch_spy_period_return() (+4 more)

### Community 5 - "login"
Cohesion: 0.09
Nodes (11): login(), logout(), reset_kill_switch(), reset_pnl_history(), trigger_snapshot(), trigger_weekly_report(), clear_auth_cookie(), create_access_token() (+3 more)

### Community 6 - "Batch OHLCV Downloader & Cache"
Cohesion: 0.11
Nodes (23): eslintConfig, devDependencies, babel-plugin-react-compiler@1.0.0, eslint@^9, eslint-config-next@^16.4.6, tailwindcss@^4, @tailwindcss/postcss@^4, @types/node@^20 (+15 more)

### Community 8 - "Docker Infrastructure & Compose"
Cohesion: 0.08
Nodes (3): compute_regime_status(), _is_valid_spy_dict(), TestRegimeFailSafe

### Community 9 - "DataView"
Cohesion: 0.19
Nodes (28): _above_sma(), _close(), _inv_vol_weights(), _last(), _norm_with_cash(), _ret(), _rsi(), S01_CashBondTrend (+20 more)

### Community 10 - "auth.py"
Cohesion: 0.06
Nodes (9): decode_token(), hash_password(), require_admin(), require_auth(), resolve_login_mode(), validate_credentials(), verify_password(), init_db() (+1 more)

### Community 11 - "typing"
Cohesion: 0.07
Nodes (9): calculate_beta_scalar(), check_gap_down_veto(), check_sector_leadership(), check_spy_intraday_confirmation(), compute_earnings_season_density(), compute_empirical_beta(), get_latest_breadth(), rank_sectors_by_leadership() (+1 more)

### Community 12 - "fetch_next_earnings_date"
Cohesion: 0.22
Nodes (5): fetch_economic_calendar(), fetch_next_earnings_date(), _is_cache_fresh(), is_economic_blackout_day(), is_near_earnings()

### Community 13 - "test_phase1_harness.py"
Cohesion: 0.08
Nodes (18): block_bootstrap_daily_returns(), bootstrap_trades_compounded(), detect_price_outliers(), evaluate_bar_stop_and_target(), HarnessEngine, StopFillResult, verify_truncation_invariance(), ibkr_fixed_commission() (+10 more)

### Community 14 - "Market Breadth & Sector Leadership"
Cohesion: 0.06
Nodes (33): build, command, depends_on, environment, ports, restart, volumes, context (+25 more)

### Community 16 - "log_event"
Cohesion: 0.11
Nodes (11): log_event(), SystemAlert, acknowledge_alert(), emit_alert(), is_dq_critical_paused(), resolve_alert_by_key(), log_circuit_breaker(), log_no_trade_day() (+3 more)

### Community 17 - "API Alpha & System Logs Endpoints"
Cohesion: 0.11
Nodes (4): rate_limit_endpoint(), dependency(), RateLimiter, SecurityHeadersMiddleware

### Community 18 - "broker_actions.py"
Cohesion: 0.20
Nodes (4): close_position_on_broker(), liquidate_all_positions(), liquidate_single_position(), TestBrokerActions

### Community 19 - "Backtest Engine & Historical Simulation"
Cohesion: 0.09
Nodes (9): AccountSnapshot, AIPick, ScanResult, Setting, ShadowEvaluation, Trade, TradeJournalEntry, WeeklyReport (+1 more)

### Community 20 - "executor.py"
Cohesion: 0.14
Nodes (11): DeRiskEvent, DeRiskState, PendingExitIntent, enqueue_pending_exit(), execute_pending_exits(), _is_key_executed(), _load_json_setting(), _mark_key_executed() (+3 more)

### Community 22 - "fetch_ohlcv"
Cohesion: 0.18
Nodes (7): fetch_ohlcv(), fetch_ohlcv_batch(), _download_chunk(), prime_ohlcv_cache(), _retry(), _rotate_yf_session(), _sanity_check_ohlcv()

### Community 23 - "Trailing Breakeven Stop Tests"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 25 - "candidates.py"
Cohesion: 0.10
Nodes (11): _atr(), _atr20(), _blend_3_6_12(), _ewma_vol(), _ret_over(), S1TrendDualMomentumStrategy, S2SectorFactorRotationStrategy, S3SlowStockMomentumStrategy (+3 more)

### Community 27 - "json"
Cohesion: 0.18
Nodes (9): set_setting(), log_scan_result(), log_trade_event(), attempt_auto_promotion(), evaluate_promotion_gate(), GateCheck, _load_backtest_gate(), PromotionEvaluation (+1 more)

### Community 28 - "FredProvider"
Cohesion: 0.17
Nodes (6): FredProvider, get_cash_hurdle(), test_cash_hurdle_none_available(), test_fred_down_falls_back_to_etf_and_does_not_leak_key(), test_fred_no_key_never_calls_network(), test_fred_parses_and_caches()

### Community 29 - "MarketDataProvider"
Cohesion: 0.15
Nodes (6): AlpacaProvider, IBKRProvider, MarketDataProvider, _rest_get_json(), TiingoProvider, YahooFinanceProvider

### Community 30 - "DrawdownBreaker"
Cohesion: 0.22
Nodes (6): BreakerModifiers, DrawdownBreaker, modifiers_for(), test_breaker_deescalates_after_cooloff_and_trend_only(), test_breaker_escalates_monotonically_and_flattens(), test_breaker_state_roundtrip_and_bad_input()

### Community 31 - "page.tsx"
Cohesion: 0.15
Nodes (16): Home(), tabTitles, useAuth(), LoginPage(), AuthFetch, Props, SettingsTab(), Sidebar() (+8 more)

### Community 34 - "pandas"
Cohesion: 0.17
Nodes (12): _rsi2(), run_b1_spy_buy_hold(), run_b2_spy_sma200(), run_b3_faber_taa(), run_b4_dual_momentum(), run_b5_mom12_1(), run_b7_spy_qqq_mean_reversion(), run_b8_cash_tbill() (+4 more)

### Community 35 - "fetch_spy_regime"
Cohesion: 0.20
Nodes (4): estimate_vwap(), _fetch(), fetch_spy_regime(), fetch_spy_returns()

### Community 36 - "Portfolio Metrics & Settings API"
Cohesion: 0.22
Nodes (10): Account, AuthFetch, DailyPnlPoint, ExchangeRateData, fmt(), fmtSigned(), PnlHistory, PortfolioData (+2 more)

### Community 37 - "get_setting"
Cohesion: 0.12
Nodes (13): force_paper_test_rebalance(), _j(), get_setting(), _is_execution_allowed(), is_market_open(), job_daily_reconciliation(), job_eod_snapshot(), job_market_open_execution() (+5 more)

### Community 38 - "market_calendar.py"
Cohesion: 0.17
Nodes (9): _easter_sunday(), get_nyse_early_closes(), get_nyse_holidays(), get_session_info(), is_nyse_market_open(), _last_weekday_of_month(), _nth_weekday_of_month(), _observed_date() (+1 more)

### Community 39 - "tiered_strategy.py"
Cohesion: 0.22
Nodes (3): etf_cash_return(), _realised_vol(), _sma()

### Community 40 - "data_layer.py"
Cohesion: 0.10
Nodes (7): clear_all_caches(), fetch_fundamentals(), fetch_fundamentals_batch(), fetch_sector_etf_returns(), get_cache_stats(), reset_yfinance_block(), resolve_gics_sector()

### Community 41 - "run_all.py"
Cohesion: 0.16
Nodes (10): _bootstrap_ci(), compute_consistency(), compute_core_metrics(), compute_market_dependence(), _compute_beta_hedged(), _compute_vol_targeted(), _git_hash(), main() (+2 more)

### Community 42 - "3. Diagnostic Tests (T1–T10)"
Cohesion: 0.13
Nodes (14): 1. Data & Assumptions, 2. Bot vs Benchmarks (B1–B8), 3. Diagnostic Tests (T1–T10), 4. Limitations & Skipped Tests, B6 Random-Selection Baseline (1,000 sims), Blitz Trader Benchmark & Diagnostic Report, T1 Core Performance (n=2037), T2 Market Dependence (+6 more)

### Community 43 - "HTTP Resiliency & Retries"
Cohesion: 0.47
Nodes (5): AuthFetch, fmt(), fmtSigned(), TradeHistoryTab(), TradeItem

### Community 44 - "Next.js Environment Declarations"
Cohesion: 0.33
Nodes (6): ATR-Based Trailing Stop & Profit Targets, Dual-Model AI Review Layer (Gemini & DeepSeek), Gap-Down Veto Circuit Breaker, Market Regime Filter (SPY 200 SMA & VIX), Momentum Swing Trading Strategy, Sector Relative Strength Filter

### Community 45 - "Sidebar.tsx"
Cohesion: 0.23
Nodes (9): NavItemDef, navItems, Props, apiRequest(), ApiRequestError, AuthFetchFn, GateMode, Tab (+1 more)

### Community 47 - "json"
Cohesion: 0.17
Nodes (6): build_survivorship_free_stock_sample(), _fetch_pair(), fetch_eodhd_eod(), _is_special_symbol(), _git_hash(), main()

### Community 48 - "api_server.py"
Cohesion: 0.06
Nodes (27): activate_kill_switch(), _build_margin_upgrade_alert(), exchange_rate(), get_alpha_analysis(), get_fx_rate(), get_logs(), get_pnl_history(), get_portfolio() (+19 more)

### Community 52 - "test_v2_core.py"
Cohesion: 0.42
Nodes (9): TieredTrendStrategy, _ps(), _series(), test_strategy_downtrend_goes_to_tbill(), test_strategy_l2_breaker_means_no_growth_and_l3_flattens(), test_strategy_mid_month_exit_by_rule_when_trend_breaks_and_no_new_buys(), test_strategy_rebalance_day_allocates_sleeves_and_sums_to_one(), test_tier_selection() (+1 more)

### Community 71 - "Architecture Deepening & Cleanup Spec"
Cohesion: 0.50
Nodes (3): Architecture Deepening & Cleanup Spec, Goal, Scope

### Community 72 - "layout.tsx"
Cohesion: 0.25
Nodes (8): dependencies, next@^16.4.6, react@19.2.4, react-dom@19.2.4, recharts@^3.8.1, next, react-dom, recharts

### Community 73 - "numpy"
Cohesion: 0.23
Nodes (6): _adx(), _compute_score_matrix(), prepare_simulation_context(), _rsi(), run_bot_simulation(), _wilder_atr()

### Community 74 - "universe_map.py"
Cohesion: 0.23
Nodes (8): choose_domain(), DomainDecision, Instrument, resolve(), test_universe_hysteresis(), test_universe_stays_us_below_threshold(), test_universe_switch_blocked_when_untradable_or_unverified(), test_universe_switch_only_on_rebalance_day()

### Community 75 - "data_loader.py"
Cohesion: 0.17
Nodes (6): _ensure_cache_dir(), fetch_liquid_us_universe(), fetch_yahoo_daily(), load_all_market_data(), _api_key(), fetch_eodhd_symbol_list()

### Community 76 - "_run_60_40"
Cohesion: 0.40
Nodes (3): _monthly_rebalance_dates(), _run_60_40(), generate_targets()

### Community 77 - "sector_map.py"
Cohesion: 0.22
Nodes (3): build_sector_map(), sic_to_gics_sector(), validate_sector_coverage()

### Community 78 - "main"
Cohesion: 0.27
Nodes (6): benchmarks(), get_rebalance_dates(), load_bars(), main(), metrics(), monthly_table()

### Community 79 - "run_v2.py"
Cohesion: 0.33
Nodes (6): benchmarks(), load(), main(), metrics(), monthly_table(), run()

### Community 80 - "3. Pre-Registered Candidates & Grids (<= 24 Variants Each)"
Cohesion: 0.20
Nodes (9): 1. Cost Scenarios & Capital Rules, 2. Evaluation Periods & Locked Holdout, 3. Pre-Registered Candidates & Grids (<= 24 Variants Each), 4. Qualification Gates (at `>= 0.10%` per-side slippage), S1: Low-Turnover ETF Trend & Dual-Momentum Blend with Vol Targeting, S2: Monthly Sector & Factor ETF Momentum Rotation, S3: Slow Single-Stock Momentum (Survivorship-Free Data), S4: Control — Existing Entries with Long Holds (+1 more)

### Community 81 - "validate_for_rebalance"
Cohesion: 0.22
Nodes (6): validate_for_rebalance(), ValidationResult, _bars(), test_validation_corroborated_move_allowed(), test_validation_fails_closed(), test_validation_passes_clean_data()

### Community 82 - "ProviderChain"
Cohesion: 0.16
Nodes (9): 1. Entry Points, 2. V2 Strategy, Risk & Data Architecture, 3. Frontend, Current System Architecture (V2 Automated Systematic Trader), get_provider_chain(), ProviderChain, _P, test_provider_chain_order_and_fallback() (+1 more)

### Community 83 - "Blitz Trader — Design System (`Operate` Mode)"
Cohesion: 0.50
Nodes (3): Aesthetic & Hierarchy, Blitz Trader — Design System (`Operate` Mode), Tokens & Accessibility Floor

### Community 84 - "Blitz Trader — Product Context"
Cohesion: 0.50
Nodes (3): Blitz Trader — Product Context, Core Surfaces, Purpose

### Community 91 - "AuthContext.tsx"
Cohesion: 0.28
Nodes (6): metadata, RootLayout(), viewport, AuthContext, AuthContextValue, AuthProvider()

### Community 92 - "scripts"
Cohesion: 0.33
Nodes (6): scripts, build, dev, lint, start, typecheck

### Community 93 - "Phase 2 Strategy Decision Report"
Cohesion: 0.33
Nodes (5): 1. Qualification Gate Summary (72 Pre-Registered Variants + S4 Control), 2. Top Variant per Family vs Controls (0.10% Slippage + IBKR Fixed), 3. Survivorship Bias Quantification (S3 PIT vs Survivors-Only), 4. Recommendation, Phase 2 Strategy Decision Report

### Community 94 - "_finnhub_get"
Cohesion: 0.29
Nodes (5): _fetch(), _fetch(), _finnhub_get(), _finnhub_rate_check(), _get_finnhub_api_key()

### Community 95 - "V2 Amendment A2 Backtest (`T1_growth_defensive_v2`) — Gate: **FAILED**"
Cohesion: 0.25
Nodes (7): Monte Carlo (2,000 block-bootstrap sims): median max DD 25.1%, 95th pct 41.3%., Monthly returns (%), Periods (Strategy vs Benchmarks), Sensitivity (full grid), Slippage grid, Take-profit comparison (OOS 2017+), V2 Amendment A2 Backtest (`T1_growth_defensive_v2`) — Gate: **FAILED**

### Community 105 - "ADR 0001: Rebuild as a fully automated, capital-tiered systematic trader"
Cohesion: 0.40
Nodes (4): ADR 0001: Rebuild as a fully automated, capital-tiered systematic trader, Consequences / known gaps (honest), Context, Decisions

### Community 107 - "V2 Tier-1 backtest: Sleeve A + B, pre-registered parameters (PREREGISTRATION_V2.md + A1)"
Cohesion: 0.50
Nodes (3): V2 Tier-1 backtest: Sleeve A + B, pre-registered parameters (PREREGISTRATION_V2.md + A1), What this means, Why it fails (diagnosis, not a fix)

## Knowledge Gaps
- **22 isolated node(s):** `ATR-Based Trailing Stop & Profit Targets`, `Dual-Model AI Review Layer (Gemini & DeepSeek)`, `Gap-Down Veto Circuit Breaker`, `Sector Relative Strength Filter`, `IB Gateway Headless Docker` (+17 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 612 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **60 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `IBKRClient` connect `IBKRClient` to `trader.py`, `get_setting`, `data_layer.py`, `api_server.py`, `ProviderChain`, `broker_actions.py`, `test_ibkr_order_cleanup.py`?**
  _High betweenness centrality (0.063) - this node is a cross-community bridge._
- **Are the 37 inferred relationships involving `DataView` (e.g. with `_above_sma()` and `_atr()`) actually correct?**
  _`DataView` has 37 INFERRED edges - model-reasoned connections that need verification._
- **What connects `ATR-Based Trailing Stop & Profit Targets`, `Dual-Model AI Review Layer (Gemini & DeepSeek)`, `Gap-Down Veto Circuit Breaker` to the rest of the system?**
  _22 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `test_v2_execution_and_gates.py` be split into smaller, more focused modules?**
  _Cohesion score 0.1111111111111111 - nodes in this community are weakly interconnected._
- **Why does `DataView` connect `DataView` to `test_v2_execution_and_gates.py`, `tiered_strategy.py`, `_run_60_40`, `test_phase1_harness.py`, `json`, `executor.py`, `test_v2_core.py`, `.__init__`, `candidates.py`?**
  _High betweenness centrality (0.053) - this node is a cross-community bridge._
- **Are the 28 inferred relationships involving `PortfolioState` (e.g. with `S01_CashBondTrend` and `S02_AllWeatherRP`) actually correct?**
  _`PortfolioState` has 28 INFERRED edges - model-reasoned connections that need verification._
- **Should `IBKRClient` be split into smaller, more focused modules?**
  _Cohesion score 0.05009920634920635 - nodes in this community are weakly interconnected._