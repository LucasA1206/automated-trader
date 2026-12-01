"""
metrics.py — Statistical, performance, market-dependence & consistency metrics (T1–T3).

Every statistic includes sample size `n`, labels `n < 30` as LOW SAMPLE,
and uses seeded bootstrap resampling (seed=42) for 95% confidence intervals.
"""

from __future__ import annotations

import math
from typing import Optional

import numpy as np
import pandas as pd
from scipy import stats


def ibkr_commission(shares: int, price: float) -> float:
    """IBKR US Equity Tiered/Fixed commission approximation: $0.005/sh, min $1.00, max 1% of trade value."""
    if shares <= 0 or price <= 0:
        return 0.0
    notional = shares * price
    return round(min(0.01 * notional, max(1.00, 0.005 * shares)), 4)


def _bootstrap_ci(values: np.ndarray, stat_fn, n_boot: int = 2000, seed: int = 42) -> tuple[Optional[float], Optional[float]]:
    if len(values) < 2:
        return None, None
    rng = np.random.default_rng(seed)
    n = len(values)
    boot_stats = np.empty(n_boot, dtype=float)
    for i in range(n_boot):
        sample = values[rng.integers(0, n, size=n)]
        boot_stats[i] = stat_fn(sample)
    lo, hi = np.nanpercentile(boot_stats, [2.5, 97.5])
    return (round(float(lo), 4), round(float(hi), 4)) if not (np.isnan(lo) or np.isnan(hi)) else (None, None)


def compute_core_metrics(
    equity: pd.Series,
    trades_df: pd.DataFrame,
    in_market_mask: Optional[pd.Series] = None,
    seed: int = 42,
    compute_bootstrap: bool = True,
) -> dict:
    """Compute T1 core performance metrics with sample sizes, LOW SAMPLE tags, and 95% CIs."""
    eq = equity.dropna().astype(float)
    n_days = len(eq)
    if n_days < 2:
        return {"n_days": n_days, "n_trades": 0, "low_sample": True}

    daily_ret = eq.pct_change().dropna()
    total_return_pct = (eq.iloc[-1] / eq.iloc[0] - 1.0) * 100.0
    years = max(len(daily_ret) / 252.0, 1.0 / 252.0)
    cagr_pct = ((eq.iloc[-1] / eq.iloc[0]) ** (1.0 / years) - 1.0) * 100.0 if eq.iloc[-1] > 0 else -100.0

    # Drawdown & longest drawdown duration (trading days)
    cum_max = eq.cummax()
    dd = (eq - cum_max) / cum_max
    max_dd_pct = abs(float(dd.min())) * 100.0
    underwater = dd < 0
    longest_dd_days = 0
    cur_dd_days = 0
    for u in underwater:
        if u:
            cur_dd_days += 1
            longest_dd_days = max(longest_dd_days, cur_dd_days)
        else:
            cur_dd_days = 0

    ulcer_index = float(np.sqrt(np.mean((dd * 100.0) ** 2)))

    std_ret = float(daily_ret.std(ddof=1)) if len(daily_ret) > 1 else 0.0
    mean_ret = float(daily_ret.mean()) if len(daily_ret) > 0 else 0.0
    sharpe = (mean_ret / std_ret * math.sqrt(252.0)) if std_ret > 0 else 0.0

    downside = daily_ret[daily_ret < 0]
    down_std = float(downside.std(ddof=1)) if len(downside) > 1 else 0.0
    sortino = (mean_ret / down_std * math.sqrt(252.0)) if down_std > 0 else 0.0
    calmar = (cagr_pct / max_dd_pct) if max_dd_pct > 0 else 0.0

    sharpe_ci = (
        _bootstrap_ci(
            daily_ret.values,
            lambda x: (np.mean(x) / np.std(x, ddof=1) * math.sqrt(252.0)) if np.std(x, ddof=1) > 0 else 0.0,
            seed=seed,
        )
        if compute_bootstrap
        else (None, None)
    )

    time_in_market_pct = float(in_market_mask.mean() * 100.0) if in_market_mask is not None and len(in_market_mask) > 0 else None

    # Trade-level stats
    n_trades = len(trades_df) if trades_df is not None else 0
    low_sample = n_trades < 30
    if n_trades > 0:
        r_vals = trades_df["r_multiple"].dropna().astype(float).values
        pnl_vals = trades_df["net_pnl"].dropna().astype(float).values
        wins_r = r_vals[r_vals > 0]
        losses_r = r_vals[r_vals <= 0]
        win_rate_pct = float((r_vals > 0).mean() * 100.0) if len(r_vals) > 0 else 0.0
        avg_win_r = float(wins_r.mean()) if len(wins_r) > 0 else 0.0
        avg_loss_r = float(losses_r.mean()) if len(losses_r) > 0 else 0.0
        expectancy_r = float(r_vals.mean()) if len(r_vals) > 0 else 0.0
        gross_win = float(pnl_vals[pnl_vals > 0].sum())
        gross_loss = abs(float(pnl_vals[pnl_vals <= 0].sum()))
        profit_factor = (gross_win / gross_loss) if gross_loss > 0 else (999.0 if gross_win > 0 else 0.0)
        avg_hold_days = float(trades_df["holding_days"].mean()) if "holding_days" in trades_df.columns else 0.0
        mean_r_ci = _bootstrap_ci(r_vals, np.mean, seed=seed)
        if len(r_vals) >= 2 and np.std(r_vals, ddof=1) > 0:
            t_stat, p_two = stats.ttest_1samp(r_vals, 0.0)
            p_one = float(p_two / 2.0) if t_stat > 0 else float(1.0 - p_two / 2.0)
        else:
            t_stat, p_one = 0.0, 1.0
    else:
        win_rate_pct = avg_win_r = avg_loss_r = expectancy_r = profit_factor = avg_hold_days = 0.0
        mean_r_ci = (None, None)
        t_stat, p_one = 0.0, 1.0

    return {
        "n_days": n_days,
        "n_trades": n_trades,
        "sample_label": "LOW SAMPLE (n<30)" if low_sample else f"n={n_trades}",
        "low_sample": low_sample,
        "final_equity": round(float(eq.iloc[-1]), 2),
        "total_return_pct": round(total_return_pct, 2),
        "cagr_pct": round(cagr_pct, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "longest_dd_days": longest_dd_days,
        "sharpe": round(sharpe, 3),
        "sharpe_ci95": sharpe_ci,
        "sortino": round(sortino, 3),
        "calmar": round(calmar, 3),
        "ulcer_index": round(ulcer_index, 3),
        "profit_factor": round(profit_factor, 3),
        "win_rate_pct": round(win_rate_pct, 2),
        "avg_win_r": round(avg_win_r, 3),
        "avg_loss_r": round(avg_loss_r, 3),
        "expectancy_r": round(expectancy_r, 3),
        "mean_r_ci95": mean_r_ci,
        "mean_r_tstat": round(float(t_stat), 3),
        "mean_r_pvalue_gt0": round(float(p_one), 4),
        "time_in_market_pct": round(time_in_market_pct, 2) if time_in_market_pct is not None else None,
        "avg_holding_days": round(avg_hold_days, 2),
    }


def compute_market_dependence(strat_equity: pd.Series, spy_close: pd.Series) -> dict:
    """Compute T2 regression vs SPY, rolling 60d beta, up/down capture, and weekly splits."""
    s_ret = strat_equity.pct_change().dropna()
    m_ret = spy_close.pct_change().dropna()
    df = pd.DataFrame({"s": s_ret, "m": m_ret}).dropna()
    n = len(df)
    if n < 20:
        return {"n_days": n, "low_sample": True}

    slope, intercept, r_val, p_val, std_err = stats.linregress(df["m"].values, df["s"].values)
    # Alpha t-stat
    x = df["m"].values
    y = df["s"].values
    resid = y - (intercept + slope * x)
    s2 = np.sum(resid ** 2) / max(n - 2, 1)
    x_mean = np.mean(x)
    denom = np.sum((x - x_mean) ** 2)
    se_alpha = math.sqrt(s2 * (1.0 / n + (x_mean ** 2) / denom)) if denom > 0 else 1.0
    alpha_tstat = float(intercept / se_alpha) if se_alpha > 0 else 0.0

    # Up/Down capture (daily compounded ratios)
    up_mask = df["m"] > 0
    down_mask = df["m"] < 0
    up_capture = (
        float(df.loc[up_mask, "s"].mean() / df.loc[up_mask, "m"].mean() * 100.0)
        if up_mask.sum() > 0 and df.loc[up_mask, "m"].mean() != 0
        else 0.0
    )
    down_capture = (
        float(df.loc[down_mask, "s"].mean() / df.loc[down_mask, "m"].mean() * 100.0)
        if down_mask.sum() > 0 and df.loc[down_mask, "m"].mean() != 0
        else 0.0
    )

    # Weekly up vs down SPY weeks
    wk_s = (1.0 + df["s"]).resample("W-FRI").prod() - 1.0
    wk_m = (1.0 + df["m"]).resample("W-FRI").prod() - 1.0
    wk = pd.DataFrame({"s": wk_s, "m": wk_m}).dropna()
    up_wks = wk[wk["m"] > 0]
    dn_wks = wk[wk["m"] <= 0]

    # Rolling 60d beta
    cov_60 = df["s"].rolling(60).cov(df["m"])
    var_60 = df["m"].rolling(60).var()
    rolling_beta = (cov_60 / var_60).replace([np.inf, -np.inf], np.nan)

    return {
        "n_days": n,
        "beta": round(float(slope), 3),
        "annualized_alpha_pct": round(float(intercept * 252.0 * 100.0), 2),
        "alpha_tstat": round(alpha_tstat, 3),
        "r_squared": round(float(r_val ** 2), 3),
        "correlation": round(float(r_val), 3),
        "up_capture_pct": round(up_capture, 2),
        "down_capture_pct": round(down_capture, 2),
        "spy_up_weeks_n": int(len(up_wks)),
        "spy_up_weeks_avg_ret_pct": round(float(up_wks["s"].mean() * 100.0), 3) if len(up_wks) > 0 else None,
        "spy_down_weeks_n": int(len(dn_wks)),
        "spy_down_weeks_avg_ret_pct": round(float(dn_wks["s"].mean() * 100.0), 3) if len(dn_wks) > 0 else None,
        "rolling_beta_60d": rolling_beta,
    }


def compute_consistency(equity: pd.Series) -> dict:
    """Compute T3 monthly/weekly return stats, equity smoothness R^2, skew, kurtosis."""
    eq = equity.dropna().astype(float)
    daily_ret = eq.pct_change().dropna()
    monthly_eq = eq.resample("ME").last()
    monthly_ret = monthly_eq.pct_change().dropna()
    weekly_eq = eq.resample("W-FRI").last()
    weekly_ret = weekly_eq.pct_change().dropna()

    # Smoothness: R^2 of log(equity) vs time index
    if len(eq) >= 10 and (eq > 0).all():
        x = np.arange(len(eq), dtype=float)
        y = np.log(eq.values)
        _, _, r_smooth, _, _ = stats.linregress(x, y)
        smoothness_r2 = float(r_smooth ** 2)
    else:
        smoothness_r2 = 0.0

    return {
        "n_months": int(len(monthly_ret)),
        "n_weeks": int(len(weekly_ret)),
        "pct_positive_months": round(float((monthly_ret > 0).mean() * 100.0), 2) if len(monthly_ret) > 0 else 0.0,
        "pct_positive_weeks": round(float((weekly_ret > 0).mean() * 100.0), 2) if len(weekly_ret) > 0 else 0.0,
        "worst_month_pct": round(float(monthly_ret.min() * 100.0), 2) if len(monthly_ret) > 0 else 0.0,
        "worst_week_pct": round(float(weekly_ret.min() * 100.0), 2) if len(weekly_ret) > 0 else 0.0,
        "equity_smoothness_r2": round(smoothness_r2, 4),
        "daily_skew": round(float(stats.skew(daily_ret.values)), 3) if len(daily_ret) > 2 else 0.0,
        "daily_kurtosis": round(float(stats.kurtosis(daily_ret.values)), 3) if len(daily_ret) > 3 else 0.0,
        "monthly_returns_series": monthly_ret,
    }
