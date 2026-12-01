# Strategy Rebuild Pre-Registration (LOCKED)

Committed on branch `strategy-rebuild` prior to Phase 1/2 execution. No candidate definitions, parameter grids, holdout windows, or qualification gates may be altered after this lock without explicit operator approval.

## 1. Cost Scenarios & Capital Rules
- **Base capital**: `$5,400` USD (reported in both fixed-capital `$5,400` mode and compounding mode).
- **Position sizing**: Long-only, no leverage, no shorting, no margin, no options, whole-share rounding.
- **Slippage grid**: `0%`, `0.05%`, `0.10%` (primary qualification scenario), `0.30%` per side, plus IBKR US equity commission (`max($1.00, min($0.005/sh, 1%))`, subject to Phase 0 operator confirmation).
- **Random seed**: `42` (plus all monthly rebalance-day offsets evaluated).

## 2. Evaluation Periods & Locked Holdout
- **Primary window**: Longest history supported by survivorship-free / ETF data (target `2015-01-02` onward; `2008+` for ETFs if available).
- **Sub-periods**: `2018-2019`, `2020 crash & recovery`, `2022 bear market`, `2023+`, plus live/paper period if exported.
- **Anchored Walk-Forward**: Minimum 4 anchored folds.
- **Locked Final Holdout**: Final **24 months** of the dataset, evaluated **once** per frozen candidate.

## 3. Pre-Registered Candidates & Grids (<= 24 Variants Each)

### S1: Low-Turnover ETF Trend & Dual-Momentum Blend with Vol Targeting
- **Universe**: `SPY`, `EFA`, `EEM` (optional), `IEF`, `TLT` (optional), `AGG`/`BND`, `GLD`, `DBC`, `VNQ`; cash `BIL`/`SHV`.
- **Grid (24 variants max)**:
  - Trend SMA lookback: `{8, 10, 12}` months (3)
  - Target volatility (EWMA, capped `<= 100%`): `{6%, 8%, 10%, 12%}` (4)
  - Weighting: `{equal, inverse-vol}` (2) — tested across `core 6` and `extended 8` as a structured 24-variant subset (or 3 x 4 x 2 = 24 variants on core 6, plus sensitivity check on extended 8 if approved).
- **Rebalance**: Monthly with absolute + relative no-trade tolerance band.

### S2: Monthly Sector & Factor ETF Momentum Rotation
- **Universe**: SPDR sector ETFs (`XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY`, plus `XLRE`, `XLC` from inception) + liquid factor ETFs (`MTUM, QUAL, USMV, VLUE` from inception).
- **Grid (24 variants max)**:
  - `N`: `{2, 3, 4}` (3)
  - Ranking: `{3/6/12m blend, 6-1, 12-1}` (3) — tested as 3 x 2 x 2 x 2 = 24 variants (`N {2,3,4}` x `ranking {blend, 12-1}` x `gate {on, off}` x `weighting {equal, inverse-vol}`, with `6-1` substituting on `N=3` or `gate=on` to stay `<= 24`).
- **Hysteresis**: Keep incumbent while in top `2N`; absolute momentum filter vs cash.

### S3: Slow Single-Stock Momentum (Survivorship-Free Data)
- **Universe**: Point-in-time liquid US equities (`price >= $5`, `20d avg dollar vol >= $10M`, `mkt cap >= $2B`).
- **Grid (24 variants)**:
  - `N`: `{5, 6, 8}` (3)
  - Ranking: `{12-1, 6-1, average}` (3) -> wait: `3 x 3 x 2 x 2 = 36` exceeds 24! Pre-registered cap `<= 24`: `N {5, 8}` (2) x `rank {12-1, 6-1, average}` (3) x `stop {3x ATR, 4x ATR}` (2) x `gate {on, off}` (2) = **24 variants**.
- **Rules**: Monthly rebalance with top-`2N` hysteresis, 40% sector cap, skip stocks unaffordable at `$5,400`.

### S4: Control — Existing Entries with Long Holds
- Max `4` positions: (a) fixed 20-day hold with no stops, (b) `3x ATR` wide stop + 20-day maximum. Control only.

## 4. Qualification Gates (at `>= 0.10%` per-side slippage)
- **Core (S1)**: Max DD `<= 15%` (full & holdout), beta to `SPY <= 0.40`, CAGR `>= cash + 2.5%`, Calmar & Sharpe `>= Faber (B3)`.
- **Satellite (S2, S3)**: Sharpe `>= SPY`, Max DD `<= 30%`, annualized alpha vs `SPY` with `t-stat >= 2.0` (or clear risk-adjusted CI improvement), beats cash at `0.30%` per side.
- **All Candidates**: Holdout Sharpe `>= 50%` of in-sample Sharpe; `>= 75%` of rebalance-day offsets beat cash; stable under `+/- 20%` parameter changes; implementable in whole shares at `$5,400` on `>= 90%` of rebalances.
- **Default if none passes**: Hold cash or plain index ETF (`ACTIVE_STRATEGY=none`).
