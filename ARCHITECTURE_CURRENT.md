# Current System Architecture (V2 Automated Systematic Trader — `S06_gem_plus_gold`)

## 1. Entry Points
- **Backend API & Scheduler**: [api_server.py](file:///c:/Users/lucas/projects/automated-trader/backend/api_server.py) (FastAPI + lifespan startup for APScheduler and IBKR keepalive; read-only monitoring + Kill Switch).
- **Scheduler**: [scheduler.py](file:///c:/Users/lucas/projects/automated-trader/backend/scheduler.py):
  - `09:35 ET` Mon–Fri `market_open_execution` — executes queued `PendingExitIntent`s, runs `AutomatedExecutor`, and evaluates the paper-to-live promotion gate.
  - `16:15 ET` Mon–Fri `eod_snapshot` — captures daily NetLiquidation snapshot.
  - `16:25 ET` Mon–Fri `daily_reconciliation` — reconciles IBKR positions, open orders, and cash against DB.
  - `Sat 09:00 ET` `weekly_report` — generates observational weekly narrative report (never decides trades).
- **Broker Client**: [trader.py](file:///c:/Users/lucas/projects/automated-trader/backend/trader.py) (`IBKRClient` via `ib_insync`, paper port `4004` / live port `4003`, `DU*`/`U*` mode-verified account lock, historical bars, and tradability checks).

## 2. Strategy, Risk & Data Architecture
- **Active Strategy**: [gem_gold_strategy.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/gem_gold_strategy.py) (`S06_gem_plus_gold`, Amendment A3 in [PREREGISTRATION_V2.md](file:///c:/Users/lucas/projects/automated-trader/PREREGISTRATION_V2.md)):
  - **5 Risk-On Slots**: `SPY`, `QQQ`, `EFA`, `EEM`, `GLD` (requires `252d return > cash hurdle` AND `close > 200d SMA`, scored by `0.5 * 126d + 0.5 * 252d`, Top 2 at 50% each).
  - **2 Safe-Haven Slots**: `IEF` if `close > 200d SMA`, else `BIL` (absorbs any unfilled 50% slot).
  - **Cadence**: monthly rebalance on the 1st trading day of each month (prior month-end close signal), 5% no-trade band, `hold_existing=True` mid-month unless breaker escalates. 6× ATR stop disabled (per A3 ablation).
- **Drawdown Breaker**: [breaker.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/breaker.py) — monotonic equity-curve ladder (L1 15% → 0.5x risk-on to BIL, L2 25% → 100% safe-haven/BIL, L3 40% → flatten & halt), automatic de-escalation for L1/L2 after 21 trading days + `SPY > 200d SMA`.
- **Universe Map & Tiers**: [universe_map.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/universe_map.py) (7-slot US → ASX/UCITS switch at US$60k NLV with ±10% hysteresis on rebalance days after IBKR tradability check), [tiers.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/tiers.py), and gated stubs in [tier2_sleeves.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/tier2_sleeves.py).
- **Data Layer**: [data_providers.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/data_providers.py) (`IBKR → yfinance → Alpaca → Tiingo`; EODHD backtest-only), [fred_provider.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/fred_provider.py) (`DTB3`/`VIXCLS` with `BIL`/`SGOV` fallback), [data_validation.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/data_validation.py) (fail-closed validator).
- **Execution, Reconciliation & Promotion**: [executor.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/executor.py), [reconciliation.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/reconciliation.py), [promotion_gate.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/promotion_gate.py) (6-gate automatic paper-to-live promotion backed by `v2_a3_results.json` + emergency Kill Switch `POST /api/kill-switch`).

## 3. Frontend
Next.js 16 read-only monitoring dashboard (`PortfolioTab.tsx`, `TradeHistoryTab.tsx`, `WeeklyReportsTab.tsx`, `SystemLogsTab.tsx`, `SettingsTab.tsx`): displays positions, equity curve, 7-slot trend/momentum table, universe domain, drawdown breaker state, rebalance log, paper-to-live promotion gate progress, and the Kill Switch.
