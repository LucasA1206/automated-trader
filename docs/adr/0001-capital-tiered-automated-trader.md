# ADR 0001: Rebuild as a fully automated, capital-tiered systematic trader

Status: accepted (2026-12-08). Recovery tag for pre-rebuild code: `pre-rebuild-v2`.

## Context
The legacy scan-and-score strategy has no demonstrated edge (0/11 components predictive, 0/48 stock-picking variants passing, control −21% CAGR, 99.8% max DD). Survivorship bias roughly doubled apparent returns. The owner wants 20–30%/yr at low capital (about US$5k), tolerating a 40% peak-to-trough drawdown. That is a stretch target, not a promise. Expectation is roughly 12–20% in typical years and possible 20–35% losses in a 2022-style market before the breaker acts.

## Decisions
1. **Strategy.** Diversified, rules-based, long-only at Tier 1.
   - Sleeve A-Growth (70–80%): volatility-adjusted momentum rotation (12-1m return / realised vol) across growth ETFs. Needs an index trend filter and an absolute-momentum test against the T-bill rate. Holds the top 3–4 passing assets, sized by inverse vol. A 2x/3x leveraged ETF is held only while above its 200-day SMA and under a vol cap, otherwise it goes to a T-bill ETF. A per-leveraged-ETF weight cap applies.
   - Sleeve B-Defensive (20–30%): gold and intermediate bonds, each held only above its 10-month SMA, otherwise a T-bill ETF.
2. **Tiers** are auto-selected from live net liquidation value (USD): Tier 1 under 50k, Tier 2 at 50k and above. Tier 2 adds C-Premium (put credit spreads) then D-Trend (micro futures, about 100k+). Each is enabled only if IBKR permissions are verified at runtime. If they are missing, the sleeve is skipped and an alert is sent.
3. **Drawdown breaker** is a new equity-curve based, monotonic ladder in `strategy/breaker.py`. It is not a restore of the legacy trade-stat `derisk_engine`, which was deleted in `85f6b40` and is still imported lazily by `risk_engine.py` (a latent bug to fix).
   - Level 1 at 15% DD: half growth and leverage exposure.
   - Level 2 at 25% DD: defensive/T-bill only.
   - Level 3 at 40% DD: flatten and halt.
   - De-escalation is automatic after a pre-registered cool-off plus SPY trend re-confirmation, with an alert. Level 3 is the exception: it halts until the owner reviews it. Resuming from a full halt is not a normal approval gate, because it follows a loss of the maximum tolerated size. Confirm this with the owner.
4. **Universe map.** One slot maps to a US-listed ETF and to ASX/UCITS equivalents. Above US$60k of US-situs holdings, prefer ASX/UCITS ETFs once each is verified tradable with market data via the IBKR API. Hysteresis stops flip-flopping near the threshold. A switch happens only on a rebalance. Code makes no tax claims. The owner must consult a cross-border tax adviser about estate-tax situs (SPX options, futures) and Australian derivatives tax.
5. **Data.** `ProviderChain` priority is IBKR, then yfinance/Alpaca, then Tiingo. FRED supplies DTB3/VIXCLS (key from the `FRED_API_KEY` env var, backend only), with a BIL/SGOV fallback. EODHD is backtest-only. A pre-rebalance validator fails closed: it skips the rebalance, keeps positions and stops, and alerts.
6. **Execution.** APScheduler runs the trend check after the US close and orders go at the next open. Orders are idempotent, keyed by `(rule, symbol, as_of, side)`. Protective GTC stops are set and reconciled daily. Daily reconciliation of positions, orders and cash halts new orders on divergence.
7. **Full automation.** Remove the approval flow, RebalanceProposal approval, `/api/strategy/*` approval endpoints, manual-entry routes and the frontend approval controls. Keep the kill switch and the breaker. Replace the Gemini veto with deterministic rules; the AI may only write narrative reports.
8. **Promotion** is paper to live via an explicit `trading_mode` setting. It is automatic, gated and recorded. Gates: 8 weeks, at least 2 rebalances, 0 mismatches/duplicates/unprotected positions, broker-verified stops, tracking error vs harness replay within tolerance, a passed backtest gate (OOS Sharpe and max DD < 40% with Monte Carlo), and alerting/kill-switch/outage drills verified. Live then starts with exposure no larger than paper.
9. **Removal** of legacy code happens only after Graphify and tests show no live reference. A DB migration backs up tables before dropping them. `DELETION_LOG.md` is updated.
10. **Validation.** Every sleeve and the combined portfolio run through `HarnessEngine`: survivorship-free data, IBKR fixed commission, at least 0.10% slippage, including 2008, 2020 and 2022. Pre-registered parameters (see `PREREGISTRATION_V2.md`) are never tuned toward a target.

## Consequences / known gaps (honest)
- The EODHD cache has no leveraged-ETF history (TQQQ/QLD/SSO etc). Leveraged-ETF validation needs those series fetched (EODHD key, backtest-only) before sleeve A's leverage rule can be signed off. Until then the leverage rule ships disabled by default.
- Local test environment lacked pytest/ib_insync; both are now installed.
- Tier 2 sleeves (C, D) need broker permissions that can only be verified against a live IB Gateway session.
