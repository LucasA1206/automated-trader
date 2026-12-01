# Phase 1: Harness Validation Report

## 1. Fixes Implemented & Proven by Tests (`backend/tests/test_phase1_harness.py` — 6/6 OK)
1. **Unified `Strategy` Interface & Parity (`strategy_base.py`, `harness.py`)**:
   - Defined `Strategy.generate_targets(as_of, data_view, portfolio_state) -> TargetPortfolio` and `HarnessEngine`.
   - `test_truncation_invariance_and_live_backtest_parity`: Verified live signal call and backtest execution produce identical target symbols, and `DataView(full_bars, as_of=t)` matches `DataView(bars[:t], as_of=t)`.
2. **Gap-Aware Stop Fills (`evaluate_bar_stop_and_target`)**:
   - `low <= stop` triggers stop; gap-down (`open < stop`) fills at `open * (1 - gap_stop_slippage_pct)` rather than `stop`; same-bar stop + target resolves stop-first.
   - Proven by `test_gap_aware_stop_and_same_bar_ambiguity`.
3. **Sector Mapping & Loud `> 2%` Unknown Gate (`sector_map.py`)**:
   - Maps ETFs to asset-class tags, supports GICS provider sectors + SEC SIC fallback + manual overrides, and raises `ValueError` if `> 2%` of universe is `"Unknown"`.
   - Caught a real bug in `backend/benchmark/.cache/universe_meta.json`: `160/160 (100.00%)` equities were `"Unknown"` because the Nasdaq `tableonly=true` screener omits `sector`.
4. **Fixed-Capital vs. Compounding & IBKR Fixed Commissions (`harness.py`, `strategy_base.py`)**:
   - Supports constant `$5,400` fixed-capital mode alongside compounding mode, models IBKR Fixed US equity commission (`$0.005/sh`, `$1.00` min, `1%` cap), whole-share rounding, and counts `unimplementable_rebalances`.
   - Proven by `test_fixed_capital_vs_compounding_and_whole_share_flag`.
5. **Monte Carlo Compounding Fix (`block_bootstrap_daily_returns`, `bootstrap_trades_compounded`)**:
   - **Root Cause**: Earlier `run_all.py` used additive `INITIAL_CAPITAL * (1 + np.cumsum(net_pnl / INITIAL_CAPITAL))` on shrinking dollar P&Ls instead of compounding `(1 + r)`.
   - **Fix**: Switched to compounded `np.cumprod(1 + r)`. On the 2016–2026 bot daily returns:
     - Actual final equity: **`$158.33`**
     - Un-shuffled resample (`shuffle=False`): **`$158.33`** (exact match)
     - Compounded 5,000-run block bootstrap (`block_size=5, seed=42`): **p5 = `$68.88` / median = `$157.45` / p95 = `$354.40`**, `P(DD > 20%) = 100.0%`.
6. **Look-Ahead & Price Outlier Detection (`verify_truncation_invariance`, `detect_price_outliers`)**:
   - Proven by `test_truncation_invariance_and_live_backtest_parity` and `test_price_outlier_detector`.

## 2. Survivorship-Free Data Provider Comparison (Budget: `<= $50/mo`)
| Provider | Monthly Cost | US Delisted Coverage | History Depth | Corporate Actions & Licensing | Verdict |
|---|---|---|---|---|---|
| **EODHD (Historian)** | **~$19.99/mo** (~$16.58/mo annual) | **Yes** (`26,000+` delisted US tickers via `delisted=1`) | Back to **Jan 2000** | Splits/dividends included; personal research license | **Cheapest adequate (`<= $50/mo`)** |
| **Sharadar Core US Equities (10y)** | **~$49/mo** (~$399/yr) | **Yes** (delisted + `SF1` fundamentals) | **10 years** (Full 1998+ is ~$69/mo) | Personal license; includes point-in-time fundamentals | Best all-in-one under `$50/mo` |
| **Tiingo (Power)** | **$30/mo** ($300/yr) | **Partial** (non-recycled delisted tickers) | **30+ years** | Corporate actions included; personal license | Good EOD, weaker on recycled symbols |
| **Massive / Polygon (Starter)** | **$29/mo** | **Yes** (`active=false`, `delisted_utc`) | **5 years only** (20y+ is $199/mo) | Unlimited API + flat files; personal | Too short (5y) for 2015+ test |
| **FMP (Starter / Premium)** | ~$29/mo (Starter) / ~$69/mo (Premium) | **Yes** (`/stable/delisted-companies`) | 5y (Starter) / 30+y (Premium) | Personal | 5y on Starter; >$50/mo monthly for 30y |
| **Norgate Data (Platinum/Diamond)** | Tiered (typically >$50/mo for Diamond) | **Yes** (`US Delisted` + `InSPX`/`InRUI`) | Multi-decade | Windows Updater + Python | Gold standard, likely above `$50/mo` |
