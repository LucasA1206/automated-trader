# Current System Architecture (V2 Automated Systematic Trader)

## 1. Entry Points
- **Backend API & Scheduler**: [api_server.py](file:///c:/Users/lucas/projects/automated-trader/backend/api_server.py) (FastAPI + lifespan startup for APScheduler and IBKR keepalive; read-only monitoring + kill switch).
- **Scheduler**: [scheduler.py](file:///c:/Users/lucas/projects/automated-trader/backend/scheduler.py):
  - `09:35 ET` Mon–Fri `market_open_execution` — executes queued `PendingExitIntent`s, runs `AutomatedExecutor`, places protective GTC stops, and evaluates the paper-to-live promotion gate.
  - `16:15 ET` Mon–Fri `eod_snapshot` — captures daily NetLiquidation snapshot.
  - `16:25 ET` Mon–Fri `daily_reconciliation` — reconciles IBKR positions, open orders, protective stops (`StopCoverageStatus`), and cash against DB.
  - `Sat 09:00 ET` `weekly_report` — generates observational narrative weekly report (never decides trades).
- **Broker Client**: [trader.py](file:///c:/Users/lucas/projects/automated-trader/backend/trader.py) (`IBKRClient` via `ib_insync`, paper port `4004` / live port `4003`, `DU*`/`U*` mode-verified account lock, historical bars, and tradability checks).

## 2. V2 Strategy, Risk & Data Architecture
- **Strategy**: [tiered_strategy.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/tiered_strategy.py) (`T1_growth_defensive_v2`, Amendment A2 in [PREREGISTRATION_V2.md](file:///c:/Users/lucas/projects/automated-trader/PREREGISTRATION_V2.md)):
  - **Sleeve A-Growth (75%)**: Monthly rotation across `SPY, QQQ, XLK, EFA, EEM` ranked by 12-1m return / 63d realised vol, filtered by 200d SMA (2% exit hysteresis), SPY 200d trend filter, and T-bill absolute momentum hurdle; top 3 inverse-vol weighted.
  - **Sleeve B-Defensive (25%)**: `GLD` + `IEF` above 10-month (210d) SMA (2% exit hysteresis), else `BIL`.
  - **Tier 2 Scaffolding**: [tier2_sleeves.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/tier2_sleeves.py) (`Sleeve C-Premium` at ≥$50k, `Sleeve D-Trend` at ≥$100k, runtime IBKR permission check with graceful skip + alert).
- **Drawdown Breaker**: [breaker.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/breaker.py) — monotonic equity-curve ladder (L1 15% → 0.5x growth, L2 25% → defensive/T-bill only, L3 40% → flatten & halt), automatic de-escalation for L1/L2 after 21 trading days + SPY trend confirmation.
- **Capital Tiers & Universe Map**: [tiers.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/tiers.py) and [universe_map.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/universe_map.py) (US → ASX/UCITS switch at US$60k NLV with ±10% hysteresis, on rebalance days only, after IBKR tradability + market-data verification).
- **Data Layer**:
  - Live `ProviderChain` ([data_providers.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/data_providers.py)): `IBKR` → `yfinance` → `Alpaca` → `Tiingo`. EODHD is strictly backtest-only (`backend/benchmark/eodhd_loader.py`).
  - Risk-free rate: [fred_provider.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/fred_provider.py) (`DTB3`/`VIXCLS` via `FRED_API_KEY`, fallback to `BIL`/`SGOV`).
  - Fail-closed validator: [data_validation.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/data_validation.py) skips rebalance and alerts on missing/stale/bad bars or cross-source mismatch.
- **Execution, Reconciliation & Promotion**:
  - [executor.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/executor.py): idempotent `(rule, symbol, as_of, side)` order placement, `PendingExitIntent`, GTC protective stops (`6×ATR(20)`), 5% no-trade band.
  - [reconciliation.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/reconciliation.py): daily broker vs DB reconciliation; halts new orders and alerts on divergence.
  - [promotion_gate.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/promotion_gate.py): 6-check automatic paper-to-live gate + emergency Kill Switch (`POST /api/kill-switch`).

## 3. Frontend
Next.js 16 read-only monitoring dashboard (`frontend/components/PortfolioTab.tsx`, `TradeHistoryTab.tsx`, `WeeklyReportsTab.tsx`, `SystemLogsTab.tsx`, `SettingsTab.tsx`): displays positions, equity curve, sleeve weights, drawdown breaker level, rebalance log, paper promotion gate checklist, and the emergency Kill Switch. All manual approval and legacy AI-picks views have been removed.
