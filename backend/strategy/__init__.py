"""
strategy — Core systematic trading package for Blitz Trader (S06_gem_plus_gold).

Active modules:
  - gem_gold_strategy : S06_gem_plus_gold (Global Dual Momentum + Gold, Amendment A3)
  - universe_map      : 7-slot US / ASX / Irish UCITS mapping (US$60k switch)
  - breaker           : Equity-curve DrawdownBreaker (L1 15% / L2 25% / L3 40%)
  - executor          : Automated idempotent execution engine
  - reconciliation    : Daily IBKR position / order / cash / stop reconciliation
  - promotion_gate    : 6-gate automatic paper-to-live promotion & Kill Switch
  - data_providers    : IBKR-first ProviderChain (yfinance, Alpaca, Tiingo fallbacks)
  - fred_provider     : FRED DTB3 / VIXCLS with BIL/SGOV fallback
  - data_validation   : Fail-closed pre-rebalance data checks
  - harness           : Zero-look-ahead HarnessEngine + block-bootstrap Monte Carlo
  - strategy_base     : Strategy Protocol, DataView, PortfolioState, TargetPortfolio
  - tiers             : Capital tier selection (Tier 1 < $50k, Tier 2 >= $50k)
  - tier2_sleeves     : Gated Tier 2 runtime IBKR permission checks
  - alerting, config, data_layer, journal, market_calendar, weekly_report
"""
