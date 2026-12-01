# Graph Report - automated-trader  (2026-12-01)

## Corpus Check
- 100 files · ~101,751 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 22 file(s) not represented in the graph (top: .csv 10, (none) 6, .css 2)

## Summary
- 1298 nodes · 2784 edges · 108 communities (51 shown, 57 thin omitted)
- Extraction: 95% EXTRACTED · 5% INFERRED · 0% AMBIGUOUS · INFERRED: 150 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `60a43117`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- scoring_engine.py
- .connect
- ai_layer.py
- get_setting
- jobs.py
- post
- Batch OHLCV Downloader & Cache
- exit_engine.py
- Docker Infrastructure & Compose
- Session
- auth.py
- market_state.py
- universe_filter.py
- .place_limit_buy_with_stop_order
- Market Breadth & Sector Leadership
- FastAPI Routing & FX Conversion
- SystemAlert
- API Alpha & System Logs Endpoints
- os
- Backtest Engine & Historical Simulation
- derisk_engine.py
- RiskEngine
- fetch_ohlcv_batch
- Trailing Breakeven Stop Tests
- broker_actions.py
- logging
- IBKR Liquidation & Order Execution
- compute_composite_score
- TestPhase2MarketState
- data_providers.py
- Manual Scan & Snapshot Triggers
- page.tsx
- compute_market_breadth
- entry_engine.py
- react
- IBKRClient
- Portfolio Metrics & Settings API
- AccountSnapshot
- market_calendar.py
- Historical AI Analysis Records
- data_layer.py
- run_all.py
- 3. Diagnostic Tests (T1–T10)
- HTTP Resiliency & Retries
- Next.js Environment Declarations
- Sidebar.tsx
- Strategy Package Metadata
- login
- api_server.py
- Position Sizing & Risk Docs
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
- job_entry_monitor
- safe_float
- WeeklyReportsTab.tsx
- score_all_candidates
- get_portfolio
- _percentile_rank
- Trade
- Blitz Trader — Design System (`Operate` Mode)
- Blitz Trader — Product Context
- Blitz Trader Domain Glossary
- .modify_stop_order
- trader.py
- SystemLog
- _compute_gap_history_penalty
- _compute_bollinger

## God Nodes (most connected - your core abstractions)
1. `IBKRClient` - 45 edges
2. `Trade` - 44 edges
3. `get_system_config()` - 31 edges
4. `generate_weekly_report()` - 31 edges
5. `job_pre_market_scan()` - 31 edges
6. `compute_composite_score()` - 30 edges
7. `job_exit_monitor()` - 30 edges
8. `fetch_ohlcv()` - 28 edges
9. `job_entry_monitor()` - 28 edges
10. `compute_regime_status()` - 28 edges

## Surprising Connections (you probably didn't know these)
- `Scope` --references--> `_parse_nasdaqtrader_file()`  [INFERRED]
  .scratch/architecture-deepening/spec.md → backend/strategy/universe_filter.py
- `Scope` --references--> `job_entry_monitor()`  [INFERRED]
  .scratch/architecture-deepening/spec.md → backend/jobs.py
- `Scope` --references--> `job_manual_entry_monitor()`  [INFERRED]
  .scratch/architecture-deepening/spec.md → backend/jobs.py
- `_count_open_positions()` --uses--> `Trade`  [INFERRED]
  backend/jobs.py → backend/models.py
- `TestIBKROrderCleanup` --uses--> `IBKRClient`  [INFERRED]
  backend/tests/test_ibkr_order_cleanup.py → backend/trader.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Systematic Trading Bot Core Strategy Pipeline** — systematic_trading_bot_blueprint_momentum_swing_trading, systematic_trading_bot_blueprint_market_regime_filter, systematic_trading_bot_blueprint_gap_down_veto, systematic_trading_bot_blueprint_position_sizing_risk, systematic_trading_bot_blueprint_atr_exit_engine [EXTRACTED 0.95]

## Communities (108 total, 57 thin omitted)

### Community 0 - "scoring_engine.py"
Cohesion: 0.12
Nodes (10): score_52w_high_proximity(), score_adx(), score_beta(), score_debt(), score_eps_growth(), score_float(), score_profit_margins(), score_relative_volume() (+2 more)

### Community 2 - "ai_layer.py"
Cohesion: 0.17
Nodes (8): analyze_candidate(), _build_analysis_prompt(), _call_crosscheck(), _call_gemini(), _extract_json_from_response(), _fetch_news_summaries(), _get_crosscheck_config(), _validate_ai_verdict()

### Community 3 - "get_setting"
Cohesion: 0.15
Nodes (7): get_pnl_history(), get_risk_state(), get_trades(), sell_all_ibkr(), sell_single_stock(), SellStockRequest, get_setting()

### Community 4 - "jobs.py"
Cohesion: 0.11
Nodes (13): _count_open_positions(), is_market_open(), job_manual_scan(), job_manual_scan_with_deferred_buy(), job_pre_market_scan(), _strip_df(), analyze_candidates_batch(), clear_all_caches() (+5 more)

### Community 5 - "post"
Cohesion: 0.18
Nodes (6): stop_scan(), trigger_entry_monitor(), trigger_scan(), trigger_sell(), trigger_snapshot(), trigger_weekly_report()

### Community 6 - "Batch OHLCV Downloader & Cache"
Cohesion: 0.06
Nodes (41): metadata, RootLayout(), viewport, AuthProvider(), eslintConfig, dependencies, next@^16.4.6, react@19.2.4 (+33 more)

### Community 7 - "exit_engine.py"
Cohesion: 0.10
Nodes (9): is_near_earnings(), check_exit_conditions(), compute_chandelier_trail(), ExitSignal, _get_trading_days_since(), check_mean_reversion_exit(), compute_rsi2(), scan_mean_reversion_candidates() (+1 more)

### Community 8 - "Docker Infrastructure & Compose"
Cohesion: 0.06
Nodes (5): compute_regime_status(), _is_valid_spy_dict(), _is_valid_vix_dict(), get_risk_engine(), TestRegimeFailSafe

### Community 9 - "Session"
Cohesion: 0.11
Nodes (10): ack_monitoring_alert(), get_ai_analysis(), get_ai_picks(), get_alpha_analysis(), get_monitoring_alerts(), get_pending_candidates(), get_scan_history(), get_scan_status() (+2 more)

### Community 10 - "auth.py"
Cohesion: 0.07
Nodes (8): create_access_token(), decode_token(), hash_password(), require_admin(), require_auth(), validate_credentials(), verify_password(), TestSecurityHardening

### Community 11 - "market_state.py"
Cohesion: 0.13
Nodes (6): calculate_beta_scalar(), check_sector_leadership(), check_spy_intraday_confirmation(), compute_empirical_beta(), rank_sectors_by_leadership(), TestPhase3IntradaySectorBeta

### Community 12 - "universe_filter.py"
Cohesion: 0.08
Nodes (14): _ensure_cache_dir(), fetch_liquid_us_universe(), fetch_yahoo_daily(), _fetch_ticker_universe(), _fetch_screener(), is_economic_blackout_day(), reset_yfinance_block(), apply_fcf_compound_filter() (+6 more)

### Community 14 - "Market Breadth & Sector Leadership"
Cohesion: 0.06
Nodes (33): build, command, depends_on, environment, ports, restart, volumes, context (+25 more)

### Community 15 - "FastAPI Routing & FX Conversion"
Cohesion: 0.08
Nodes (11): ShadowEvaluation, get_system_config(), _load_from_db(), classify_evidence_strength(), compute_shadow_summary(), _default_price_fetcher(), _get_cfg(), record_shadow_decision() (+3 more)

### Community 16 - "SystemAlert"
Cohesion: 0.31
Nodes (3): SystemAlert, acknowledge_alert(), is_dq_critical_paused()

### Community 17 - "API Alpha & System Logs Endpoints"
Cohesion: 0.10
Nodes (5): get_client_ip(), rate_limit_endpoint(), dependency(), RateLimiter, SecurityHeadersMiddleware

### Community 19 - "Backtest Engine & Historical Simulation"
Cohesion: 0.09
Nodes (14): AIPick, PendingExitIntent, ScanResult, TradeJournalEntry, WeeklyReport, _bucket_stats(), _confidence_bucket(), _entry_time_bucket() (+6 more)

### Community 20 - "derisk_engine.py"
Cohesion: 0.11
Nodes (13): get_derisk_status(), DeRiskEvent, DeRiskState, emit_alert(), resolve_alert_by_key(), get_active_baseline(), compute_live_performance_metrics(), _ensure_state_row() (+5 more)

### Community 22 - "fetch_ohlcv_batch"
Cohesion: 0.21
Nodes (6): fetch_ohlcv(), fetch_ohlcv_batch(), _download_chunk(), _fetch_ohlcv_ibkr(), prime_ohlcv_cache(), _sanity_check_ohlcv()

### Community 23 - "Trailing Breakeven Stop Tests"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 24 - "broker_actions.py"
Cohesion: 0.33
Nodes (3): close_position_on_broker(), liquidate_all_positions(), liquidate_single_position()

### Community 25 - "logging"
Cohesion: 0.18
Nodes (4): fetch_fundamentals(), fetch_fundamentals_batch(), fetch_sector_etf_returns(), resolve_gics_sector()

### Community 27 - "compute_composite_score"
Cohesion: 0.12
Nodes (8): compute_composite_score(), score_bollinger_position(), score_fcf(), score_institutional_ownership(), score_macd_histogram(), score_market_cap_band(), score_rsi_zone(), score_short_interest_penalty()

### Community 29 - "data_providers.py"
Cohesion: 0.06
Nodes (12): AlpacaProvider, EODHDProvider, FinnhubProvider, FMPProvider, get_provider_chain(), MarketDataProvider, MassivePolygonProvider, ProviderChain (+4 more)

### Community 30 - "Manual Scan & Snapshot Triggers"
Cohesion: 0.18
Nodes (12): AlertItem, AuthFetch, CHECK_LABELS, DataHealthResponse, DataHealthTab(), DeRiskStatusResponse, HealthCheckItem, HistoryItem (+4 more)

### Community 31 - "page.tsx"
Cohesion: 0.33
Nodes (7): Home(), tabTitles, AuthContext, AuthContextValue, useAuth(), LoginPage(), Sidebar()

### Community 33 - "entry_engine.py"
Cohesion: 0.15
Nodes (9): check_entry_confirmation(), is_within_entry_window(), prepare_entry_order(), compute_initial_stop(), compute_partial_target(), _compute_adx(), _compute_macd_histogram(), _compute_rsi() (+1 more)

### Community 34 - "react"
Cohesion: 0.22
Nodes (7): AuthFetch, Props, SettingsTab(), AuthFetch, LogItem, SystemLogsTab(), react

### Community 35 - "IBKRClient"
Cohesion: 0.21
Nodes (4): job_deferred_sell_single(), job_exit_monitor(), _sync_untracked_ibkr_positions(), IBKRClient

### Community 36 - "Portfolio Metrics & Settings API"
Cohesion: 0.22
Nodes (10): Account, AuthFetch, DailyPnlPoint, ExchangeRateData, fmt(), fmtSigned(), PnlHistory, PortfolioData (+2 more)

### Community 37 - "AccountSnapshot"
Cohesion: 0.13
Nodes (7): _compute_weekly_pnl_pct(), _get_peak_equity(), job_eod_snapshot(), job_risk_and_shadow_monitor(), job_weekly_report(), AccountSnapshot, create_scheduler()

### Community 38 - "market_calendar.py"
Cohesion: 0.16
Nodes (11): seconds_until_market_open(), _easter_sunday(), get_nyse_early_closes(), get_nyse_holidays(), get_session_info(), is_nyse_market_open(), is_nyse_trading_day(), _last_weekday_of_month() (+3 more)

### Community 39 - "Historical AI Analysis Records"
Cohesion: 0.28
Nodes (8): AIAnalysisData, AIAnalysisTab(), AuthFetch, Candidate, DayAnalysis, fmt(), fmtMktCap(), TechnicalIndicators

### Community 40 - "data_layer.py"
Cohesion: 0.07
Nodes (17): estimate_vwap(), fetch_economic_calendar(), _fetch(), fetch_next_earnings_date(), _fetch(), _fetch(), fetch_spy_regime(), fetch_spy_returns() (+9 more)

### Community 41 - "run_all.py"
Cohesion: 0.06
Nodes (29): _rsi2(), run_b1_spy_buy_hold(), run_b2_spy_sma200(), run_b3_faber_taa(), run_b4_dual_momentum(), run_b5_mom12_1(), run_b7_spy_qqq_mean_reversion(), run_b8_cash_tbill() (+21 more)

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
Cohesion: 0.21
Nodes (10): NavItemDef, navItems, Props, apiRequest(), ApiRequestError, AuthFetchFn, DeRiskLevel, GateMode (+2 more)

### Community 47 - "login"
Cohesion: 0.20
Nodes (4): login(), logout(), clear_auth_cookie(), set_auth_cookie()

### Community 48 - "api_server.py"
Cohesion: 0.10
Nodes (12): DeEscalateRequest, exchange_rate(), get_fx_rate(), health(), lifespan(), LoginRequest, post_derisk_deescalate(), _refresh_fx_rate() (+4 more)

### Community 52 - "check_market_linked_exit_trigger"
Cohesion: 0.27
Nodes (3): check_market_linked_exit_trigger(), compute_earnings_season_density(), TestPhase4ExitsEarnings

### Community 53 - "_stage2_check_single"
Cohesion: 0.28
Nodes (4): _compute_52w_high_proximity(), _compute_atr_pct(), _compute_relative_strength(), _stage2_check_single()

### Community 71 - "job_entry_monitor"
Cohesion: 0.10
Nodes (14): log_event(), _check_entry_safety_gates(), ensure_pending_candidates_loaded(), _evaluate_intraday_spy_gate(), _get_open_positions_with_sectors(), job_entry_monitor(), job_manual_entry_monitor(), _reconcile_stale_db_trades() (+6 more)

### Community 73 - "WeeklyReportsTab.tsx"
Cohesion: 0.40
Nodes (4): AuthFetch, BucketStat, WeeklyReportItem, WeeklyReportsTab()

### Community 76 - "get_portfolio"
Cohesion: 0.13
Nodes (10): _build_margin_upgrade_alert(), get_portfolio(), get_settings(), _normalize_account_type(), _normalize_paper_strategy(), _sync_strategy_settings(), update_settings(), init_db() (+2 more)

### Community 78 - "_percentile_rank"
Cohesion: 0.25
Nodes (4): _percentile_rank(), score_breakout_quality(), score_relative_strength(), score_sector_rs()

### Community 82 - "Trade"
Cohesion: 0.20
Nodes (3): Trade, TestBrokerActions, TestPhase5AlphaJournal

### Community 83 - "Blitz Trader — Design System (`Operate` Mode)"
Cohesion: 0.50
Nodes (3): Aesthetic & Hierarchy, Blitz Trader — Design System (`Operate` Mode), Tokens & Accessibility Floor

### Community 84 - "Blitz Trader — Product Context"
Cohesion: 0.50
Nodes (3): Blitz Trader — Product Context, Core Surfaces, Purpose

### Community 93 - "SystemLog"
Cohesion: 0.33
Nodes (3): get_logs(), reset_pnl_history(), SystemLog

## Knowledge Gaps
- **22 isolated node(s):** `ATR-Based Trailing Stop & Profit Targets`, `Dual-Model AI Review Layer (Gemini & DeepSeek)`, `Gap-Down Veto Circuit Breaker`, `Sector Relative Strength Filter`, `IB Gateway Headless Docker` (+17 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 627 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **57 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `compute_regime_status()` connect `Docker Infrastructure & Compose` to `entry_engine.py`, `get_setting`, `jobs.py`, `data_layer.py`, `api_server.py`, `os`?**
  _High betweenness centrality (0.044) - this node is a cross-community bridge._
- **Are the 4 inferred relationships involving `IBKRClient` (e.g. with `close_position_on_broker()` and `liquidate_all_positions()`) actually correct?**
  _`IBKRClient` has 4 INFERRED edges - model-reasoned connections that need verification._
- **What connects `ATR-Based Trailing Stop & Profit Targets`, `Dual-Model AI Review Layer (Gemini & DeepSeek)`, `Gap-Down Veto Circuit Breaker` to the rest of the system?**
  _22 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `scoring_engine.py` be split into smaller, more focused modules?**
  _Cohesion score 0.1225296442687747 - nodes in this community are weakly interconnected._
- **Why does `IBKRClient` connect `IBKRClient` to `.connect`, `get_setting`, `jobs.py`, `AccountSnapshot`, `job_entry_monitor`, `data_layer.py`, `safe_float`, `get_portfolio`, `.place_limit_buy_with_stop_order`, `api_server.py`, `os`, `fetch_ohlcv_batch`, `broker_actions.py`, `.modify_stop_order`, `trader.py`, `.place_sell_order`, `.place_buy_order`?**
  _High betweenness centrality (0.033) - this node is a cross-community bridge._
- **Are the 20 inferred relationships involving `Trade` (e.g. with `get_alpha_analysis()` and `get_pnl_history()`) actually correct?**
  _`Trade` has 20 INFERRED edges - model-reasoned connections that need verification._
- **Should `jobs.py` be split into smaller, more focused modules?**
  _Cohesion score 0.10541310541310542 - nodes in this community are weakly interconnected._