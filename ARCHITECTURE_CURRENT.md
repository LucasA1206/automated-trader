# Current System Architecture (`strategy-rebuild` Baseline)

## 1. Entry Points
- **Backend API & Scheduler**: [api_server.py](file:///c:/Users/lucas/projects/automated-trader/backend/api_server.py) (FastAPI + lifespan startup for APScheduler and IBKR keepalive).
- **Scheduler**: [scheduler.py](file:///c:/Users/lucas/projects/automated-trader/backend/scheduler.py) (`pre_market_scan` 06:30 ET, `exit_monitor` 09:30–16:00 ET every 5m, `entry_monitor` 09:30–15:30 ET every 5m, `eod_snapshot` 16:15 ET, `risk_and_shadow_monitor` every 5m, `weekly_report` Sat 09:00 ET).
- **Orchestrator**: [jobs.py](file:///c:/Users/lucas/projects/automated-trader/backend/jobs.py) (`job_pre_market_scan`, `job_entry_monitor`, `job_manual_entry_monitor`, `job_exit_monitor`, `job_eod_snapshot`, `job_risk_and_shadow_monitor`, `job_weekly_report`).
- **Broker Client**: [trader.py](file:///c:/Users/lucas/projects/automated-trader/backend/trader.py) (`IBKRClient` via `ib_insync`, paper port `4004` / live port `4003`, persistent keepalive).
- **Standalone / CLI**: [run_scan.py](file:///c:/Users/lucas/projects/automated-trader/run_scan.py).

## 2. Data Flow (Scan to Order)
1. `job_pre_market_scan` checks `market_calendar.is_nyse_trading_day()`, fetches SPY/`^VIX` regime via `data_layer.compute_regime_status()`, loads Nasdaq screener universe, applies `universe_filter.run_universe_filter()`, scores via `scoring_engine.score_all_candidates()`, optionally reviews via `ai_layer`, and stages `_pending_candidates` + `AIPick` / `ScanResult`.
2. `job_entry_monitor` checks `RiskEngine` + `derisk_engine` + `market_state.check_spy_intraday_confirmation()`, computes ATR sizing/stops in `entry_engine.prepare_entry_order()`, and places bracket/buy+stop orders via `IBKRClient`.
3. `job_exit_monitor` evaluates `exit_engine.check_exit_conditions()`, manages `PendingExitIntent` across market closures, and cancels all open orders for a ticker on full exit.

## 3. Database Schema (`backend/models.py`)
13 tables: `trades`, `ai_picks`, `scan_results`, `trade_journal_entries`, `system_logs`, `settings`, `account_snapshots`, `shadow_evaluations`, `system_alerts`, `derisk_state`, `derisk_events`, `weekly_reports`, `pending_exit_intents`. (Note: `DataHealthCheck` / `data_quality.py` was removed in a prior cleanup; recoverable from `legacy-strategy-v1` if restored for stop reconciliation.)

## 4. Config & Deployment Targets
- **Config**: `backend/strategy/config.py` (`DEFAULT_CONFIG`) persisted & overridden in DB `settings` table.
- **Deploy**: Railway (`backend/` FastAPI + PostgreSQL plugin `DATABASE_URL` + `gnzsnz/ib-gateway` Docker), Docker Compose (`docker-compose.yml`), Vercel (`frontend/` Next.js 16 App Router).

## 5. Keep vs. Replace Boundary
- **Infrastructure to Keep**: `api_server.py` (transport/auth), `auth.py`, `security.py`, `database.py`, `models.py`, `scheduler.py`, `trader.py` (`IBKRClient`), `services/broker_actions.py`, `strategy/market_calendar.py`, `strategy/risk_engine.py`, `strategy/derisk_engine.py`, `strategy/alerting.py`, `strategy/journal.py`, `strategy/weekly_report.py`, `strategy/shadow_tracker.py`, `strategy/data_providers.py`, `frontend/` shell & auth.
- **Strategy Layer to Replace**: `strategy/scoring_engine.py` (11-component score), `strategy/universe_filter.py` (legacy filters), `strategy/entry_engine.py`, `strategy/exit_engine.py` (short-hold exits), `strategy/mean_reversion_engine.py` (if unreferenced), `strategy/backtest_engine.py` (divergent legacy simulator), and scan/entry/exit strategy logic inside `jobs.py`.
