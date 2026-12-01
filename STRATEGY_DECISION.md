# Phase 2 Strategy Decision Report

## 1. Qualification Gate Summary (72 Pre-Registered Variants + S4 Control)
- **S1 (24 variants, 2008–2026)**: `1/24` passed all Core gates.
- **S2 (24 variants, 2008–2026)**: `0/24` passed all Satellite gates.
- **S3 (24 variants, 2016–2026, EODHD survivorship-free: 147 active + 120 delisted)**: `0/24` passed all Satellite gates.

## 2. Top Variant per Family vs Controls (0.10% Slippage + IBKR Fixed)
| Candidate / Control | Window | CAGR (%) | Max DD (%) | Sharpe | Calmar | Beta | OOS Sharpe | OOS DD (%) | Gates |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| Cash (BIL) | 2008–2026 | 1.31 | 0.77 | 2.825 | 1.694 | -0.003 | - | - | Control |
| SPY B&H | 2008–2026 | 10.88 | 51.06 | 0.627 | 0.213 | 0.987 | - | - | Control |
| B3 Faber | 2008–2026 | 3.62 | 16.13 | 0.532 | 0.225 | 0.188 | - | - | Control |
| 60/40 SPY/IEF | 2008–2026 | 7.88 | 31.61 | 0.748 | 0.249 | 0.535 | - | - | Control |
| S1_sma8m_vol6_inverse_vol_core6 | 2008–2026 | 3.9 | 14.49 | 0.626 | 0.269 | 0.101 | 0.935 | 8.99 | True |
| S2_N4_blend_gate0_equal | 2008–2026 | 11.35 | 33.17 | 0.726 | 0.342 | 0.661 | 0.63 | 17.3 | False |
| S3_N5_12-1_atr4_gate0 (PIT) | 2016–2026 | 15.63 | 63.47 | 0.55 | 0.246 | 1.182 | 0.907 | 56.91 | False |
| S3_N5_12-1_atr4_gate0 (Survivors-Only) | 2016–2026 | 28.14 | 57.59 | 0.873 | 0.489 | 1.204 | 0.775 | 57.59 | Bias check |
| S4 Control (3x ATR) | 2016–2026 | -20.97 | 99.77 | 0.28 | -0.21 | 0.502 | 0.0 | 0.0 | Control |

## 3. Survivorship Bias Quantification (S3 PIT vs Survivors-Only)
- Point-in-Time (with 120 delisted): CAGR `15.63%`, Sharpe `0.55`
- Survivors-Only (active only): CAGR `28.14%`, Sharpe `0.873`

## 4. Recommendation
**Qualified candidate(s) found** (`S1`: 1, `S2`: 0, `S3`: 0).