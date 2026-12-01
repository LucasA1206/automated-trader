"""
run_phase3_admission.py — Point-in-time monthly rank IC admission test (Phase 3).

Tests each legacy scoring component against next-21-day forward returns on the
EODHD survivorship-free universe (active + delisted), split into:
  - In-sample:  2016-01-01 -> 2024-11-30
  - Out-of-sample (locked 24m): 2024-12-01 -> 2026-11-30

Admission criteria (all must pass):
  1. In-sample mean monthly Spearman IC > 0 with t-stat >= 2.0
  2. Out-of-sample mean IC has same positive sign and >= 50% of IS IC magnitude
  3. Incremental IC after orthogonalizing against 12-1 momentum remains positive
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pandas as pd
from scipy import stats

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

for _opt_pkg in ("yfinance", "finnhub", "ib_insync"):
    if importlib.util.find_spec(_opt_pkg) is None:
        sys.modules.setdefault(_opt_pkg, MagicMock())

from benchmark.eodhd_loader import build_survivorship_free_stock_sample, fetch_eodhd_eod
from benchmark.simulator import prepare_simulation_context
from strategy.candidates import S1_EXT8, S2_UNIVERSE


def main():
    sf = build_survivorship_free_stock_sample(n_active=150, n_delisted=120, seed=42)
    etfs = {}
    for s in list(dict.fromkeys(["SPY", "^VIX"] + S2_UNIVERSE)):
        if s == "^VIX":
            # Load ^VIX from Yahoo cache if present
            vix_csv = BACKEND_DIR / "benchmark" / ".cache" / "_IDX_VIX.csv"
            if vix_csv.exists():
                etfs["^VIX"] = pd.read_csv(vix_csv, index_col=0, parse_dates=True)
        else:
            df = fetch_eodhd_eod(s, from_date="2014-01-01", to_date="2026-12-01")
            if df is not None:
                etfs[s] = df

    bars = {**etfs, **sf["bars"]}
    universe = [s for s in sf["bars"].keys() if s in bars]
    mkt = {
        "bars": bars,
        "universe": universe,
        "sector_map": {},
        "sector_etfs": [s for s in S2_UNIVERSE if s.startswith("XL") and s in etfs],
    }
    ctx = prepare_simulation_context(mkt)
    dates = ctx["dates"]
    closes_np = ctx["closes_np"]
    elig_np = ctx["elig_base_np"]
    sub = ctx["sub_arrays"]

    # Plain 12-1 momentum matrix (t-1 shifted)
    closes_df = pd.DataFrame({t: bars[t]["Close"] for t in universe}).reindex(dates)
    mom12_1_np = (closes_df.shift(22) / closes_df.shift(253) - 1.0).to_numpy(dtype=float)

    # Monthly evaluation dates (every 21 trading days from idx=252 to len-22)
    eval_idxs = list(range(252, len(dates) - 22, 21))
    oos_cutoff = pd.Timestamp("2024-12-01")

    components = list(sub.keys())
    results = []
    for comp in components:
        mat = sub[comp]
        is_ics, oos_ics, incr_ics = [], [], []
        for idx in eval_idxs:
            dt = dates[idx]
            mask = elig_np[idx] & np.isfinite(closes_np[idx + 21]) & (closes_np[idx] > 0)
            cols = np.flatnonzero(mask)
            if len(cols) < 15:
                continue
            fwd21 = (closes_np[idx + 21, cols] / closes_np[idx, cols]) - 1.0
            feat = mat[idx, cols]
            m12 = mom12_1_np[idx, cols]
            valid = np.isfinite(fwd21) & np.isfinite(feat) & np.isfinite(m12)
            if valid.sum() < 15 or np.std(feat[valid]) == 0:
                continue
            ic, _ = stats.spearmanr(feat[valid], fwd21[valid])
            if np.isnan(ic):
                continue
            if dt < oos_cutoff:
                is_ics.append(float(ic))
            else:
                oos_ics.append(float(ic))
            # Residualize feat on m12 rank for incremental value
            r_f = stats.rankdata(feat[valid])
            r_m = stats.rankdata(m12[valid])
            slope, intercept, _, _, _ = stats.linregress(r_m, r_f)
            resid_f = r_f - (intercept + slope * r_m)
            if np.std(resid_f) > 1e-6:
                ic_inc, _ = stats.spearmanr(resid_f, fwd21[valid])
                if not np.isnan(ic_inc):
                    incr_ics.append(float(ic_inc))

        is_arr = np.array(is_ics)
        oos_arr = np.array(oos_ics)
        inc_arr = np.array(incr_ics)
        is_mean = float(is_arr.mean()) if len(is_arr) else 0.0
        is_t = float(is_mean / (is_arr.std(ddof=1) / np.sqrt(len(is_arr)))) if len(is_arr) > 1 and is_arr.std(ddof=1) > 0 else 0.0
        oos_mean = float(oos_arr.mean()) if len(oos_arr) else 0.0
        inc_mean = float(inc_arr.mean()) if len(inc_arr) else 0.0
        passed = (is_mean > 0 and is_t >= 2.0 and oos_mean >= 0.5 * is_mean and inc_mean > 0)
        results.append({
            "component": comp,
            "n_months_is": len(is_arr),
            "is_mean_ic": round(is_mean, 4),
            "is_tstat": round(is_t, 3),
            "n_months_oos": len(oos_arr),
            "oos_mean_ic": round(oos_mean, 4),
            "incremental_ic_over_mom": round(inc_mean, 4),
            "admitted": bool(passed),
        })

    out_path = REPO_ROOT / "benchmark_results_v2" / "phase3_component_admission.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    for r in results:
        print(f"{r['component']:22s} | IS IC={r['is_mean_ic']:+.4f} (t={r['is_tstat']:+.2f}, n={r['n_months_is']}) | OOS IC={r['oos_mean_ic']:+.4f} (n={r['n_months_oos']}) | Incr={r['incremental_ic_over_mom']:+.4f} | ADMIT={r['admitted']}")


if __name__ == "__main__":
    main()
