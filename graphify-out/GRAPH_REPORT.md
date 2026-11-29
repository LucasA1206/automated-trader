# Graph Report - automated-trader  (2026-11-29)

## Corpus Check
- 91 files · ~95,019 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 10 file(s) not represented in the graph (top: (none) 6, .toml 1, .ico 1)

## Summary
- 1255 nodes · 2776 edges · 91 communities (50 shown, 41 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 169 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `cbd424e9`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- scoring_engine.py
- Next.js Dashboard Views
- ai_layer.py
- IBKRClient
- jobs.py
- post
- Batch OHLCV Downloader & Cache
- exit_engine.py
- Docker Infrastructure & Compose
- Session
- auth.py
- Trade Exits & Earnings Defense
- universe_filter.py
- RiskEngine
- Market Breadth & Sector Leadership
- FastAPI Routing & FX Conversion
- test_e2e_self_monitoring_dry_run.py
- API Alpha & System Logs Endpoints
- os
- Backtest Engine & Historical Simulation
- Intraday VWAP & Pullback Timing
- get_setting
- Scan Automation & Ticker Screener
- Trailing Breakeven Stop Tests
- models.py
- log_event
- IBKR Liquidation & Order Execution
- Base
- TestPhase2MarketState
- data_providers.py
- Manual Scan & Snapshot Triggers
- compute_composite_score
- compute_market_breadth
- entry_engine.py
- page.tsx
- _retry
- Portfolio Metrics & Settings API
- job_data_quality_monitor
- market_calendar.py
- Historical AI Analysis Records
- data_layer.py
- Candidate Ranking & Tiebreaking
- check_market_linked_exit_trigger
- HTTP Resiliency & Retries
- Next.js Environment Declarations
- Sidebar.tsx
- Strategy Package Metadata
- Railway & Gateway Deployment Docs
- api_server.py
- Position Sizing & Risk Docs
- AuthContext.tsx
- _percentile_rank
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
- TestFeature1DeRiskLadder
- TestIBKROrderCleanup
- score_all_candidates
- _compute_gap_history_penalty
- get_setting
- get_system_config
- TestSecurityHardening
- login
- check_gap_down_veto
- scoring_engine.py
- Trade
- Blitz Trader — Design System (`Operate` Mode)
- Blitz Trader — Product Context
- DeRiskState
- Blitz Trader Domain Glossary
- score_revenue_growth

## God Nodes (most connected - your core abstractions)
1. `Trade` - 53 edges
2. `IBKRClient` - 47 edges
3. `job_pre_market_scan()` - 37 edges
4. `get_system_config()` - 33 edges
5. `generate_weekly_report()` - 32 edges
6. `job_exit_monitor()` - 30 edges
7. `fetch_ohlcv()` - 30 edges
8. `compute_composite_score()` - 30 edges
9. `compute_regime_status()` - 29 edges
10. `job_entry_monitor()` - 28 edges

## Surprising Connections (you probably didn't know these)
- `Scope` --references--> `_parse_nasdaqtrader_file()`  [INFERRED]
  .scratch/architecture-deepening/spec.md → backend/strategy/universe_filter.py
- `Scope` --references--> `job_entry_monitor()`  [INFERRED]
  .scratch/architecture-deepening/spec.md → backend/jobs.py
- `Scope` --references--> `job_manual_entry_monitor()`  [INFERRED]
  .scratch/architecture-deepening/spec.md → backend/jobs.py
- `_count_open_positions()` --uses--> `Trade`  [INFERRED]
  backend/jobs.py → backend/models.py
- `get_portfolio()` --uses--> `Trade`  [INFERRED]
  backend/api_server.py → backend/models.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Systematic Trading Bot Core Strategy Pipeline** — systematic_trading_bot_blueprint_momentum_swing_trading, systematic_trading_bot_blueprint_market_regime_filter, systematic_trading_bot_blueprint_gap_down_veto, systematic_trading_bot_blueprint_position_sizing_risk, systematic_trading_bot_blueprint_atr_exit_engine [EXTRACTED 0.95]

## Communities (91 total, 41 thin omitted)

### Community 0 - "scoring_engine.py"
Cohesion: 0.12
Nodes (8): score_52w_high_proximity(), score_beta(), score_debt(), score_eps_growth(), score_float(), score_profit_margins(), score_relative_volume(), _threshold_score()

### Community 2 - "ai_layer.py"
Cohesion: 0.15
Nodes (8): analyze_candidate(), _build_analysis_prompt(), _call_crosscheck(), _call_gemini(), _extract_json_from_response(), _fetch_news_summaries(), _get_crosscheck_config(), _validate_ai_verdict()

### Community 3 - "IBKRClient"
Cohesion: 0.10
Nodes (8): get_risk_state(), job_deferred_sell_single(), job_eod_snapshot(), job_exit_monitor(), seconds_until_market_open(), _sync_untracked_ibkr_positions(), IBKRClient, _loop()

### Community 4 - "jobs.py"
Cohesion: 0.11
Nodes (13): _count_open_positions(), _fetch_ticker_universe(), _fetch_screener(), is_market_open(), job_manual_scan(), job_manual_scan_with_deferred_buy(), job_pre_market_scan(), analyze_candidates_batch() (+5 more)

### Community 5 - "post"
Cohesion: 0.12
Nodes (9): ack_monitoring_alert(), reset_pnl_history(), stop_scan(), trigger_entry_monitor(), trigger_health_check(), trigger_scan(), trigger_sell(), trigger_snapshot() (+1 more)

### Community 6 - "Batch OHLCV Downloader & Cache"
Cohesion: 0.07
Nodes (37): eslintConfig, dependencies, next@^16.4.6, react@19.2.4, react-dom@19.2.4, recharts@^3.8.1, devDependencies, babel-plugin-react-compiler@1.0.0 (+29 more)

### Community 7 - "exit_engine.py"
Cohesion: 0.13
Nodes (7): is_near_earnings(), check_exit_conditions(), compute_chandelier_trail(), compute_partial_target(), ExitSignal, _get_trading_days_since(), _compute_atr()

### Community 8 - "Docker Infrastructure & Compose"
Cohesion: 0.07
Nodes (4): compute_regime_status(), _is_valid_spy_dict(), _is_valid_vix_dict(), TestRegimeFailSafe

### Community 9 - "Session"
Cohesion: 0.10
Nodes (12): get_ai_analysis(), get_ai_picks(), get_alpha_analysis(), get_logs(), get_monitoring_alerts(), get_pending_candidates(), get_pnl_history(), get_scan_history() (+4 more)

### Community 10 - "auth.py"
Cohesion: 0.13
Nodes (6): decode_token(), hash_password(), require_admin(), require_auth(), validate_credentials(), verify_password()

### Community 11 - "Trade Exits & Earnings Defense"
Cohesion: 0.11
Nodes (6): calculate_beta_scalar(), check_sector_leadership(), check_spy_intraday_confirmation(), compute_empirical_beta(), rank_sectors_by_leadership(), TestPhase3IntradaySectorBeta

### Community 12 - "universe_filter.py"
Cohesion: 0.09
Nodes (13): is_economic_blackout_day(), reset_yfinance_block(), apply_fcf_compound_filter(), apply_relative_strength_threshold(), _compute_52w_high_proximity(), _compute_atr_pct(), _compute_relative_strength(), _compute_sma() (+5 more)

### Community 14 - "Market Breadth & Sector Leadership"
Cohesion: 0.06
Nodes (33): build, command, depends_on, environment, ports, restart, volumes, context (+25 more)

### Community 15 - "FastAPI Routing & FX Conversion"
Cohesion: 0.12
Nodes (9): ShadowEvaluation, compute_initial_stop(), classify_evidence_strength(), compute_shadow_summary(), _default_price_fetcher(), _get_cfg(), record_shadow_decision(), update_open_shadow_outcomes() (+1 more)

### Community 16 - "test_e2e_self_monitoring_dry_run.py"
Cohesion: 0.06
Nodes (21): get_data_health(), DataHealthCheck, SystemAlert, acknowledge_alert(), emit_alert(), is_dq_critical_paused(), resolve_alert_by_key(), ApiHealthTracker (+13 more)

### Community 17 - "API Alpha & System Logs Endpoints"
Cohesion: 0.10
Nodes (4): rate_limit_endpoint(), dependency(), RateLimiter, SecurityHeadersMiddleware

### Community 19 - "Backtest Engine & Historical Simulation"
Cohesion: 0.11
Nodes (12): AccountSnapshot, ScanResult, WeeklyReport, _bucket_stats(), _confidence_bucket(), _entry_time_bucket(), _fetch_spy_period_return(), generate_weekly_report() (+4 more)

### Community 20 - "Intraday VWAP & Pullback Timing"
Cohesion: 0.17
Nodes (9): get_derisk_status(), DeRiskEvent, get_active_baseline(), compute_live_performance_metrics(), _ensure_state_row(), evaluate_derisk_ladder(), _get_cfg(), get_derisk_state() (+1 more)

### Community 21 - "get_setting"
Cohesion: 0.10
Nodes (11): exchange_rate(), get_fx_rate(), lifespan(), _refresh_fx_rate(), _sync_strategy_settings(), update_settings(), init_db(), set_setting() (+3 more)

### Community 22 - "Scan Automation & Ticker Screener"
Cohesion: 0.21
Nodes (6): fetch_ohlcv(), fetch_ohlcv_batch(), _download_chunk(), _fetch_ohlcv_ibkr(), prime_ohlcv_cache(), _sanity_check_ohlcv()

### Community 23 - "Trailing Breakeven Stop Tests"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 24 - "models.py"
Cohesion: 0.14
Nodes (5): SystemLog, close_position_on_broker(), liquidate_all_positions(), liquidate_single_position(), TestBrokerActions

### Community 25 - "log_event"
Cohesion: 0.24
Nodes (4): log_event(), _reconcile_stale_db_trades(), log_circuit_breaker(), log_no_trade_day()

### Community 26 - "IBKR Liquidation & Order Execution"
Cohesion: 0.11
Nodes (5): check_mean_reversion_exit(), compute_rsi2(), scan_mean_reversion_candidates(), DummyTrade, TestDualEngineAndBreakeven

### Community 27 - "Base"
Cohesion: 0.20
Nodes (3): AIPick, PendingExitIntent, TradeJournalEntry

### Community 29 - "data_providers.py"
Cohesion: 0.07
Nodes (12): AlpacaProvider, EODHDProvider, FinnhubProvider, FMPProvider, get_provider_chain(), MarketDataProvider, MassivePolygonProvider, ProviderChain (+4 more)

### Community 30 - "Manual Scan & Snapshot Triggers"
Cohesion: 0.18
Nodes (12): AlertItem, AuthFetch, CHECK_LABELS, DataHealthResponse, DataHealthTab(), DeRiskStatusResponse, HealthCheckItem, HistoryItem (+4 more)

### Community 31 - "compute_composite_score"
Cohesion: 0.18
Nodes (5): compute_composite_score(), score_adx(), score_institutional_ownership(), score_macd_histogram(), score_market_cap_band()

### Community 33 - "entry_engine.py"
Cohesion: 0.22
Nodes (6): check_entry_confirmation(), is_within_entry_window(), _compute_adx(), _compute_bollinger(), _compute_macd_histogram(), _compute_rsi()

### Community 34 - "page.tsx"
Cohesion: 0.17
Nodes (13): Home(), tabTitles, AuthFetch, Props, SettingsTab(), Sidebar(), AuthFetch, LogItem (+5 more)

### Community 35 - "_retry"
Cohesion: 0.11
Nodes (10): estimate_vwap(), fetch_economic_calendar(), fetch_next_earnings_date(), _fetch(), fetch_spy_regime(), fetch_spy_returns(), fetch_vix(), _is_cache_fresh() (+2 more)

### Community 36 - "Portfolio Metrics & Settings API"
Cohesion: 0.22
Nodes (10): Account, AuthFetch, DailyPnlPoint, ExchangeRateData, fmt(), fmtSigned(), PnlHistory, PortfolioData (+2 more)

### Community 37 - "job_data_quality_monitor"
Cohesion: 0.15
Nodes (5): _compute_weekly_pnl_pct(), _get_peak_equity(), job_data_quality_monitor(), job_weekly_report(), create_scheduler()

### Community 38 - "market_calendar.py"
Cohesion: 0.17
Nodes (10): _easter_sunday(), get_nyse_early_closes(), get_nyse_holidays(), get_session_info(), is_nyse_market_open(), is_nyse_trading_day(), _last_weekday_of_month(), _nth_weekday_of_month() (+2 more)

### Community 39 - "Historical AI Analysis Records"
Cohesion: 0.28
Nodes (8): AIAnalysisData, AIAnalysisTab(), AuthFetch, Candidate, DayAnalysis, fmt(), fmtMktCap(), TechnicalIndicators

### Community 40 - "data_layer.py"
Cohesion: 0.10
Nodes (10): fetch_fundamentals(), fetch_fundamentals_batch(), _fetch(), _fetch(), fetch_sector_etf_returns(), _finnhub_get(), _finnhub_rate_check(), get_cache_stats() (+2 more)

### Community 42 - "check_market_linked_exit_trigger"
Cohesion: 0.27
Nodes (3): check_market_linked_exit_trigger(), compute_earnings_season_density(), TestPhase4ExitsEarnings

### Community 43 - "HTTP Resiliency & Retries"
Cohesion: 0.47
Nodes (5): AuthFetch, fmt(), fmtSigned(), TradeHistoryTab(), TradeItem

### Community 44 - "Next.js Environment Declarations"
Cohesion: 0.33
Nodes (6): ATR-Based Trailing Stop & Profit Targets, Dual-Model AI Review Layer (Gemini & DeepSeek), Gap-Down Veto Circuit Breaker, Market Regime Filter (SPY 200 SMA & VIX), Momentum Swing Trading Strategy, Sector Relative Strength Filter

### Community 45 - "Sidebar.tsx"
Cohesion: 0.21
Nodes (10): NavItemDef, navItems, Props, apiRequest(), ApiRequestError, AuthFetchFn, DeRiskLevel, GateMode (+2 more)

### Community 48 - "api_server.py"
Cohesion: 0.12
Nodes (9): DeEscalateRequest, health(), LoginRequest, post_derisk_deescalate(), SettingsBulkUpdate, SettingUpdate, get_db(), _strip_df() (+1 more)

### Community 52 - "AuthContext.tsx"
Cohesion: 0.20
Nodes (9): metadata, RootLayout(), viewport, AuthContext, AuthContextValue, AuthProvider(), useAuth(), LoginPage() (+1 more)

### Community 53 - "_percentile_rank"
Cohesion: 0.25
Nodes (4): _percentile_rank(), score_breakout_quality(), score_relative_strength(), score_sector_rs()

### Community 71 - "job_entry_monitor"
Cohesion: 0.13
Nodes (11): _check_entry_safety_gates(), ensure_pending_candidates_loaded(), _evaluate_intraday_spy_gate(), _get_open_positions_with_sectors(), job_entry_monitor(), job_manual_entry_monitor(), prepare_entry_order(), log_trade_event() (+3 more)

### Community 76 - "get_setting"
Cohesion: 0.15
Nodes (9): _build_margin_upgrade_alert(), get_portfolio(), get_settings(), _normalize_account_type(), _normalize_paper_strategy(), sell_all_ibkr(), sell_single_stock(), SellStockRequest (+1 more)

### Community 77 - "get_system_config"
Cohesion: 0.17
Nodes (3): get_system_config(), _load_from_db(), set_latest_breadth()

### Community 79 - "login"
Cohesion: 0.17
Nodes (5): login(), logout(), clear_auth_cookie(), set_auth_cookie(), get_client_ip()

### Community 81 - "scoring_engine.py"
Cohesion: 0.18
Nodes (4): score_bollinger_position(), score_fcf(), score_rsi_zone(), score_short_interest_penalty()

### Community 83 - "Blitz Trader — Design System (`Operate` Mode)"
Cohesion: 0.50
Nodes (3): Aesthetic & Hierarchy, Blitz Trader — Design System (`Operate` Mode), Tokens & Accessibility Floor

### Community 84 - "Blitz Trader — Product Context"
Cohesion: 0.50
Nodes (3): Blitz Trader — Product Context, Core Surfaces, Purpose

## Knowledge Gaps
- **22 isolated node(s):** `ATR-Based Trailing Stop & Profit Targets`, `Dual-Model AI Review Layer (Gemini & DeepSeek)`, `Gap-Down Veto Circuit Breaker`, `Sector Relative Strength Filter`, `IB Gateway Headless Docker` (+17 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 603 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **41 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Trade` connect `Trade` to `IBKRClient`, `jobs.py`, `job_data_quality_monitor`, `job_entry_monitor`, `TestFeature1DeRiskLadder`, `Session`, `get_setting`, `FastAPI Routing & FX Conversion`, `api_server.py`, `test_e2e_self_monitoring_dry_run.py`, `os`, `Backtest Engine & Historical Simulation`, `Intraday VWAP & Pullback Timing`, `models.py`, `log_event`, `Base`, `data_providers.py`?**
  _High betweenness centrality (0.054) - this node is a cross-community bridge._
- **Are the 25 inferred relationships involving `Trade` (e.g. with `get_alpha_analysis()` and `get_pnl_history()`) actually correct?**
  _`Trade` has 25 INFERRED edges - model-reasoned connections that need verification._
- **What connects `ATR-Based Trailing Stop & Profit Targets`, `Dual-Model AI Review Layer (Gemini & DeepSeek)`, `Gap-Down Veto Circuit Breaker` to the rest of the system?**
  _22 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `scoring_engine.py` be split into smaller, more focused modules?**
  _Cohesion score 0.125 - nodes in this community are weakly interconnected._
- **Why does `IBKRClient` connect `IBKRClient` to `Next.js Dashboard Views`, `jobs.py`, `job_data_quality_monitor`, `job_entry_monitor`, `data_layer.py`, `TestIBKROrderCleanup`, `get_setting`, `api_server.py`, `os`, `get_setting`, `Scan Automation & Ticker Screener`, `models.py`, `data_providers.py`?**
  _High betweenness centrality (0.051) - this node is a cross-community bridge._
- **Are the 5 inferred relationships involving `IBKRClient` (e.g. with `close_position_on_broker()` and `liquidate_all_positions()`) actually correct?**
  _`IBKRClient` has 5 INFERRED edges - model-reasoned connections that need verification._
- **Should `Next.js Dashboard Views` be split into smaller, more focused modules?**
  _Cohesion score 0.08387096774193549 - nodes in this community are weakly interconnected._