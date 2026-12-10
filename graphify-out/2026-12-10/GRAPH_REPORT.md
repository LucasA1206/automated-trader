# Graph Report - automated-trader  (2026-12-08)

## Corpus Check
- 99 files · ~87,267 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 18 file(s) not represented in the graph (top: .csv 7, (none) 6, .css 2)

## Summary
- 1180 nodes · 2458 edges · 133 communities (58 shown, 75 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 191 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `c6280f3f`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- test_v2_execution_and_gates.py
- IBKRClient
- IBKRClient
- reconciliation.py
- weekly_report.py
- auth.py
- Batch OHLCV Downloader & Cache
- database.py
- DataView
- TestSecurityHardening
- executor.py
- fetch_next_earnings_date
- harness.py
- Market Breadth & Sector Leadership
- log_event
- API Alpha & System Logs Endpoints
- broker_actions.py
- Backtest Engine & Historical Simulation
- .run_cycle
- log_event
- fetch_ohlcv
- Trailing Breakeven Stop Tests
- .run
- GemGoldStrategy
- json
- FredProvider
- MarketDataProvider
- DrawdownBreaker
- page.tsx
- fetch_spy_regime
- get_strategy_status
- get_setting
- market_calendar.py
- data_layer.py
- run_all.py
- 3. Diagnostic Tests (T1–T10)
- 16-Strategy $5k Spectrum Backtest Report (2008–2026)
- Next.js Environment Declarations
- V2 Amendment A3 Backtest (`S06_gem_plus_gold`) — Gate: **PASSED**
- Strategy Package Metadata
- Session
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
- require_auth
- universe_map.py
- data_loader.py
- main
- run_v2.py
- 3. Pre-Registered Candidates & Grids (<= 24 Variants Each)
- validate_for_rebalance
- PendingExitIntent
- Blitz Trader — Design System (`Operate` Mode)
- Blitz Trader — Product Context
- fetch_spy_regime
- Blitz Trader Domain Glossary
- fetch_fundamentals
- Phase 1: Harness Validation Report
- Phase 2 Strategy Decision Report
- _finnhub_get
- V2 Amendment A2 Backtest (`T1_growth_defensive_v2`) — Gate: **FAILED**
- api_server.py
- Live Database Export & T10 Reconciliation Report
- TimeoutHTTPAdapter
- V2 Tier-1 backtest: Sleeve A + B, pre-registered parameters (PREREGISTRATION_V2.md + A1)
- HarnessEngine

## God Nodes (most connected - your core abstractions)
1. `DataView` - 70 edges
2. `PortfolioState` - 49 edges
3. `IBKRClient` - 48 edges
4. `TargetPortfolio` - 44 edges
5. `get_setting()` - 31 edges
6. `HarnessEngine` - 23 edges
7. `generate_weekly_report()` - 21 edges
8. `Trade` - 21 edges
9. `FakeIBKR` - 20 edges
10. `set_setting()` - 20 edges

## Surprising Connections (you probably didn't know these)
- `V2 Rebuild Deletions (Recoverable via `pre-rebuild-v2`)` --references--> `PendingExitIntent`  [INFERRED]
  DELETION_LOG.md → backend/models.py
- `1. Entry Points` --references--> `AutomatedExecutor`  [INFERRED]
  ARCHITECTURE_CURRENT.md → backend/strategy/executor.py
- `S06 Cleanup Deletions (Recoverable via `pre-s06-cleanup`)` --references--> `AutomatedExecutor`  [INFERRED]
  DELETION_LOG.md → backend/strategy/executor.py
- `Language` --references--> `AutomatedExecutor`  [INFERRED]
  GLOSSARY.md → backend/strategy/executor.py
- `1. Entry Points` --references--> `IBKRClient`  [INFERRED]
  ARCHITECTURE_CURRENT.md → backend/trader.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Systematic Trading Bot Core Strategy Pipeline** — systematic_trading_bot_blueprint_momentum_swing_trading, systematic_trading_bot_blueprint_market_regime_filter, systematic_trading_bot_blueprint_gap_down_veto, systematic_trading_bot_blueprint_position_sizing_risk, systematic_trading_bot_blueprint_atr_exit_engine [EXTRACTED 0.95]

## Communities (133 total, 75 thin omitted)

### Community 0 - "test_v2_execution_and_gates.py"
Cohesion: 0.12
Nodes (9): AutomatedExecutor, _bars_all_up(), db(), FakeIBKR, test_executor_idempotency_prevents_duplicate_orders(), test_executor_skips_and_alerts_on_stale_data(), test_kill_switch_flattens_and_halts_executor(), test_pending_exit_queued_when_closed_and_executed_at_open() (+1 more)

### Community 1 - "IBKRClient"
Cohesion: 0.07
Nodes (4): activate_kill_switch(), _fetch_ohlcv_ibkr(), _loop(), safe_float()

### Community 2 - "IBKRClient"
Cohesion: 0.09
Nodes (3): start_persistent_keepalive(), get_ib_port(), IBKRClient

### Community 3 - "reconciliation.py"
Cohesion: 0.20
Nodes (6): DataHealthCheck, classify_stop_coverage(), ensure_protective_stops(), reconcile_broker_state(), ReconciliationReport, test_ensure_protective_stops_skips_cash_etf()

### Community 4 - "weekly_report.py"
Cohesion: 0.11
Nodes (12): ScanResult, get_system_config(), _bucket_stats(), compute_ai_advisory_summary(), _confidence_bucket(), _entry_time_bucket(), _fetch_spy_period_return(), generate_weekly_report() (+4 more)

### Community 5 - "auth.py"
Cohesion: 0.11
Nodes (9): login(), logout(), clear_auth_cookie(), create_access_token(), hash_password(), resolve_login_mode(), set_auth_cookie(), validate_credentials() (+1 more)

### Community 6 - "Batch OHLCV Downloader & Cache"
Cohesion: 0.07
Nodes (37): eslintConfig, dependencies, next@^16.4.6, react@19.2.4, react-dom@19.2.4, recharts@^3.8.1, devDependencies, babel-plugin-react-compiler@1.0.0 (+29 more)

### Community 8 - "database.py"
Cohesion: 0.20
Nodes (3): get_db(), init_db(), Setting

### Community 9 - "DataView"
Cohesion: 0.15
Nodes (29): _above_sma(), _atr(), _close(), _inv_vol_weights(), _last(), _norm_with_cash(), _ret(), _rsi() (+21 more)

### Community 11 - "executor.py"
Cohesion: 0.16
Nodes (3): BreakerModifiers, modifiers_for(), etf_cash_return()

### Community 12 - "fetch_next_earnings_date"
Cohesion: 0.22
Nodes (5): fetch_economic_calendar(), fetch_next_earnings_date(), _is_cache_fresh(), is_economic_blackout_day(), is_near_earnings()

### Community 13 - "harness.py"
Cohesion: 0.17
Nodes (8): block_bootstrap_daily_returns(), bootstrap_trades_compounded(), detect_price_outliers(), evaluate_bar_stop_and_target(), StopFillResult, verify_truncation_invariance(), ibkr_fixed_commission(), 1. Fixes Implemented & Proven by Tests (`backend/tests/test_phase1_harness.py` — 6/6 OK)

### Community 14 - "Market Breadth & Sector Leadership"
Cohesion: 0.06
Nodes (33): build, command, depends_on, environment, ports, restart, volumes, context (+25 more)

### Community 16 - "log_event"
Cohesion: 0.16
Nodes (7): SystemAlert, acknowledge_alert(), emit_alert(), is_dq_critical_paused(), resolve_alert_by_key(), check_tier2_permissions(), Tier2Readiness

### Community 17 - "API Alpha & System Logs Endpoints"
Cohesion: 0.10
Nodes (5): get_client_ip(), rate_limit_endpoint(), dependency(), RateLimiter, SecurityHeadersMiddleware

### Community 18 - "broker_actions.py"
Cohesion: 0.18
Nodes (6): SystemLog, Trade, close_position_on_broker(), liquidate_all_positions(), liquidate_single_position(), TestBrokerActions

### Community 19 - "Backtest Engine & Historical Simulation"
Cohesion: 0.10
Nodes (7): AccountSnapshot, AIPick, DeRiskEvent, DeRiskState, ShadowEvaluation, TradeJournalEntry, WeeklyReport

### Community 20 - ".run_cycle"
Cohesion: 0.27
Nodes (7): execute_pending_exits(), _is_key_executed(), _load_json_setting(), _mark_key_executed(), order_idempotency_key(), _save_json_setting(), _sync_derisk_tables()

### Community 21 - "log_event"
Cohesion: 0.20
Nodes (5): log_event(), log_circuit_breaker(), log_no_trade_day(), log_scan_result(), log_trade_event()

### Community 22 - "fetch_ohlcv"
Cohesion: 0.18
Nodes (7): fetch_ohlcv(), fetch_ohlcv_batch(), _download_chunk(), prime_ohlcv_cache(), _retry(), _rotate_yf_session(), _sanity_check_ohlcv()

### Community 23 - "Trailing Breakeven Stop Tests"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 25 - "GemGoldStrategy"
Cohesion: 0.22
Nodes (4): _atr20(), GemGoldStrategy, _ret_over(), _sma()

### Community 27 - "json"
Cohesion: 0.22
Nodes (8): set_setting(), attempt_auto_promotion(), evaluate_promotion_gate(), GateCheck, _load_backtest_gate(), PromotionEvaluation, trigger_kill_switch(), test_promotion_gate_blocks_then_promotes_when_all_pass()

### Community 28 - "FredProvider"
Cohesion: 0.17
Nodes (5): FredProvider, get_cash_hurdle(), test_cash_hurdle_none_available(), test_fred_down_falls_back_to_etf_and_does_not_leak_key(), test_fred_no_key_never_calls_network()

### Community 29 - "MarketDataProvider"
Cohesion: 0.08
Nodes (15): AlpacaProvider, get_provider_chain(), IBKRProvider, MarketDataProvider, ProviderChain, _rest_get_json(), TiingoProvider, YahooFinanceProvider (+7 more)

### Community 30 - "DrawdownBreaker"
Cohesion: 0.21
Nodes (6): DrawdownBreaker, test_breaker_deescalates_after_cooloff_and_trend_only(), test_breaker_escalates_monotonically_and_flattens(), test_breaker_state_roundtrip_and_bad_input(), Amendments, Pre-Registration V2 (LOCKED before any V2 backtest is run)

### Community 31 - "page.tsx"
Cohesion: 0.06
Nodes (44): metadata, RootLayout(), viewport, Home(), tabTitles, AuthContext, AuthContextValue, AuthProvider() (+36 more)

### Community 35 - "fetch_spy_regime"
Cohesion: 0.29
Nodes (3): estimate_vwap(), _fetch(), fetch_spy_returns()

### Community 36 - "get_strategy_status"
Cohesion: 0.22
Nodes (5): exchange_rate(), get_fx_rate(), get_strategy_status(), _j(), _refresh_fx_rate()

### Community 37 - "get_setting"
Cohesion: 0.12
Nodes (15): force_paper_test_rebalance(), health(), lifespan(), get_setting(), _is_execution_allowed(), is_market_open(), job_daily_reconciliation(), job_eod_snapshot() (+7 more)

### Community 38 - "market_calendar.py"
Cohesion: 0.17
Nodes (9): _easter_sunday(), get_nyse_early_closes(), get_nyse_holidays(), get_session_info(), is_nyse_market_open(), _last_weekday_of_month(), _nth_weekday_of_month(), _observed_date() (+1 more)

### Community 40 - "data_layer.py"
Cohesion: 0.13
Nodes (4): clear_all_caches(), fetch_sector_etf_returns(), get_cache_stats(), reset_yfinance_block()

### Community 41 - "run_all.py"
Cohesion: 0.18
Nodes (5): _bootstrap_ci(), compute_consistency(), compute_core_metrics(), compute_market_dependence(), ibkr_commission()

### Community 42 - "3. Diagnostic Tests (T1–T10)"
Cohesion: 0.13
Nodes (14): 1. Data & Assumptions, 2. Bot vs Benchmarks (B1–B8), 3. Diagnostic Tests (T1–T10), 4. Limitations & Skipped Tests, B6 Random-Selection Baseline (1,000 sims), Blitz Trader Benchmark & Diagnostic Report, T1 Core Performance (n=2037), T2 Market Dependence (+6 more)

### Community 43 - "16-Strategy $5k Spectrum Backtest Report (2008–2026)"
Cohesion: 0.25
Nodes (7): 16-Strategy $5k Spectrum Backtest Report (2008–2026), 1. Master Comparison Table (Primary: 0.10% Slippage), 2. Period Breakdown (CAGR / Max DD), 3. Slippage Sensitivity Grid (CAGR / Max DD), 4. Monte Carlo Block Bootstrap (2,000 sims, 21-day blocks), 5. Monthly Returns (%) — Highest-CAGR Passing Strategy: `S06 S06_gem_plus_gold`, 5. Monthly Returns (%) — Highest-Sharpe Passing Strategy: `S08 S08_core_sat_voltarget`

### Community 44 - "Next.js Environment Declarations"
Cohesion: 0.33
Nodes (6): ATR-Based Trailing Stop & Profit Targets, Dual-Model AI Review Layer (Gemini & DeepSeek), Gap-Down Veto Circuit Breaker, Market Regime Filter (SPY 200 SMA & VIX), Momentum Swing Trading Strategy, Sector Relative Strength Filter

### Community 45 - "V2 Amendment A3 Backtest (`S06_gem_plus_gold`) — Gate: **PASSED**"
Cohesion: 0.25
Nodes (7): Monte Carlo (2,000 block-bootstrap sims, 21d blocks): median max DD 28.6%, 95th pct 43.4% (Gate < 45%)., Monthly returns (%), Periods (Strategy vs Benchmarks), Primary Strategy vs Benchmarks, Slippage Grid (Primary Config), V2 Amendment A3 Backtest (`S06_gem_plus_gold`) — Gate: **PASSED**, Variant Comparison (0.10% Slippage — Breaker & 6× ATR Stop Ablation)

### Community 48 - "Session"
Cohesion: 0.12
Nodes (13): _build_margin_upgrade_alert(), get_alpha_analysis(), get_logs(), get_pnl_history(), get_portfolio(), get_settings(), get_trades(), get_weekly_reports() (+5 more)

### Community 51 - "test_ibkr_order_cleanup.py"
Cohesion: 0.19
Nodes (3): _make_open_trade(), TestIBKROrderCleanup, round_to_tick()

### Community 52 - "test_v2_core.py"
Cohesion: 0.20
Nodes (13): select_tier(), TierPlan, _ps(), _series(), test_fred_parses_and_caches(), test_harness_5pct_no_trade_band_skips_small_trims(), generate_targets(), test_s06_breaker_l1_l2_l3_and_mid_month_hold() (+5 more)

### Community 71 - "Architecture Deepening & Cleanup Spec"
Cohesion: 0.50
Nodes (3): Architecture Deepening & Cleanup Spec, Goal, Scope

### Community 74 - "universe_map.py"
Cohesion: 0.20
Nodes (8): choose_domain(), DomainDecision, Instrument, resolve(), test_universe_hysteresis(), test_universe_stays_us_below_threshold(), test_universe_switch_blocked_when_untradable_or_unverified(), test_universe_switch_only_on_rebalance_day()

### Community 75 - "data_loader.py"
Cohesion: 0.13
Nodes (10): _ensure_cache_dir(), fetch_liquid_us_universe(), fetch_yahoo_daily(), load_all_market_data(), _api_key(), build_survivorship_free_stock_sample(), _fetch_pair(), fetch_eodhd_eod() (+2 more)

### Community 78 - "main"
Cohesion: 0.29
Nodes (6): benchmarks(), get_rebalance_dates(), load_bars(), main(), metrics(), monthly_table()

### Community 79 - "run_v2.py"
Cohesion: 0.22
Nodes (8): benchmarks(), eval_variant(), load(), main(), metrics(), month_end_signal_dates(), monthly_table(), run()

### Community 80 - "3. Pre-Registered Candidates & Grids (<= 24 Variants Each)"
Cohesion: 0.20
Nodes (9): 1. Cost Scenarios & Capital Rules, 2. Evaluation Periods & Locked Holdout, 3. Pre-Registered Candidates & Grids (<= 24 Variants Each), 4. Qualification Gates (at `>= 0.10%` per-side slippage), S1: Low-Turnover ETF Trend & Dual-Momentum Blend with Vol Targeting, S2: Monthly Sector & Factor ETF Momentum Rotation, S3: Slow Single-Stock Momentum (Survivorship-Free Data), S4: Control — Existing Entries with Long Holds (+1 more)

### Community 81 - "validate_for_rebalance"
Cohesion: 0.22
Nodes (6): validate_for_rebalance(), ValidationResult, _bars(), test_validation_corroborated_move_allowed(), test_validation_fails_closed(), test_validation_passes_clean_data()

### Community 82 - "PendingExitIntent"
Cohesion: 0.20
Nodes (6): 1. Entry Points, 2. Strategy, Risk & Data Architecture, 3. Frontend, Current System Architecture (V2 Automated Systematic Trader — `S06_gem_plus_gold`), PendingExitIntent, enqueue_pending_exit()

### Community 83 - "Blitz Trader — Design System (`Operate` Mode)"
Cohesion: 0.50
Nodes (3): Aesthetic & Hierarchy, Blitz Trader — Design System (`Operate` Mode), Tokens & Accessibility Floor

### Community 84 - "Blitz Trader — Product Context"
Cohesion: 0.50
Nodes (3): Blitz Trader — Product Context, Core Surfaces, Purpose

### Community 86 - "fetch_spy_regime"
Cohesion: 0.20
Nodes (5): compute_regime_status(), fetch_spy_regime(), fetch_vix(), _is_valid_spy_dict(), _is_valid_vix_dict()

### Community 91 - "fetch_fundamentals"
Cohesion: 0.33
Nodes (3): fetch_fundamentals(), fetch_fundamentals_batch(), resolve_gics_sector()

### Community 93 - "Phase 2 Strategy Decision Report"
Cohesion: 0.33
Nodes (5): 1. Qualification Gate Summary (72 Pre-Registered Variants + S4 Control), 2. Top Variant per Family vs Controls (0.10% Slippage + IBKR Fixed), 3. Survivorship Bias Quantification (S3 PIT vs Survivors-Only), 4. Recommendation, Phase 2 Strategy Decision Report

### Community 94 - "_finnhub_get"
Cohesion: 0.29
Nodes (5): _fetch(), _fetch(), _finnhub_get(), _finnhub_rate_check(), _get_finnhub_api_key()

### Community 95 - "V2 Amendment A2 Backtest (`T1_growth_defensive_v2`) — Gate: **FAILED**"
Cohesion: 0.25
Nodes (7): Monte Carlo (2,000 block-bootstrap sims): median max DD 25.1%, 95th pct 41.3%., Monthly returns (%), Periods (Strategy vs Benchmarks), Sensitivity (full grid), Slippage grid, Take-profit comparison (OOS 2017+), V2 Amendment A2 Backtest (`T1_growth_defensive_v2`) — Gate: **FAILED**

### Community 98 - "api_server.py"
Cohesion: 0.09
Nodes (9): KillSwitchRequest, LoginRequest, reset_kill_switch(), reset_pnl_history(), SettingsBulkUpdate, SettingUpdate, trigger_snapshot(), trigger_weekly_report() (+1 more)

### Community 107 - "V2 Tier-1 backtest: Sleeve A + B, pre-registered parameters (PREREGISTRATION_V2.md + A1)"
Cohesion: 0.50
Nodes (3): V2 Tier-1 backtest: Sleeve A + B, pre-registered parameters (PREREGISTRATION_V2.md + A1), What this means, Why it fails (diagnosis, not a fix)

### Community 108 - "HarnessEngine"
Cohesion: 0.16
Nodes (9): HarnessEngine, Strategy, Deleted Files, Deletion Log (Phase 5), S06 Cleanup Deletions (Recoverable via `pre-s06-cleanup`), V2 Rebuild Deletions (Recoverable via `pre-rebuild-v2`), Operational Recommendation, Phase Outcomes (+1 more)

## Knowledge Gaps
- **22 isolated node(s):** `ATR-Based Trailing Stop & Profit Targets`, `Dual-Model AI Review Layer (Gemini & DeepSeek)`, `Gap-Down Veto Circuit Breaker`, `Sector Relative Strength Filter`, `IB Gateway Headless Docker` (+17 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 561 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **75 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `IBKRClient` connect `IBKRClient` to `IBKRClient`, `api_server.py`, `get_setting`, `data_layer.py`, `test_security_audit.py`, `Session`, `PendingExitIntent`, `broker_actions.py`, `test_ibkr_order_cleanup.py`?**
  _High betweenness centrality (0.084) - this node is a cross-community bridge._
- **Are the 29 inferred relationships involving `DataView` (e.g. with `_above_sma()` and `_atr()`) actually correct?**
  _`DataView` has 29 INFERRED edges - model-reasoned connections that need verification._
- **What connects `ATR-Based Trailing Stop & Profit Targets`, `Dual-Model AI Review Layer (Gemini & DeepSeek)`, `Gap-Down Veto Circuit Breaker` to the rest of the system?**
  _22 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `test_v2_execution_and_gates.py` be split into smaller, more focused modules?**
  _Cohesion score 0.12333333333333334 - nodes in this community are weakly interconnected._
- **Why does `DataView` connect `DataView` to `executor.py`, `HarnessEngine`, `harness.py`, `16-Strategy $5k Spectrum Backtest Report (2008–2026)`, `.run_cycle`, `test_v2_core.py`, `.run`, `GemGoldStrategy`, `DrawdownBreaker`?**
  _High betweenness centrality (0.041) - this node is a cross-community bridge._
- **Are the 18 inferred relationships involving `PortfolioState` (e.g. with `S01_CashBondTrend` and `S02_AllWeatherRP`) actually correct?**
  _`PortfolioState` has 18 INFERRED edges - model-reasoned connections that need verification._
- **Should `IBKRClient` be split into smaller, more focused modules?**
  _Cohesion score 0.06825396825396825 - nodes in this community are weakly interconnected._