# Current System Architecture (Dual-Strategy Paper Testing Harness)

## 1. Entry Points & Schedule
- **Backend API & Scheduler**: [api_server.py](file:///c:/Users/lucas/projects/automated-trader/backend/api_server.py) (FastAPI + APScheduler + IBKR keepalive).
- **Scheduler** ([scheduler.py](file:///c:/Users/lucas/projects/automated-trader/backend/scheduler.py), Eastern Time):
  - `Mon 08:30 ET` `trader_skill_weekly_scan` — Strategy 1 (`trader_skill_weekly`) weekly NASDAQ pre-open scan & automated paper order placement.
  - `Mon–Fri 09:00–15:55 / 5m` `exit_monitor` — Strategy 1 restored exit monitor (`exit_engine.py` + `mean_reversion_engine.py`) with all 4 legacy caveats fixed.
  - `Mon & Thu 09:45 ET` `tauric_agents_cycle` — Strategy 2 (`tauric_agents`) Tauric TradingAgents cycle with sliding-window rate limiter and 90% credit circuit breaker.
  - `Mon–Fri 16:15 ET` `eod_snapshot` — DB-tracked virtual `$50,000` paper snapshots (`StrategyAccountSnapshot`) for both strategies + live `AccountSnapshot`.
  - `Mon–Fri 16:25 ET` `daily_reconciliation` — broker vs DB reconciliation.
  - `Sat 09:00 ET` `weekly_report` — observational weekly report.

## 2. Dual Paper Virtual Sub-Accounts & Strategies
- **Virtual Accounting** ([paper_accounts.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/paper_accounts.py)): Both `trader_skill_weekly` and `tauric_agents` start at `$50,000.00 USD` strictly in DB (`virtual_net_liq = 50_000 + realised_pnl + unrealised_pnl - open_fees`). No global IBKR position cap; shared-ticker exits isolate shares and `stop_order_id` per `strategy_id`.
- **Strategy 1** ([trader_skill_strategy.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/trader_skill_strategy.py) + vendored `backend/vendor/trader_skill/` + [exit_engine.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/exit_engine.py)): Weekly NASDAQ scan (`GEMINI_API_KEY`) → automated DAY limit buys with attached native GTC stops + TP1/TP2 targets → 5-minute exit monitor.
- **Strategy 2** ([tauric_strategy.py](file:///c:/Users/lucas/projects/automated-trader/backend/strategy/tauric_strategy.py)): `https://api.tauric.ai` (`TAURIC_API_KEY` backend-only) thesis + technicals + `model="tauric"` decision → automated paper buys/sells with persisted `TauricCreditLedger` (3,000 data / 7,000 AI caps, 90% hard circuit breaker).
- **Live Account**: Completely independent live IBKR screen and accounting (`PortfolioTab.tsx`), unaffected by paper virtual balances.

## 3. Frontend
Next.js 16 dashboard with top-level **Paper Screen** / **Live Screen** switcher:
- **Paper Screen** ([PaperPortfolioTab.tsx](file:///c:/Users/lucas/projects/automated-trader/frontend/components/PaperPortfolioTab.tsx)): Two dedicated strategy tabs (`Strategy 1: Trader-Skill Weekly` and `Strategy 2: Tauric TradingAgents`), each showing its `$50,000` virtual Net Liq, Cash, Open/Realised P&L, Fees, Open Positions, Trades, Tauric Credit Budget bar (Tab 2), Run Now, Legacy S06 Liquidation, and Kill Switch.
- **Live Screen** ([PortfolioTab.tsx](file:///c:/Users/lucas/projects/automated-trader/frontend/components/PortfolioTab.tsx)): Clean live IBKR monitoring + Kill Switch (all `S06_gem_plus_gold` and promotion-gate UI removed).
