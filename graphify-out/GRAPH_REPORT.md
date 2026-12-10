# Graph Report - automated-trader  (2026-12-10)

## Corpus Check
- 254 files · ~223,112 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 31 file(s) not represented in the graph (top: .csv 11, (none) 7, .xml 7)

## Summary
- 2991 nodes · 6321 edges · 233 communities (136 shown, 97 thin omitted)
- Extraction: 97% EXTRACTED · 3% INFERRED · 0% AMBIGUOUS · INFERRED: 198 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `f8459999`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- test_dual_paper_strategies.py
- IBKRClient
- reconciliation.py
- datetime
- auth.py
- Batch OHLCV Downloader & Cache
- trader-skill/trader-copycat/edgar13f.py
- DataView
- TestSecurityHardening
- typing
- fetch_next_earnings_date
- HarnessEngine
- Market Breadth & Sector Leadership
- tauric_strategy.py
- api_server.py
- models.py
- skills/trader-copycat/edgar13f.py
- trader_skill/trader-alerts/alerts.py
- fetch_ohlcv
- Trailing Breakeven Stop Tests
- skills/trader-alerts/alerts.py
- json
- FredProvider
- MarketDataProvider
- DrawdownBreaker
- page.tsx
- fetch_spy_regime
- trader-skill/trader-alerts/alerts.py
- scheduler.py
- market_calendar.py
- data_layer.py
- run_all.py
- trader-skill/trader-analyst/facts.py
- 16-Strategy $5k Spectrum Backtest Report (2008–2026)
- Next.js Environment Declarations
- V2 Amendment A3 Backtest (`S06_gem_plus_gold`) — Gate: **PASSED**
- Strategy Package Metadata
- os
- Position Sizing & Risk Docs
- IBKRClient
- skills/trader-analyst/facts.py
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
- trader_skill/trader-analyst/facts.py
- skills/trader-broker/ticket.py
- data_loader.py
- run_16_strategies.py
- run_v2.py
- 3. Pre-Registered Candidates & Grids (<= 24 Variants Each)
- trader_skill_strategy.py
- Blitz Trader — Design System (`Operate` Mode)
- Blitz Trader — Product Context
- trader_skill/trader-broker/ticket.py
- fetch_spy_regime
- trader-skill/trader-broker/ticket.py
- fetch_fundamentals
- skills/trader-tax/lots.py
- Phase 2 Strategy Decision Report
- _finnhub_get
- V2 Amendment A2 Backtest (`T1_growth_defensive_v2`) — Gate: **FAILED**
- trader_skill/trader-tax/lots.py
- Live Database Export & T10 Reconciliation Report
- TimeoutHTTPAdapter
- V2 Tier-1 backtest: Sleeve A + B, pre-registered parameters (PREREGISTRATION_V2.md + A1)
- Phase Outcomes
- trader-skill/trader-tax/lots.py
- trader_skill/trader-news/news.py
- trader-skill/trader-news/news.py
- skills/trader-news/news.py
- skills/trader-pelosi/ptr.py
- trader_skill/trader-pelosi/ptr.py
- trader-skill/trader-pelosi/ptr.py
- offline
- skills/trader-budget/size.py
- trader_skill/trader-budget/size.py
- trader-skill/trader-budget/size.py
- test_risk.py
- cfg
- trader_skill/trader-copycat/edgar13f.py
- hashlib
- re
- skills/trader-risk/check.py
- argparse
- trader-skill/trader-risk/check.py
- EdgarError
- trader_skill/trader-screener/screen.py
- skills/trader-rebalance/rebalance.py
- trader_skill/trader-rebalance/rebalance.py
- trader-skill/trader-rebalance/rebalance.py
- setup
- ParseReport
- run_dual_paper_backtest.py
- load_quarter
- EdgarError
- layout.tsx
- Flow
- TickerIndex
- Rules
- pf
- _run
- Sidebar.tsx
- trader-copycat
- trader-pelosi
- trader-copycat
- trader-pelosi
- PortfolioTab.tsx
- trader-copycat
- trader-pelosi
- trader-alerts
- trader-budget
- round_to_tick
- trader-alerts
- trader-budget
- PaperPortfolioTab.tsx
- Cli
- Check
- raw
- Repo
- Screen
- trader-alerts
- trader-budget
- copy_weights
- Apple
- trader-analyst
- trader-broker
- trader-news
- trader-rebalance
- trader-risk
- trader-screener
- trader-tax
- trader-analyst
- trader-broker
- trader-news
- trader-rebalance
- trader-risk
- trader-screener
- trader-tax
- Dual-Strategy Paper Harness — Honest Deterministic Backtest (2008–2026)
- marketplace.json
- The Trader skill
- run
- Cli
- trader-analyst
- trader-broker
- trader-news
- trader-rebalance
- trader-risk
- trader-screener
- trader-tax
- Index
- TradeHistoryTab.tsx
- scripts
- run
- subprocess
- Quotes
- ExplicitYes
- .start_keepalive
- Filings
- TicketShape
- Term

## God Nodes (most connected - your core abstractions)
1. `IBKRClient` - 50 edges
2. `DataView` - 46 edges
3. `Trade` - 42 edges
4. `get_setting()` - 29 edges
5. `PortfolioState` - 28 edges
6. `TargetPortfolio` - 25 edges
7. `HarnessEngine` - 24 edges
8. `fetch_ohlcv()` - 21 edges
9. `generate_weekly_report()` - 21 edges
10. `_run()` - 20 edges

## Surprising Connections (you probably didn't know these)
- `V2 Rebuild Deletions (Recoverable via `pre-rebuild-v2`)` --references--> `PendingExitIntent`  [INFERRED]
  DELETION_LOG.md → backend/models.py
- `2. Dual Paper Virtual Sub-Accounts & Strategies` --references--> `TauricCreditLedger`  [INFERRED]
  ARCHITECTURE_CURRENT.md → backend/models.py
- `Language` --references--> `Trade`  [INFERRED]
  GLOSSARY.md → backend/models.py
- `1. Entry Points & Schedule` --references--> `StrategyAccountSnapshot`  [INFERRED]
  ARCHITECTURE_CURRENT.md → backend/models.py
- `S06 Cleanup Deletions (Recoverable via `pre-s06-cleanup`)` --references--> `DrawdownBreaker`  [INFERRED]
  DELETION_LOG.md → backend/strategy/breaker.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Systematic Trading Bot Core Strategy Pipeline** — systematic_trading_bot_blueprint_momentum_swing_trading, systematic_trading_bot_blueprint_market_regime_filter, systematic_trading_bot_blueprint_gap_down_veto, systematic_trading_bot_blueprint_position_sizing_risk, systematic_trading_bot_blueprint_atr_exit_engine [EXTRACTED 0.95]

## Communities (233 total, 97 thin omitted)

### Community 0 - "test_dual_paper_strategies.py"
Cohesion: 0.13
Nodes (12): get_paper_strategies(), _j(), StrategyAccountSnapshot, Trade, cancel_strategy_stop_order(), compute_virtual_account(), other_strategy_holds_ticker(), record_strategy_snapshot() (+4 more)

### Community 3 - "reconciliation.py"
Cohesion: 0.22
Nodes (5): DataHealthCheck, classify_stop_coverage(), ensure_protective_stops(), reconcile_broker_state(), ReconciliationReport

### Community 4 - "datetime"
Cohesion: 0.06
Nodes (23): 1. Entry Points & Schedule, 2. Dual Paper Virtual Sub-Accounts & Strategies, 3. Frontend, Current System Architecture (Dual-Strategy Paper Testing Harness), AccountSnapshot, ScanResult, TradeJournalEntry, WeeklyReport (+15 more)

### Community 5 - "auth.py"
Cohesion: 0.12
Nodes (7): create_access_token(), decode_token(), require_admin(), require_auth(), resolve_login_mode(), validate_credentials(), verify_password()

### Community 6 - "Batch OHLCV Downloader & Cache"
Cohesion: 0.11
Nodes (23): eslintConfig, devDependencies, babel-plugin-react-compiler@1.0.0, eslint@^9, eslint-config-next@^16.4.6, tailwindcss@^4, @tailwindcss/postcss@^4, @types/node@^20 (+15 more)

### Community 8 - "trader-skill/trader-copycat/edgar13f.py"
Cohesion: 0.05
Nodes (45): aggregate(), archive_url(), build(), cik10(), class_letter(), combine_classes(), _common(), copy_weights() (+37 more)

### Community 9 - "DataView"
Cohesion: 0.16
Nodes (13): _above_sma(), _atr(), _close(), _inv_vol_weights(), _last(), _norm_with_cash(), _ret(), _rsi() (+5 more)

### Community 11 - "typing"
Cohesion: 0.09
Nodes (6): validate_for_rebalance(), ValidationResult, etf_cash_return(), get_cash_hurdle(), FakeIBKR, test_core_infra_breaker_fred_validation_and_kill_switch()

### Community 12 - "fetch_next_earnings_date"
Cohesion: 0.29
Nodes (4): fetch_economic_calendar(), fetch_next_earnings_date(), _is_cache_fresh(), is_economic_blackout_day()

### Community 13 - "HarnessEngine"
Cohesion: 0.09
Nodes (17): block_bootstrap_daily_returns(), bootstrap_trades_compounded(), detect_price_outliers(), evaluate_bar_stop_and_target(), HarnessEngine, StopFillResult, verify_truncation_invariance(), ibkr_fixed_commission() (+9 more)

### Community 14 - "Market Breadth & Sector Leadership"
Cohesion: 0.06
Nodes (33): build, command, depends_on, environment, ports, restart, volumes, context (+25 more)

### Community 16 - "tauric_strategy.py"
Cohesion: 0.08
Nodes (18): log_event(), set_setting(), SystemAlert, TauricCreditLedger, trigger_kill_switch(), acknowledge_alert(), emit_alert(), is_dq_critical_paused() (+10 more)

### Community 17 - "api_server.py"
Cohesion: 0.03
Nodes (37): activate_kill_switch(), _build_margin_upgrade_alert(), exchange_rate(), get_alpha_analysis(), get_fx_rate(), get_logs(), get_pnl_history(), get_portfolio() (+29 more)

### Community 18 - "models.py"
Cohesion: 0.07
Nodes (14): lifespan(), get_db(), get_setting(), init_db(), AIPick, DeRiskEvent, DeRiskState, Setting (+6 more)

### Community 19 - "skills/trader-copycat/edgar13f.py"
Cohesion: 0.09
Nodes (31): aggregate(), archive_url(), build(), cik10(), combine_classes(), _common(), copy_weights(), diff() (+23 more)

### Community 21 - "trader_skill/trader-alerts/alerts.py"
Cohesion: 0.11
Nodes (30): AlertError, cmd_add(), cmd_check(), cmd_clock(), cmd_list(), cmd_quote(), cmd_reset(), _dedupe() (+22 more)

### Community 22 - "fetch_ohlcv"
Cohesion: 0.28
Nodes (4): fetch_ohlcv_batch(), _download_chunk(), prime_ohlcv_cache(), _sanity_check_ohlcv()

### Community 23 - "Trailing Breakeven Stop Tests"
Cohesion: 0.11
Nodes (18): compilerOptions, allowJs, esModuleInterop, incremental, isolatedModules, jsx, lib, module (+10 more)

### Community 24 - "skills/trader-alerts/alerts.py"
Cohesion: 0.11
Nodes (30): AlertError, cmd_add(), cmd_check(), cmd_clock(), cmd_list(), cmd_quote(), cmd_reset(), _dedupe() (+22 more)

### Community 27 - "json"
Cohesion: 0.23
Nodes (12): add_prices(), check(), check_rules(), _fmt(), load_metrics(), load_rules(), main(), rank() (+4 more)

### Community 29 - "MarketDataProvider"
Cohesion: 0.10
Nodes (12): AlpacaProvider, get_provider_chain(), IBKRProvider, MarketDataProvider, ProviderChain, _rest_get_json(), TiingoProvider, YahooFinanceProvider (+4 more)

### Community 30 - "DrawdownBreaker"
Cohesion: 0.10
Nodes (13): BreakerModifiers, DrawdownBreaker, modifiers_for(), Deletion Log (Phase 5), Dual Paper Harness Deletions (Recoverable via `pre-dual-paper-v3`), S06 Cleanup Deletions (Recoverable via `pre-s06-cleanup`), V2 Rebuild Deletions (Recoverable via `pre-rebuild-v2`), ADR 0002: Switch to `S06_gem_plus_gold` (Amendment A3) and Prune Superseded Code (+5 more)

### Community 31 - "page.tsx"
Cohesion: 0.14
Nodes (17): Home(), tabTitles, AuthContext, AuthContextValue, useAuth(), LoginPage(), SettingsTab(), Sidebar() (+9 more)

### Community 35 - "fetch_spy_regime"
Cohesion: 0.20
Nodes (5): estimate_vwap(), _fetch(), fetch_spy_returns(), _retry(), _rotate_yf_session()

### Community 36 - "trader-skill/trader-alerts/alerts.py"
Cohesion: 0.11
Nodes (30): AlertError, cmd_add(), cmd_check(), cmd_clock(), cmd_list(), cmd_quote(), cmd_reset(), _dedupe() (+22 more)

### Community 37 - "scheduler.py"
Cohesion: 0.11
Nodes (12): trigger_paper_strategy_run(), _fetch_live_prices_from_ibkr(), _is_paper_automation_allowed(), job_daily_reconciliation(), job_eod_snapshot(), job_exit_monitor(), job_tauric_agents_cycle(), job_trader_skill_weekly_scan() (+4 more)

### Community 38 - "market_calendar.py"
Cohesion: 0.16
Nodes (11): is_market_open(), _easter_sunday(), get_nyse_early_closes(), get_nyse_holidays(), get_session_info(), is_nyse_market_open(), is_nyse_trading_day(), _last_weekday_of_month() (+3 more)

### Community 40 - "data_layer.py"
Cohesion: 0.13
Nodes (4): clear_all_caches(), fetch_sector_etf_returns(), get_cache_stats(), reset_yfinance_block()

### Community 41 - "run_all.py"
Cohesion: 0.18
Nodes (5): _bootstrap_ci(), compute_consistency(), compute_core_metrics(), compute_market_dependence(), ibkr_commission()

### Community 42 - "trader-skill/trader-analyst/facts.py"
Cohesion: 0.08
Nodes (24): analyse(), changes(), clean_title(), _date(), exhibit_name(), facts_for(), FactsError, Fetcher (+16 more)

### Community 43 - "16-Strategy $5k Spectrum Backtest Report (2008–2026)"
Cohesion: 0.25
Nodes (7): 16-Strategy $5k Spectrum Backtest Report (2008–2026), 1. Master Comparison Table (Primary: 0.10% Slippage), 2. Period Breakdown (CAGR / Max DD), 3. Slippage Sensitivity Grid (CAGR / Max DD), 4. Monte Carlo Block Bootstrap (2,000 sims, 21-day blocks), 5. Monthly Returns (%) — Highest-CAGR Passing Strategy: `S06 S06_gem_plus_gold`, 5. Monthly Returns (%) — Highest-Sharpe Passing Strategy: `S08 S08_core_sat_voltarget`

### Community 44 - "Next.js Environment Declarations"
Cohesion: 0.33
Nodes (6): ATR-Based Trailing Stop & Profit Targets, Dual-Model AI Review Layer (Gemini & DeepSeek), Gap-Down Veto Circuit Breaker, Market Regime Filter (SPY 200 SMA & VIX), Momentum Swing Trading Strategy, Sector Relative Strength Filter

### Community 45 - "V2 Amendment A3 Backtest (`S06_gem_plus_gold`) — Gate: **PASSED**"
Cohesion: 0.25
Nodes (7): Monte Carlo (2,000 block-bootstrap sims, 21d blocks): median max DD 28.6%, 95th pct 43.4% (Gate < 45%)., Monthly returns (%), Periods (Strategy vs Benchmarks), Primary Strategy vs Benchmarks, Slippage Grid (Primary Config), V2 Amendment A3 Backtest (`S06_gem_plus_gold`) — Gate: **PASSED**, Variant Comparison (0.10% Slippage — Breaker & 6× ATR Stop Ablation)

### Community 47 - "os"
Cohesion: 0.21
Nodes (6): call_gemini_weekly_scan(), load(), DesktopConfig, Cli, run(), every_text_file()

### Community 51 - "IBKRClient"
Cohesion: 0.12
Nodes (4): _make_open_trade(), TestIBKROrderCleanup, get_ib_port(), IBKRClient

### Community 52 - "skills/trader-analyst/facts.py"
Cohesion: 0.09
Nodes (24): analyse(), changes(), clean_title(), _date(), exhibit_name(), facts_for(), FactsError, Fetcher (+16 more)

### Community 71 - "Architecture Deepening & Cleanup Spec"
Cohesion: 0.50
Nodes (3): Architecture Deepening & Cleanup Spec, Goal, Scope

### Community 72 - "trader_skill/trader-analyst/facts.py"
Cohesion: 0.09
Nodes (24): analyse(), changes(), clean_title(), _date(), exhibit_name(), facts_for(), FactsError, Fetcher (+16 more)

### Community 74 - "skills/trader-broker/ticket.py"
Cohesion: 0.13
Nodes (28): amount_numbers(), apply_fill(), cmd_approve(), cmd_decline(), cmd_fill(), cmd_log(), cmd_result(), cmd_show() (+20 more)

### Community 75 - "data_loader.py"
Cohesion: 0.13
Nodes (10): _ensure_cache_dir(), fetch_liquid_us_universe(), fetch_yahoo_daily(), load_all_market_data(), _api_key(), build_survivorship_free_stock_sample(), _fetch_pair(), fetch_eodhd_eod() (+2 more)

### Community 78 - "run_16_strategies.py"
Cohesion: 0.09
Nodes (22): benchmarks(), get_rebalance_dates(), load_bars(), main(), metrics(), monthly_table(), S01_CashBondTrend, S02_AllWeatherRP (+14 more)

### Community 79 - "run_v2.py"
Cohesion: 0.20
Nodes (8): benchmarks(), eval_variant(), load(), main(), metrics(), month_end_signal_dates(), monthly_table(), run()

### Community 80 - "3. Pre-Registered Candidates & Grids (<= 24 Variants Each)"
Cohesion: 0.20
Nodes (9): 1. Cost Scenarios & Capital Rules, 2. Evaluation Periods & Locked Holdout, 3. Pre-Registered Candidates & Grids (<= 24 Variants Each), 4. Qualification Gates (at `>= 0.10%` per-side slippage), S1: Low-Turnover ETF Trend & Dual-Momentum Blend with Vol Targeting, S2: Monthly Sector & Factor ETF Momentum Rotation, S3: Slow Single-Stock Momentum (Survivorship-Free Data), S4: Control — Existing Entries with Long Holds (+1 more)

### Community 82 - "trader_skill_strategy.py"
Cohesion: 0.06
Nodes (25): PendingExitIntent, fetch_ohlcv(), is_near_earnings(), check_exit_conditions(), check_market_linked_exit_trigger(), _compute_atr(), compute_chandelier_trail(), compute_initial_stop() (+17 more)

### Community 83 - "Blitz Trader — Design System (`Operate` Mode)"
Cohesion: 0.50
Nodes (3): Aesthetic & Hierarchy, Blitz Trader — Design System (`Operate` Mode), Tokens & Accessibility Floor

### Community 84 - "Blitz Trader — Product Context"
Cohesion: 0.50
Nodes (3): Blitz Trader — Product Context, Core Surfaces, Purpose

### Community 85 - "trader_skill/trader-broker/ticket.py"
Cohesion: 0.13
Nodes (28): amount_numbers(), apply_fill(), cmd_approve(), cmd_decline(), cmd_fill(), cmd_log(), cmd_result(), cmd_show() (+20 more)

### Community 86 - "fetch_spy_regime"
Cohesion: 0.20
Nodes (5): compute_regime_status(), fetch_spy_regime(), fetch_vix(), _is_valid_spy_dict(), _is_valid_vix_dict()

### Community 87 - "trader-skill/trader-broker/ticket.py"
Cohesion: 0.13
Nodes (28): amount_numbers(), apply_fill(), cmd_approve(), cmd_decline(), cmd_fill(), cmd_log(), cmd_result(), cmd_show() (+20 more)

### Community 91 - "fetch_fundamentals"
Cohesion: 0.33
Nodes (3): fetch_fundamentals(), fetch_fundamentals_batch(), resolve_gics_sector()

### Community 92 - "skills/trader-tax/lots.py"
Cohesion: 0.15
Nodes (28): anniversary(), cmd_harvest(), cmd_report(), cmd_sell(), cmd_wash(), day(), disallowed(), family() (+20 more)

### Community 93 - "Phase 2 Strategy Decision Report"
Cohesion: 0.33
Nodes (5): 1. Qualification Gate Summary (72 Pre-Registered Variants + S4 Control), 2. Top Variant per Family vs Controls (0.10% Slippage + IBKR Fixed), 3. Survivorship Bias Quantification (S3 PIT vs Survivors-Only), 4. Recommendation, Phase 2 Strategy Decision Report

### Community 94 - "_finnhub_get"
Cohesion: 0.29
Nodes (5): _fetch(), _fetch(), _finnhub_get(), _finnhub_rate_check(), _get_finnhub_api_key()

### Community 95 - "V2 Amendment A2 Backtest (`T1_growth_defensive_v2`) — Gate: **FAILED**"
Cohesion: 0.25
Nodes (7): Monte Carlo (2,000 block-bootstrap sims): median max DD 25.1%, 95th pct 41.3%., Monthly returns (%), Periods (Strategy vs Benchmarks), Sensitivity (full grid), Slippage grid, Take-profit comparison (OOS 2017+), V2 Amendment A2 Backtest (`T1_growth_defensive_v2`) — Gate: **FAILED**

### Community 98 - "trader_skill/trader-tax/lots.py"
Cohesion: 0.15
Nodes (28): anniversary(), cmd_harvest(), cmd_report(), cmd_sell(), cmd_wash(), day(), disallowed(), family() (+20 more)

### Community 107 - "V2 Tier-1 backtest: Sleeve A + B, pre-registered parameters (PREREGISTRATION_V2.md + A1)"
Cohesion: 0.50
Nodes (3): V2 Tier-1 backtest: Sleeve A + B, pre-registered parameters (PREREGISTRATION_V2.md + A1), What this means, Why it fails (diagnosis, not a fix)

### Community 108 - "Phase Outcomes"
Cohesion: 0.50
Nodes (3): Operational Recommendation, Phase Outcomes, Strategy Rebuild Retrospective

### Community 110 - "trader-skill/trader-tax/lots.py"
Cohesion: 0.15
Nodes (28): anniversary(), cmd_harvest(), cmd_report(), cmd_sell(), cmd_wash(), day(), disallowed(), family() (+20 more)

### Community 117 - "trader_skill/trader-news/news.py"
Cohesion: 0.10
Nodes (22): cik_map(), collect(), dedupe(), Fetcher, fingerprint(), _json_ready(), load_json(), _local() (+14 more)

### Community 133 - "trader-skill/trader-news/news.py"
Cohesion: 0.10
Nodes (22): cik_map(), collect(), dedupe(), Fetcher, fingerprint(), _json_ready(), load_json(), _local() (+14 more)

### Community 134 - "skills/trader-news/news.py"
Cohesion: 0.11
Nodes (20): cik_map(), collect(), dedupe(), Fetcher, fingerprint(), _json_ready(), load_json(), _local() (+12 more)

### Community 135 - "skills/trader-pelosi/ptr.py"
Cohesion: 0.11
Nodes (23): _amount(), describe(), download(), _fetch_and_read(), _finish(), iso(), load_index(), load_state() (+15 more)

### Community 136 - "trader_skill/trader-pelosi/ptr.py"
Cohesion: 0.12
Nodes (23): _amount(), describe(), download(), _fetch_and_read(), _finish(), iso(), load_index(), load_state() (+15 more)

### Community 137 - "trader-skill/trader-pelosi/ptr.py"
Cohesion: 0.12
Nodes (23): _amount(), describe(), download(), _fetch_and_read(), _finish(), iso(), load_index(), load_state() (+15 more)

### Community 138 - "offline"
Cohesion: 0.09
Nodes (8): Changes, Filers, offline(), quarter(), ReelNumbers, Rules, run(), Tickers

### Community 139 - "skills/trader-budget/size.py"
Cohesion: 0.12
Nodes (17): allocate(), load_config(), load_prices(), main(), money(), normalise(), _num(), orders_from() (+9 more)

### Community 140 - "trader_skill/trader-budget/size.py"
Cohesion: 0.12
Nodes (17): allocate(), load_config(), load_prices(), main(), money(), normalise(), _num(), orders_from() (+9 more)

### Community 141 - "trader-skill/trader-budget/size.py"
Cohesion: 0.12
Nodes (17): allocate(), load_config(), load_prices(), main(), money(), normalise(), _num(), orders_from() (+9 more)

### Community 142 - "test_risk.py"
Cohesion: 0.16
Nodes (9): Account, buy(), cfg(), Cli, Limits, reasons(), reel_orders(), TheReel (+1 more)

### Community 143 - "cfg"
Cohesion: 0.21
Nodes (5): cfg(), dollars(), rows(), Rules, TheReel

### Community 144 - "trader_skill/trader-copycat/edgar13f.py"
Cohesion: 0.14
Nodes (12): _common(), figi_lookup(), find_bundled(), load_filers(), load_overrides(), _local(), main(), norm_ticker() (+4 more)

### Community 145 - "hashlib"
Cohesion: 0.19
Nodes (12): account(), check(), _f(), fingerprint(), main(), money(), _num(), _pct() (+4 more)

### Community 146 - "re"
Cohesion: 0.13
Nodes (10): class_letter(), figi_lookup(), load_overrides(), name_keys(), norm_name(), norm_ticker(), parse_figi(), TickerIndex (+2 more)

### Community 147 - "skills/trader-risk/check.py"
Cohesion: 0.20
Nodes (12): account(), check(), _f(), fingerprint(), main(), money(), _num(), _pct() (+4 more)

### Community 148 - "argparse"
Cohesion: 0.19
Nodes (12): add_prices(), check(), check_rules(), _fmt(), load_metrics(), load_rules(), main(), rank() (+4 more)

### Community 149 - "trader-skill/trader-risk/check.py"
Cohesion: 0.20
Nodes (12): account(), check(), _f(), fingerprint(), main(), money(), _num(), _pct() (+4 more)

### Community 150 - "EdgarError"
Cohesion: 0.17
Nodes (6): EdgarError, Fetcher, _fetcher(), info_table_name(), pick_filing(), user_agent()

### Community 151 - "trader_skill/trader-screener/screen.py"
Cohesion: 0.21
Nodes (12): add_prices(), check(), check_rules(), _fmt(), load_metrics(), load_rules(), main(), rank() (+4 more)

### Community 152 - "skills/trader-rebalance/rebalance.py"
Cohesion: 0.24
Nodes (12): capped_targets(), clean(), fmt_qty(), holdings_of(), main(), money(), _n(), parse_targets() (+4 more)

### Community 153 - "trader_skill/trader-rebalance/rebalance.py"
Cohesion: 0.24
Nodes (12): capped_targets(), clean(), fmt_qty(), holdings_of(), main(), money(), _n(), parse_targets() (+4 more)

### Community 154 - "trader-skill/trader-rebalance/rebalance.py"
Cohesion: 0.24
Nodes (12): capped_targets(), clean(), fmt_qty(), holdings_of(), main(), money(), _n(), parse_targets() (+4 more)

### Community 155 - "setup"
Cohesion: 0.21
Nodes (6): Cli, Drift, orders(), read(), setup(), TheReel

### Community 156 - "ParseReport"
Cohesion: 0.19
Nodes (4): NewSinceLastCheck, ParseReport, run(), text()

### Community 157 - "run_dual_paper_backtest.py"
Cohesion: 0.24
Nodes (6): benchmarks(), load_bars(), main(), metrics(), monthly_table(), TraderSkillQuantCore

### Community 158 - "load_quarter"
Cohesion: 0.15
Nodes (8): archive_url(), cik10(), info_table_name(), list_filings(), load_quarter(), pick_filing(), search_sec(), value_multiplier()

### Community 159 - "EdgarError"
Cohesion: 0.24
Nodes (4): EdgarError, Fetcher, _fetcher(), user_agent()

### Community 160 - "layout.tsx"
Cohesion: 0.15
Nodes (12): metadata, RootLayout(), viewport, AuthProvider(), dependencies, next@^16.4.6, react@19.2.4, react-dom@19.2.4 (+4 more)

### Community 162 - "TickerIndex"
Cohesion: 0.17
Nodes (6): class_letter(), load_company_tickers(), name_keys(), norm_name(), ticker_index(), TickerIndex

### Community 163 - "Rules"
Cohesion: 0.18
Nodes (3): Calendar, ny(), Rules

### Community 164 - "pf"
Cohesion: 0.24
Nodes (4): Lots, pf(), prices(), WashSales

### Community 165 - "_run"
Cohesion: 0.24
Nodes (8): aggregate(), build(), diff(), parse_info_table(), _positions(), pretty_name(), resolve_tickers(), _run()

### Community 166 - "Sidebar.tsx"
Cohesion: 0.24
Nodes (8): NavItemDef, navItems, Props, apiRequest(), ApiRequestError, AuthFetchFn, GateMode, Tab

### Community 167 - "trader-copycat"
Cohesion: 0.18
Nodes (10): Example: the reel, Safety, Step 1: find the investor, Step 2: read the latest quarter, Step 3: what changed, Step 4: write the targets, The rules, trader-copycat (+2 more)

### Community 168 - "trader-pelosi"
Cohesion: 0.18
Nodes (10): Example: the reel's alert, Safety, Step 1: what has been filed, Step 2: watch for new ones, Step 3: read a report, The rules, The Senate: the manual route, trader-pelosi (+2 more)

### Community 169 - "trader-copycat"
Cohesion: 0.18
Nodes (10): Example: the reel, Safety, Step 1: find the investor, Step 2: read the latest quarter, Step 3: what changed, Step 4: write the targets, The rules, trader-copycat (+2 more)

### Community 170 - "trader-pelosi"
Cohesion: 0.18
Nodes (10): Example: the reel's alert, Safety, Step 1: what has been filed, Step 2: watch for new ones, Step 3: read a report, The rules, The Senate: the manual route, trader-pelosi (+2 more)

### Community 171 - "PortfolioTab.tsx"
Cohesion: 0.22
Nodes (10): Account, AuthFetch, DailyPnlPoint, ExchangeRateData, fmt(), fmtSigned(), PnlHistory, PortfolioData (+2 more)

### Community 172 - "trader-copycat"
Cohesion: 0.18
Nodes (10): Example: the reel, Safety, Step 1: find the investor, Step 2: read the latest quarter, Step 3: what changed, Step 4: write the targets, The rules, trader-copycat (+2 more)

### Community 173 - "trader-pelosi"
Cohesion: 0.18
Nodes (10): Example: the reel's alert, Safety, Step 1: what has been filed, Step 2: watch for new ones, Step 3: read a report, The rules, The Senate: the manual route, trader-pelosi (+2 more)

### Community 174 - "trader-alerts"
Cohesion: 0.20
Nodes (9): Example: the reel's portfolio, Quotes, Rule types, Safety, Steps, The NYSE clock, trader-alerts, What it never does (+1 more)

### Community 175 - "trader-budget"
Cohesion: 0.20
Nodes (9): Example: the reel, Rules, Safety, Step 1: set the rules once, Step 2: size it, Step 3: show the user, trader-budget, What it never does (+1 more)

### Community 177 - "trader-alerts"
Cohesion: 0.20
Nodes (9): Example: the reel's portfolio, Quotes, Rule types, Safety, Steps, The NYSE clock, trader-alerts, What it never does (+1 more)

### Community 178 - "trader-budget"
Cohesion: 0.20
Nodes (9): Example: the reel, Rules, Safety, Step 1: set the rules once, Step 2: size it, Step 3: show the user, trader-budget, What it never does (+1 more)

### Community 179 - "PaperPortfolioTab.tsx"
Cohesion: 0.27
Nodes (9): fmtSignedUsd(), fmtUsd(), PaperPortfolioTab(), PaperStrategiesResponse, PaperStrategyId, PaperTradeRow, TauricCredits, VirtualPosition (+1 more)

### Community 182 - "raw"
Cohesion: 0.27
Nodes (3): Feeds, raw(), Tagging

### Community 184 - "Screen"
Cohesion: 0.22
Nodes (3): companies(), Prices, Screen

### Community 185 - "trader-alerts"
Cohesion: 0.20
Nodes (9): Example: the reel's portfolio, Quotes, Rule types, Safety, Steps, The NYSE clock, trader-alerts, What it never does (+1 more)

### Community 186 - "trader-budget"
Cohesion: 0.20
Nodes (9): Example: the reel, Rules, Safety, Step 1: set the rules once, Step 2: size it, Step 3: show the user, trader-budget, What it never does (+1 more)

### Community 187 - "copy_weights"
Cohesion: 0.25
Nodes (7): combine_classes(), copy_weights(), is_stock(), _money(), render_diff(), render_holdings(), _shares()

### Community 189 - "trader-analyst"
Cohesion: 0.25
Nodes (7): Example: the reel's top holding, Safety, Steps, The rules, trader-analyst, What it never does, What it reads and writes

### Community 190 - "trader-broker"
Cohesion: 0.25
Nodes (7): Example: the reel, Safety, Setup A: Alpaca (official MCP server, Claude Desktop), Setup B: Interactive Brokers (connector in Claude's directory), Steps, for each order, trader-broker, What it never does

### Community 191 - "trader-news"
Cohesion: 0.25
Nodes (7): Example: the reel's portfolio, Safety, Steps, The rules, trader-news, What it never does, What it reads and writes

### Community 192 - "trader-rebalance"
Cohesion: 0.25
Nodes (7): Example: the reel's portfolio, How it decides, Safety, Steps, trader-rebalance, What it never does, What it reads and writes

### Community 193 - "trader-risk"
Cohesion: 0.25
Nodes (7): Example: the reel, Safety, Steps, The checks, trader-risk, What it never does, What it reads and writes

### Community 194 - "trader-screener"
Cohesion: 0.25
Nodes (7): Example: the reel's five, Safety, Steps, The rules file, trader-screener, What it never does, What it reads and writes

### Community 195 - "trader-tax"
Cohesion: 0.25
Nodes (7): Example: the reel's portfolio, Safety, Steps, The rules it applies (US federal, arithmetic only), trader-tax, What it never does, What it reads and writes

### Community 196 - "trader-analyst"
Cohesion: 0.25
Nodes (7): Example: the reel's top holding, Safety, Steps, The rules, trader-analyst, What it never does, What it reads and writes

### Community 197 - "trader-broker"
Cohesion: 0.25
Nodes (7): Example: the reel, Safety, Setup A: Alpaca (official MCP server, Claude Desktop), Setup B: Interactive Brokers (connector in Claude's directory), Steps, for each order, trader-broker, What it never does

### Community 198 - "trader-news"
Cohesion: 0.25
Nodes (7): Example: the reel's portfolio, Safety, Steps, The rules, trader-news, What it never does, What it reads and writes

### Community 199 - "trader-rebalance"
Cohesion: 0.25
Nodes (7): Example: the reel's portfolio, How it decides, Safety, Steps, trader-rebalance, What it never does, What it reads and writes

### Community 200 - "trader-risk"
Cohesion: 0.25
Nodes (7): Example: the reel, Safety, Steps, The checks, trader-risk, What it never does, What it reads and writes

### Community 201 - "trader-screener"
Cohesion: 0.25
Nodes (7): Example: the reel's five, Safety, Steps, The rules file, trader-screener, What it never does, What it reads and writes

### Community 202 - "trader-tax"
Cohesion: 0.25
Nodes (7): Example: the reel's portfolio, Safety, Steps, The rules it applies (US federal, arithmetic only), trader-tax, What it never does, What it reads and writes

### Community 203 - "Dual-Strategy Paper Harness — Honest Deterministic Backtest (2008–2026)"
Cohesion: 0.25
Nodes (7): Dual-Strategy Paper Harness — Honest Deterministic Backtest (2008–2026), Honesty & Backtesting Scope Limitations, Monte Carlo ($5k, 2,000 block-bootstrap sims): median Max DD 45.9%, 95th pct 70.6%., Monthly Returns (%) — $5k Primary, Periods ($5k vs Benchmarks), Primary Results (0.10% Slippage), Slippage Grid ($5,000)

### Community 204 - "marketplace.json"
Cohesion: 0.25
Nodes (7): description, name, owner, name, url, plugins, $schema

### Community 205 - "The Trader skill"
Cohesion: 0.25
Nodes (7): Files, Fine print, How to use it, Install, The eleven, The tools, The Trader skill

### Community 206 - "run"
Cohesion: 0.32
Nodes (3): Cli, LaggingData, run()

### Community 208 - "trader-analyst"
Cohesion: 0.25
Nodes (7): Example: the reel's top holding, Safety, Steps, The rules, trader-analyst, What it never does, What it reads and writes

### Community 209 - "trader-broker"
Cohesion: 0.25
Nodes (7): Example: the reel, Safety, Setup A: Alpaca (official MCP server, Claude Desktop), Setup B: Interactive Brokers (connector in Claude's directory), Steps, for each order, trader-broker, What it never does

### Community 210 - "trader-news"
Cohesion: 0.25
Nodes (7): Example: the reel's portfolio, Safety, Steps, The rules, trader-news, What it never does, What it reads and writes

### Community 211 - "trader-rebalance"
Cohesion: 0.25
Nodes (7): Example: the reel's portfolio, How it decides, Safety, Steps, trader-rebalance, What it never does, What it reads and writes

### Community 212 - "trader-risk"
Cohesion: 0.25
Nodes (7): Example: the reel, Safety, Steps, The checks, trader-risk, What it never does, What it reads and writes

### Community 213 - "trader-screener"
Cohesion: 0.25
Nodes (7): Example: the reel's five, Safety, Steps, The rules file, trader-screener, What it never does, What it reads and writes

### Community 214 - "trader-tax"
Cohesion: 0.25
Nodes (7): Example: the reel's portfolio, Safety, Steps, The rules it applies (US federal, arithmetic only), trader-tax, What it never does, What it reads and writes

### Community 216 - "TradeHistoryTab.tsx"
Cohesion: 0.47
Nodes (5): AuthFetch, fmt(), fmtSigned(), TradeHistoryTab(), TradeItem

### Community 217 - "scripts"
Cohesion: 0.33
Nodes (6): scripts, build, dev, lint, start, typecheck

## Knowledge Gaps
- **22 isolated node(s):** `ATR-Based Trailing Stop & Profit Targets`, `Dual-Model AI Review Layer (Gemini & DeepSeek)`, `Gap-Down Veto Circuit Breaker`, `Sector Relative Strength Filter`, `IB Gateway Headless Docker` (+17 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 1282 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **97 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `IBKRClient` connect `IBKRClient` to `IBKRClient`, `.verify_mode_account`, `scheduler.py`, `data_layer.py`, `round_to_tick`, `api_server.py`, `models.py`, `.start_keepalive`?**
  _High betweenness centrality (0.029) - this node is a cross-community bridge._
- **What connects `ATR-Based Trailing Stop & Profit Targets`, `Dual-Model AI Review Layer (Gemini & DeepSeek)`, `Gap-Down Veto Circuit Breaker` to the rest of the system?**
  _22 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `test_dual_paper_strategies.py` be split into smaller, more focused modules?**
  _Cohesion score 0.13227513227513227 - nodes in this community are weakly interconnected._
- **Why does `pf()` connect `pf` to `json`, `os`?**
  _High betweenness centrality (0.012) - this node is a cross-community bridge._
- **Should `IBKRClient` be split into smaller, more focused modules?**
  _Cohesion score 0.09971509971509972 - nodes in this community are weakly interconnected._
- **Why does `main()` connect `run_16_strategies.py` to `trader_skill/trader-alerts/alerts.py`, `data_loader.py`, `json`, `HarnessEngine`?**
  _High betweenness centrality (0.011) - this node is a cross-community bridge._
- **Should `datetime` be split into smaller, more focused modules?**
  _Cohesion score 0.058823529411764705 - nodes in this community are weakly interconnected._