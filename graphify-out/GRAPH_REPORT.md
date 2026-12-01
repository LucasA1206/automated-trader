# Graph Report - automated-trader  (2026-12-01)

## Corpus Check
- 110 files · ~114,063 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 11 file(s) not represented in the graph (top: (none) 6, .css 2, .toml 1)

## Summary
- 1544 nodes · 3642 edges · 104 communities (59 shown, 45 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 278 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `25036814`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- _threshold_score
- IBKRClient
- ai_layer.py
- get_system_config
- classify_market_tier
- post
- Batch OHLCV Downloader & Cache
- exit_engine.py
- Docker Infrastructure & Compose
- PortfolioState
- auth.py
- market_state.py
- universe_filter.py
- test_phase1_harness.py
- Market Breadth & Sector Leadership
- FastAPI Routing & FX Conversion
- typing
- API Alpha & System Logs Endpoints
- Trade
- Backtest Engine & Historical Simulation
- derisk_engine.py
- RiskEngine
- fetch_ohlcv_batch
- Trailing Breakeven Stop Tests
- DataView
- candidates.py
- IBKR Liquidation & Order Execution
- scoring_engine.py
- TestPhase2MarketState
- data_providers.py
- Manual Scan & Snapshot Triggers
- page.tsx
- compute_market_breadth
- entry_engine.py
- pandas
- _retry
- Portfolio Metrics & Settings API
- scheduler.py
- market_calendar.py
- Historical AI Analysis Records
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
- test_phase2_candidates.py
- check_market_linked_exit_trigger
- _stage2_check_single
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
- jobs.py
- layout.tsx
- numpy
- score_all_candidates
- data_loader.py
- run_phase2.py
- sector_map.py
- _percentile_rank
- 3. Pre-Registered Candidates & Grids (<= 24 Variants Each)
- ProviderChain
- Blitz Trader — Design System (`Operate` Mode)
- Blitz Trader — Product Context
- ApiHealthTracker
- Blitz Trader Domain Glossary
- SecurityHeadersMiddleware
- scripts
- Phase 2 Strategy Decision Report
- FinnhubProvider
- MassivePolygonProvider
- _compute_gap_history_penalty
- compute_composite_score
- Live Database Export & T10 Reconciliation Report

## God Nodes (most connected - your core abstractions)
1. `IBKRClient` - 57 edges
2. `Trade` - 53 edges
3. `DataView` - 39 edges
4. `PortfolioState` - 36 edges
5. `job_pre_market_scan()` - 34 edges
6. `get_system_config()` - 33 edges
7. `job_exit_monitor()` - 32 edges
8. `generate_weekly_report()` - 32 edges
9. `job_entry_monitor()` - 31 edges
10. `fetch_ohlcv()` - 30 edges

## Surprising Connections (you probably didn't know these)
- `3. Database Schema (`backend/models.py`)` --references--> `DataHealthCheck`  [INFERRED]
  ARCHITECTURE_CURRENT.md → backend/models.py
- `5. Keep vs. Replace Boundary` --references--> `IBKRClient`  [INFERRED]
  ARCHITECTURE_CURRENT.md → backend/trader.py
- `1. Entry Points` --references--> `job_pre_market_scan()`  [INFERRED]
  ARCHITECTURE_CURRENT.md → backend/jobs.py
- `1. Entry Points` --references--> `job_entry_monitor()`  [INFERRED]
  ARCHITECTURE_CURRENT.md → backend/jobs.py
- `1. Entry Points` --references--> `job_exit_monitor()`  [INFERRED]
  ARCHITECTURE_CURRENT.md → backend/jobs.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Systematic Trading Bot Core Strategy Pipeline** — systematic_trading_bot_blueprint_momentum_swing_trading, systematic_trading_bot_blueprint_market_regime_filter, systematic_trading_bot_blueprint_gap_down_veto, systematic_trading_bot_blueprint_position_sizing_risk, systematic_trading_bot_blueprint_atr_exit_engine [EXTRACTED 0.95]

## Communities (104 total, 45 thin omitted)

### Community 0 - "_threshold_score"
Cohesion: 0.12
Nodes (8): score_52w_high_proximity(), score_adx(), score_eps_growth(), score_float(), score_profit_margins(), score_relative_volume(), score_revenue_growth(), _threshold_score()

### Community 1 - "IBKRClient"
Cohesion: 0.05
Nodes (12): job_deferred_sell_single(), job_exit_monitor(), seconds_until_market_open(), start_persistent_keepalive(), _sync_untracked_ibkr_positions(), _make_open_trade(), TestIBKROrderCleanup, get_ib_port() (+4 more)

### Community 2 - "ai_layer.py"
Cohesion: 0.12
Nodes (9): analyze_candidate(), _build_analysis_prompt(), _call_crosscheck(), _call_gemini(), _extract_json_from_response(), _fetch_news_summaries(), _get_crosscheck_config(), _validate_ai_verdict() (+1 more)

### Community 3 - "get_system_config"
Cohesion: 0.13
Nodes (15): DataHealthCheck, emit_alert(), resolve_alert_by_key(), get_system_config(), check_api_health(), check_metric_coverage(), check_price_sanity(), check_regime_inputs() (+7 more)

### Community 5 - "post"
Cohesion: 0.07
Nodes (19): ActiveStrategyUpdate, DeEscalateRequest, login(), LoginRequest, logout(), post_derisk_deescalate(), sell_all_ibkr(), sell_single_stock() (+11 more)

### Community 6 - "Batch OHLCV Downloader & Cache"
Cohesion: 0.11
Nodes (23): eslintConfig, devDependencies, babel-plugin-react-compiler@1.0.0, eslint@^9, eslint-config-next@^16.4.6, tailwindcss@^4, @tailwindcss/postcss@^4, @types/node@^20 (+15 more)

### Community 7 - "exit_engine.py"
Cohesion: 0.12
Nodes (7): check_exit_conditions(), compute_chandelier_trail(), ExitSignal, _get_trading_days_since(), check_mean_reversion_exit(), compute_rsi2(), scan_mean_reversion_candidates()

### Community 8 - "Docker Infrastructure & Compose"
Cohesion: 0.07
Nodes (4): compute_regime_status(), _is_valid_spy_dict(), _is_valid_vix_dict(), TestRegimeFailSafe

### Community 9 - "PortfolioState"
Cohesion: 0.12
Nodes (13): preview_rebalance(), reject_rebalance(), job_monthly_rebalance_preview(), build_live_data_view(), build_strategy(), get_active_strategy_name(), normalize_strategy_name(), RebalanceEngine (+5 more)

### Community 10 - "auth.py"
Cohesion: 0.06
Nodes (11): clear_auth_cookie(), create_access_token(), decode_token(), hash_password(), require_admin(), require_auth(), set_auth_cookie(), validate_credentials() (+3 more)

### Community 11 - "market_state.py"
Cohesion: 0.14
Nodes (6): calculate_beta_scalar(), check_sector_leadership(), compute_empirical_beta(), rank_sectors_by_leadership(), set_latest_breadth(), TestPhase3IntradaySectorBeta

### Community 12 - "universe_filter.py"
Cohesion: 0.12
Nodes (10): fetch_spy_returns(), is_economic_blackout_day(), is_near_earnings(), reset_yfinance_block(), apply_fcf_compound_filter(), apply_relative_strength_threshold(), run_universe_filter(), stage1_price_volume_filter() (+2 more)

### Community 13 - "test_phase1_harness.py"
Cohesion: 0.12
Nodes (11): block_bootstrap_daily_returns(), bootstrap_trades_compounded(), detect_price_outliers(), evaluate_bar_stop_and_target(), StopFillResult, verify_truncation_invariance(), ibkr_fixed_commission(), Strategy (+3 more)

### Community 14 - "Market Breadth & Sector Leadership"
Cohesion: 0.06
Nodes (33): build, command, depends_on, environment, ports, restart, volumes, context (+25 more)

### Community 15 - "FastAPI Routing & FX Conversion"
Cohesion: 0.11
Nodes (9): ShadowEvaluation, classify_evidence_strength(), compute_shadow_summary(), _default_price_fetcher(), _get_cfg(), record_shadow_decision(), update_open_shadow_outcomes(), TestFeature4ShadowTracking (+1 more)

### Community 16 - "typing"
Cohesion: 0.11
Nodes (6): SystemAlert, acknowledge_alert(), is_dq_critical_paused(), _load_from_db(), log_circuit_breaker(), log_scan_result()

### Community 17 - "API Alpha & System Logs Endpoints"
Cohesion: 0.13
Nodes (4): get_client_ip(), rate_limit_endpoint(), dependency(), RateLimiter

### Community 18 - "Trade"
Cohesion: 0.11
Nodes (6): SystemLog, Trade, close_position_on_broker(), liquidate_all_positions(), liquidate_single_position(), TestBrokerActions

### Community 19 - "Backtest Engine & Historical Simulation"
Cohesion: 0.09
Nodes (15): AccountSnapshot, ScanResult, Setting, TradeJournalEntry, WeeklyReport, _bucket_stats(), compute_ai_advisory_summary(), _confidence_bucket() (+7 more)

### Community 20 - "derisk_engine.py"
Cohesion: 0.11
Nodes (12): get_derisk_status(), DeRiskEvent, DeRiskState, get_active_baseline(), compute_live_performance_metrics(), _ensure_state_row(), evaluate_derisk_ladder(), _get_cfg() (+4 more)

### Community 22 - "fetch_ohlcv_batch"
Cohesion: 0.21
Nodes (6): fetch_ohlcv(), fetch_ohlcv_batch(), _download_chunk(), _fetch_ohlcv_ibkr(), prime_ohlcv_cache(), _sanity_check_ohlcv()

### Community 23 - "Trailing Breakeven Stop Tests"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 24 - "DataView"
Cohesion: 0.13
Nodes (9): _run_60_40(), generate_targets(), HarnessEngine, DataView, DummyMomentumStrategy, TestPhase1Harness, Deleted Files, Deletion Log (Phase 5) (+1 more)

### Community 25 - "candidates.py"
Cohesion: 0.19
Nodes (6): _atr20(), _blend_3_6_12(), _ewma_vol(), _ret_over(), S3SlowStockMomentumStrategy, TargetPortfolio

### Community 27 - "scoring_engine.py"
Cohesion: 0.15
Nodes (5): score_fcf(), score_institutional_ownership(), score_macd_histogram(), score_market_cap_band(), score_short_interest_penalty()

### Community 29 - "data_providers.py"
Cohesion: 0.13
Nodes (7): AlpacaProvider, EODHDProvider, FMPProvider, get_provider_chain(), MarketDataProvider, TiingoProvider, YahooFinanceProvider

### Community 30 - "Manual Scan & Snapshot Triggers"
Cohesion: 0.18
Nodes (12): AlertItem, AuthFetch, CHECK_LABELS, DataHealthResponse, DataHealthTab(), DeRiskStatusResponse, HealthCheckItem, HistoryItem (+4 more)

### Community 31 - "page.tsx"
Cohesion: 0.13
Nodes (17): Home(), tabTitles, AuthContext, AuthContextValue, useAuth(), LoginPage(), AuthFetch, Props (+9 more)

### Community 33 - "entry_engine.py"
Cohesion: 0.15
Nodes (9): check_entry_confirmation(), is_within_entry_window(), prepare_entry_order(), compute_initial_stop(), compute_partial_target(), _compute_adx(), _compute_macd_histogram(), _compute_rsi() (+1 more)

### Community 34 - "pandas"
Cohesion: 0.19
Nodes (10): _rsi2(), run_b1_spy_buy_hold(), run_b2_spy_sma200(), run_b3_faber_taa(), run_b4_dual_momentum(), run_b5_mom12_1(), run_b7_spy_qqq_mean_reversion(), run_b8_cash_tbill() (+2 more)

### Community 35 - "_retry"
Cohesion: 0.13
Nodes (9): estimate_vwap(), fetch_economic_calendar(), fetch_next_earnings_date(), _fetch(), fetch_spy_regime(), fetch_vix(), _is_cache_fresh(), _retry() (+1 more)

### Community 36 - "Portfolio Metrics & Settings API"
Cohesion: 0.22
Nodes (10): Account, AuthFetch, DailyPnlPoint, ExchangeRateData, fmt(), fmtSigned(), PnlHistory, PortfolioData (+2 more)

### Community 37 - "scheduler.py"
Cohesion: 0.12
Nodes (9): 1. Entry Points, 3. Database Schema (`backend/models.py`), 4. Config & Deployment Targets, 5. Keep vs. Replace Boundary, Current System Architecture (`strategy-rebuild` Baseline), job_eod_snapshot(), job_weekly_report(), create_scheduler() (+1 more)

### Community 38 - "market_calendar.py"
Cohesion: 0.09
Nodes (15): _fetch_ticker_universe(), _fetch_screener(), _easter_sunday(), get_nyse_early_closes(), get_nyse_holidays(), get_session_info(), is_nyse_market_open(), is_nyse_trading_day() (+7 more)

### Community 39 - "Historical AI Analysis Records"
Cohesion: 0.28
Nodes (8): AIAnalysisData, AIAnalysisTab(), AuthFetch, Candidate, DayAnalysis, fmt(), fmtMktCap(), TechnicalIndicators

### Community 40 - "data_layer.py"
Cohesion: 0.09
Nodes (10): fetch_fundamentals(), fetch_fundamentals_batch(), _fetch(), _fetch(), _finnhub_get(), _finnhub_rate_check(), get_cache_stats(), _get_finnhub_api_key() (+2 more)

### Community 41 - "run_all.py"
Cohesion: 0.14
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
Cohesion: 0.19
Nodes (11): NavItemDef, navItems, Props, Sidebar(), apiRequest(), ApiRequestError, AuthFetchFn, DeRiskLevel (+3 more)

### Community 47 - "json"
Cohesion: 0.24
Nodes (7): _api_key(), build_survivorship_free_stock_sample(), _fetch_pair(), fetch_eodhd_eod(), fetch_eodhd_symbol_list(), _is_special_symbol(), main()

### Community 48 - "api_server.py"
Cohesion: 0.05
Nodes (34): ack_monitoring_alert(), approve_rebalance(), _build_margin_upgrade_alert(), exchange_rate(), get_ai_analysis(), get_ai_picks(), get_alpha_analysis(), get_fx_rate() (+26 more)

### Community 51 - "test_phase2_candidates.py"
Cohesion: 0.20
Nodes (5): S1TrendDualMomentumStrategy, S2SectorFactorRotationStrategy, S4ControlLegacyLongHold, _synth_bars(), TestPhase2Candidates

### Community 52 - "check_market_linked_exit_trigger"
Cohesion: 0.27
Nodes (3): check_market_linked_exit_trigger(), compute_earnings_season_density(), TestPhase4ExitsEarnings

### Community 53 - "_stage2_check_single"
Cohesion: 0.25
Nodes (5): _compute_52w_high_proximity(), _compute_atr(), _compute_atr_pct(), _compute_relative_strength(), _stage2_check_single()

### Community 71 - "jobs.py"
Cohesion: 0.05
Nodes (31): 2. Data Flow (Scan to Order), log_event(), _check_entry_safety_gates(), _compute_weekly_pnl_pct(), _count_open_positions(), ensure_pending_candidates_loaded(), _evaluate_intraday_spy_gate(), _get_open_positions_with_sectors() (+23 more)

### Community 72 - "layout.tsx"
Cohesion: 0.15
Nodes (12): metadata, RootLayout(), viewport, AuthProvider(), dependencies, next@^16.4.6, react@19.2.4, react-dom@19.2.4 (+4 more)

### Community 73 - "numpy"
Cohesion: 0.29
Nodes (6): _adx(), _compute_score_matrix(), prepare_simulation_context(), _rsi(), run_bot_simulation(), _wilder_atr()

### Community 75 - "data_loader.py"
Cohesion: 0.27
Nodes (4): _ensure_cache_dir(), fetch_liquid_us_universe(), fetch_yahoo_daily(), load_all_market_data()

### Community 76 - "run_phase2.py"
Cohesion: 0.26
Nodes (4): _eval_candidate(), _git_hash(), main(), _monthly_rebalance_dates()

### Community 77 - "sector_map.py"
Cohesion: 0.22
Nodes (3): build_sector_map(), sic_to_gics_sector(), validate_sector_coverage()

### Community 78 - "_percentile_rank"
Cohesion: 0.25
Nodes (4): _percentile_rank(), score_breakout_quality(), score_relative_strength(), score_sector_rs()

### Community 80 - "3. Pre-Registered Candidates & Grids (<= 24 Variants Each)"
Cohesion: 0.20
Nodes (9): 1. Cost Scenarios & Capital Rules, 2. Evaluation Periods & Locked Holdout, 3. Pre-Registered Candidates & Grids (<= 24 Variants Each), 4. Qualification Gates (at `>= 0.10%` per-side slippage), S1: Low-Turnover ETF Trend & Dual-Momentum Blend with Vol Targeting, S2: Monthly Sector & Factor ETF Momentum Rotation, S3: Slow Single-Stock Momentum (Survivorship-Free Data), S4: Control — Existing Entries with Long Holds (+1 more)

### Community 83 - "Blitz Trader — Design System (`Operate` Mode)"
Cohesion: 0.50
Nodes (3): Aesthetic & Hierarchy, Blitz Trader — Design System (`Operate` Mode), Tokens & Accessibility Floor

### Community 84 - "Blitz Trader — Product Context"
Cohesion: 0.50
Nodes (3): Blitz Trader — Product Context, Core Surfaces, Purpose

### Community 92 - "scripts"
Cohesion: 0.33
Nodes (6): scripts, build, dev, lint, start, typecheck

### Community 93 - "Phase 2 Strategy Decision Report"
Cohesion: 0.33
Nodes (5): 1. Qualification Gate Summary (72 Pre-Registered Variants + S4 Control), 2. Top Variant per Family vs Controls (0.10% Slippage + IBKR Fixed), 3. Survivorship Bias Quantification (S3 PIT vs Survivors-Only), 4. Recommendation, Phase 2 Strategy Decision Report

### Community 98 - "compute_composite_score"
Cohesion: 0.15
Nodes (6): _compute_bollinger(), compute_composite_score(), score_beta(), score_bollinger_position(), score_debt(), score_rsi_zone()

## Knowledge Gaps
- **22 isolated node(s):** `ATR-Based Trailing Stop & Profit Targets`, `Dual-Model AI Review Layer (Gemini & DeepSeek)`, `Gap-Down Veto Circuit Breaker`, `Sector Relative Strength Filter`, `IB Gateway Headless Docker` (+17 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 719 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **45 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `compute_regime_status()` connect `Docker Infrastructure & Compose` to `entry_engine.py`, `_retry`, `jobs.py`, `data_layer.py`, `api_server.py`, `Trade`?**
  _High betweenness centrality (0.047) - this node is a cross-community bridge._
- **Are the 9 inferred relationships involving `IBKRClient` (e.g. with `1. Entry Points` and `2. Data Flow (Scan to Order)`) actually correct?**
  _`IBKRClient` has 9 INFERRED edges - model-reasoned connections that need verification._
- **What connects `ATR-Based Trailing Stop & Profit Targets`, `Dual-Model AI Review Layer (Gemini & DeepSeek)`, `Gap-Down Veto Circuit Breaker` to the rest of the system?**
  _22 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `_threshold_score` be split into smaller, more focused modules?**
  _Cohesion score 0.125 - nodes in this community are weakly interconnected._
- **Why does `PortfolioState` connect `PortfolioState` to `jobs.py`, `run_phase2.py`, `test_phase1_harness.py`, `api_server.py`, `test_phase2_candidates.py`, `DataView`, `candidates.py`?**
  _High betweenness centrality (0.028) - this node is a cross-community bridge._
- **Are the 25 inferred relationships involving `Trade` (e.g. with `get_alpha_analysis()` and `get_pnl_history()`) actually correct?**
  _`Trade` has 25 INFERRED edges - model-reasoned connections that need verification._
- **Should `IBKRClient` be split into smaller, more focused modules?**
  _Cohesion score 0.05191146881287726 - nodes in this community are weakly interconnected._