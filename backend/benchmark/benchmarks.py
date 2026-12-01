"""
benchmarks.py — Zero-look-ahead benchmark strategies B1–B8.

All benchmarks use $5,400 initial capital, whole-share sizing, and configurable
per-side slippage + IBKR commission assumptions.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from benchmark.metrics import ibkr_commission


def _rsi2(series: pd.Series) -> pd.Series:
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0).rolling(2).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(2).mean()
    rs = gain / loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return rsi.fillna(100.0)


def _trade_single_asset_timing(
    df: pd.DataFrame,
    signal_series: pd.Series,
    initial_capital: float,
    slippage_pct: float,
) -> tuple[pd.Series, pd.Series, int]:
    """Execute signal (decided at t-1 close) at t Open with whole shares and IBKR costs."""
    cash = initial_capital
    shares = 0
    slip = slippage_pct / 100.0
    eq_vals = []
    in_mkt = []
    trades = 0

    opens = df["Open"]
    closes = df["Close"]
    for i, dt in enumerate(df.index):
        want = bool(signal_series.iloc[i])
        op = float(opens.iloc[i])
        cl = float(closes.iloc[i])
        if want and shares == 0 and op > 0:
            buy_px = op * (1.0 + slip)
            max_sh = int(cash // buy_px)
            while max_sh > 0 and (max_sh * buy_px + ibkr_commission(max_sh, buy_px)) > cash:
                max_sh -= 1
            if max_sh > 0:
                cost = max_sh * buy_px + ibkr_commission(max_sh, buy_px)
                cash -= cost
                shares = max_sh
                trades += 1
        elif not want and shares > 0 and op > 0:
            sell_px = op * (1.0 - slip)
            proceeds = shares * sell_px - ibkr_commission(shares, sell_px)
            cash += proceeds
            shares = 0

        eq_vals.append(cash + shares * cl)
        in_mkt.append(shares > 0)

    return pd.Series(eq_vals, index=df.index), pd.Series(in_mkt, index=df.index), trades


def run_b1_spy_buy_hold(bars: dict, dates: pd.DatetimeIndex, capital: float, slippage_pct: float) -> dict:
    df = bars["SPY"].reindex(dates).ffill().dropna()
    sig = pd.Series(True, index=df.index)
    eq, in_m, n_tr = _trade_single_asset_timing(df, sig, capital, slippage_pct)
    return {"equity": eq, "in_market": in_m, "n_trades": n_tr}


def run_b2_spy_sma200(bars: dict, dates: pd.DatetimeIndex, capital: float, slippage_pct: float) -> dict:
    spy_full = bars["SPY"]
    sma200 = spy_full["Close"].rolling(200).mean().shift(1)
    prev_close = spy_full["Close"].shift(1)
    sig_full = (prev_close > sma200).fillna(False)
    df = spy_full.reindex(dates).ffill().dropna()
    sig = sig_full.reindex(df.index).fillna(False)
    eq, in_m, n_tr = _trade_single_asset_timing(df, sig, capital, slippage_pct)
    return {"equity": eq, "in_market": in_m, "n_trades": n_tr}


def run_b3_faber_taa(bars: dict, dates: pd.DatetimeIndex, capital: float, slippage_pct: float) -> dict:
    """Faber 10-month (~210d) SMA applied monthly to equal-weight SPY, EFA, IEF, GLD, DBC, VNQ."""
    assets = [a for a in ["SPY", "EFA", "IEF", "GLD", "DBC", "VNQ"] if a in bars]
    closes = pd.DataFrame({a: bars[a]["Close"] for a in assets}).reindex(dates).ffill()
    opens = pd.DataFrame({a: bars[a]["Open"] for a in assets}).reindex(dates).ffill()

    # Compute 210d SMA on full history prior to each bar
    smas = pd.DataFrame({a: bars[a]["Close"].rolling(210).mean().shift(1) for a in assets}).reindex(dates)
    prev_closes = pd.DataFrame({a: bars[a]["Close"].shift(1) for a in assets}).reindex(dates)

    # Monthly rebalance on first trading day of each month
    months = pd.Series(dates.to_period("M"), index=dates)
    is_rebal = months != months.shift(1)

    cash = capital
    holdings = {a: 0 for a in assets}
    slip = slippage_pct / 100.0
    eq_vals, in_mkt = [], []
    n_trades = 0
    w = 1.0 / len(assets)

    for i, dt in enumerate(dates):
        if is_rebal.iloc[i]:
            # Mark-to-market at open for target sizing
            port_val = cash + sum(holdings[a] * float(opens.loc[dt, a]) for a in assets if pd.notna(opens.loc[dt, a]))
            target_sh = {}
            for a in assets:
                pc = prev_closes.loc[dt, a]
                sm = smas.loc[dt, a]
                op = opens.loc[dt, a]
                if pd.notna(pc) and pd.notna(sm) and pd.notna(op) and op > 0 and pc > sm:
                    buy_px = float(op) * (1.0 + slip)
                    target_sh[a] = int((port_val * w) // buy_px)
                else:
                    target_sh[a] = 0

            # Sell reductions first
            for a in assets:
                diff = target_sh[a] - holdings[a]
                if diff < 0:
                    qty = abs(diff)
                    sell_px = float(opens.loc[dt, a]) * (1.0 - slip)
                    cash += qty * sell_px - ibkr_commission(qty, sell_px)
                    holdings[a] -= qty
                    n_trades += 1
            # Buy additions
            for a in assets:
                diff = target_sh[a] - holdings[a]
                if diff > 0:
                    buy_px = float(opens.loc[dt, a]) * (1.0 + slip)
                    qty = min(diff, int(cash // buy_px))
                    while qty > 0 and (qty * buy_px + ibkr_commission(qty, buy_px)) > cash:
                        qty -= 1
                    if qty > 0:
                        cash -= qty * buy_px + ibkr_commission(qty, buy_px)
                        holdings[a] += qty
                        n_trades += 1

        eq_vals.append(cash + sum(holdings[a] * float(closes.loc[dt, a]) for a in assets if pd.notna(closes.loc[dt, a])))
        in_mkt.append(any(holdings[a] > 0 for a in assets))

    return {"equity": pd.Series(eq_vals, index=dates), "in_market": pd.Series(in_mkt, index=dates), "n_trades": n_trades}


def run_b4_dual_momentum(bars: dict, dates: pd.DatetimeIndex, capital: float, slippage_pct: float) -> dict:
    """Monthly: stronger 12m (252d) return of SPY vs EFA if > BIL 12m return, else AGG."""
    req = ["SPY", "EFA", "BIL", "AGG"]
    closes = pd.DataFrame({a: bars[a]["Close"] for a in req}).reindex(dates).ffill()
    opens = pd.DataFrame({a: bars[a]["Open"] for a in req}).reindex(dates).ffill()

    ret12 = pd.DataFrame({a: (bars[a]["Close"].shift(1) / bars[a]["Close"].shift(253) - 1.0) for a in req}).reindex(dates)
    months = pd.Series(dates.to_period("M"), index=dates)
    is_rebal = months != months.shift(1)

    cash = capital
    held_sym = None
    held_sh = 0
    slip = slippage_pct / 100.0
    eq_vals, in_mkt = [], []
    n_trades = 0

    for i, dt in enumerate(dates):
        if is_rebal.iloc[i]:
            r_spy = ret12.loc[dt, "SPY"]
            r_efa = ret12.loc[dt, "EFA"]
            r_bil = ret12.loc[dt, "BIL"]
            if pd.notna(r_spy) and pd.notna(r_efa) and pd.notna(r_bil):
                best_eq = "SPY" if r_spy >= r_efa else "EFA"
                best_r = r_spy if best_eq == "SPY" else r_efa
                target = best_eq if best_r > r_bil else "AGG"

                if target != held_sym:
                    if held_sym is not None and held_sh > 0:
                        sell_px = float(opens.loc[dt, held_sym]) * (1.0 - slip)
                        cash += held_sh * sell_px - ibkr_commission(held_sh, sell_px)
                        held_sh = 0
                        held_sym = None
                        n_trades += 1
                    buy_px = float(opens.loc[dt, target]) * (1.0 + slip)
                    qty = int(cash // buy_px)
                    while qty > 0 and (qty * buy_px + ibkr_commission(qty, buy_px)) > cash:
                        qty -= 1
                    if qty > 0:
                        cash -= qty * buy_px + ibkr_commission(qty, buy_px)
                        held_sh = qty
                        held_sym = target
                        n_trades += 1

        pos_val = held_sh * float(closes.loc[dt, held_sym]) if held_sym else 0.0
        eq_vals.append(cash + pos_val)
        in_mkt.append(held_sh > 0)

    return {"equity": pd.Series(eq_vals, index=dates), "in_market": pd.Series(in_mkt, index=dates), "n_trades": n_trades}


def run_b5_mom12_1(
    bars: dict,
    universe: list[str],
    dates: pd.DatetimeIndex,
    capital: float,
    slippage_pct: float,
    use_sma200_gate: bool = True,
) -> dict:
    """Monthly top-10 stocks by 12m-1m return from liquid universe, equal-weight, optional SPY 200 SMA gate."""
    closes = pd.DataFrame({t: bars[t]["Close"] for t in universe}).reindex(dates)
    opens = pd.DataFrame({t: bars[t]["Open"] for t in universe}).reindex(dates)
    # 12m-1m return known at t-1 close: Close[t-22] / Close[t-253] - 1
    mom12_1 = pd.DataFrame({t: (bars[t]["Close"].shift(22) / bars[t]["Close"].shift(253) - 1.0) for t in universe}).reindex(dates)
    prev_close = pd.DataFrame({t: bars[t]["Close"].shift(1) for t in universe}).reindex(dates)
    dvol20 = pd.DataFrame({t: (bars[t]["Close"] * bars[t]["Volume"]).rolling(20).mean().shift(1) for t in universe}).reindex(dates)

    spy_sma200 = bars["SPY"]["Close"].rolling(200).mean().shift(1).reindex(dates)
    spy_prev = bars["SPY"]["Close"].shift(1).reindex(dates)

    months = pd.Series(dates.to_period("M"), index=dates)
    is_rebal = months != months.shift(1)

    cash = capital
    holdings: dict[str, int] = {}
    slip = slippage_pct / 100.0
    eq_vals, in_mkt = [], []
    n_trades = 0

    for i, dt in enumerate(dates):
        if is_rebal.iloc[i]:
            gate_ok = True
            if use_sma200_gate:
                sp, sm = spy_prev.iloc[i], spy_sma200.iloc[i]
                gate_ok = pd.notna(sp) and pd.notna(sm) and (sp > sm)

            targets: list[str] = []
            if gate_ok:
                row_m = mom12_1.loc[dt].dropna()
                row_p = prev_close.loc[dt]
                row_dv = dvol20.loc[dt]
                elig = [
                    (tk, float(val))
                    for tk, val in row_m.items()
                    if pd.notna(row_p[tk]) and row_p[tk] >= 3.0
                    and pd.notna(row_dv[tk]) and row_dv[tk] >= 3_000_000.0
                    and pd.notna(opens.loc[dt, tk]) and opens.loc[dt, tk] > 0
                ]
                elig.sort(key=lambda x: x[1], reverse=True)
                targets = [x[0] for x in elig[:10]]

            # Close non-targets first
            for tk in list(holdings.keys()):
                if tk not in targets and holdings[tk] > 0:
                    op = opens.loc[dt, tk]
                    px = float(op if pd.notna(op) else closes.loc[dt, tk]) * (1.0 - slip)
                    cash += holdings[tk] * px - ibkr_commission(holdings[tk], px)
                    del holdings[tk]
                    n_trades += 1

            # Rebalance targets
            if targets:
                port_val = cash + sum(holdings.get(tk, 0) * float(opens.loc[dt, tk]) for tk in holdings if pd.notna(opens.loc[dt, tk]))
                alloc = port_val / len(targets)
                # Sell overweight
                for tk in targets:
                    cur = holdings.get(tk, 0)
                    op = float(opens.loc[dt, tk])
                    tgt_sh = int(alloc // (op * (1.0 + slip)))
                    if cur > tgt_sh:
                        qty = cur - tgt_sh
                        sell_px = op * (1.0 - slip)
                        cash += qty * sell_px - ibkr_commission(qty, sell_px)
                        holdings[tk] = tgt_sh
                        n_trades += 1
                # Buy underweight
                for tk in targets:
                    cur = holdings.get(tk, 0)
                    op = float(opens.loc[dt, tk])
                    buy_px = op * (1.0 + slip)
                    tgt_sh = int(alloc // buy_px)
                    if tgt_sh > cur:
                        qty = min(tgt_sh - cur, int(cash // buy_px))
                        while qty > 0 and (qty * buy_px + ibkr_commission(qty, buy_px)) > cash:
                            qty -= 1
                        if qty > 0:
                            cash -= qty * buy_px + ibkr_commission(qty, buy_px)
                            holdings[tk] = cur + qty
                            n_trades += 1

        pos_val = sum(sh * float(closes.loc[dt, tk]) for tk, sh in holdings.items() if pd.notna(closes.loc[dt, tk]))
        eq_vals.append(cash + pos_val)
        in_mkt.append(len(holdings) > 0)

    return {"equity": pd.Series(eq_vals, index=dates), "in_market": pd.Series(in_mkt, index=dates), "n_trades": n_trades}


def run_b7_spy_qqq_mean_reversion(bars: dict, dates: pd.DatetimeIndex, capital: float, slippage_pct: float) -> dict:
    """RSI(2) < 10 above 200 SMA on SPY & QQQ, exit Close > 5 SMA or 5-day time stop."""
    syms = ["SPY", "QQQ"]
    sig_data = {}
    for s in syms:
        df = bars[s]
        c = df["Close"]
        sig_data[s] = {
            "rsi2_prev": _rsi2(c).shift(1).reindex(dates),
            "sma200_prev": c.rolling(200).mean().shift(1).reindex(dates),
            "sma5_prev": c.rolling(5).mean().shift(1).reindex(dates),
            "close_prev": c.shift(1).reindex(dates),
            "open": df["Open"].reindex(dates),
            "close": df["Close"].reindex(dates),
        }

    cash = capital
    holdings: dict[str, dict] = {}
    slip = slippage_pct / 100.0
    eq_vals, in_mkt = [], []
    n_trades = 0

    for i, dt in enumerate(dates):
        # Exits at t Open if t-1 triggered SMA5 cross or 5d time stop
        for s in list(holdings.keys()):
            pos = holdings[s]
            pos["days"] += 1
            cp = sig_data[s]["close_prev"].iloc[i]
            s5 = sig_data[s]["sma5_prev"].iloc[i]
            op = float(sig_data[s]["open"].iloc[i])
            if (pd.notna(cp) and pd.notna(s5) and cp > s5) or pos["days"] >= 5:
                sell_px = op * (1.0 - slip)
                cash += pos["shares"] * sell_px - ibkr_commission(pos["shares"], sell_px)
                del holdings[s]
                n_trades += 1

        # Entries at t Open
        for s in syms:
            if s in holdings:
                continue
            r2 = sig_data[s]["rsi2_prev"].iloc[i]
            cp = sig_data[s]["close_prev"].iloc[i]
            s200 = sig_data[s]["sma200_prev"].iloc[i]
            op = float(sig_data[s]["open"].iloc[i])
            if pd.notna(r2) and pd.notna(cp) and pd.notna(s200) and r2 < 10.0 and cp > s200 and op > 0:
                port_val = cash + sum(h["shares"] * float(sig_data[k]["open"].iloc[i]) for k, h in holdings.items())
                alloc = min(cash, port_val * 0.5)
                buy_px = op * (1.0 + slip)
                qty = int(alloc // buy_px)
                while qty > 0 and (qty * buy_px + ibkr_commission(qty, buy_px)) > cash:
                    qty -= 1
                if qty > 0:
                    cash -= qty * buy_px + ibkr_commission(qty, buy_px)
                    holdings[s] = {"shares": qty, "days": 0}
                    n_trades += 1

        pos_val = sum(h["shares"] * float(sig_data[s]["close"].iloc[i]) for s, h in holdings.items())
        eq_vals.append(cash + pos_val)
        in_mkt.append(len(holdings) > 0)

    return {"equity": pd.Series(eq_vals, index=dates), "in_market": pd.Series(in_mkt, index=dates), "n_trades": n_trades}


def run_b8_cash_tbill(bars: dict, dates: pd.DatetimeIndex, capital: float, slippage_pct: float) -> dict:
    df = bars["BIL"].reindex(dates).ffill().dropna()
    sig = pd.Series(True, index=df.index)
    eq, in_m, n_tr = _trade_single_asset_timing(df, sig, capital, slippage_pct)
    return {"equity": eq, "in_market": in_m, "n_trades": n_tr}
