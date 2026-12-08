"""
data_validation.py — Fail-closed pre-rebalance data checks.

If any check fails the caller MUST skip the rebalance, keep positions and their stops, alert, and
retry at the next schedule. Never trade on stale or empty data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Optional

import pandas as pd

MAX_ONE_DAY_MOVE = 0.25     # pre-registered; larger moves need corroboration
CROSS_SOURCE_TOL = 0.01     # pre-registered; 1% latest-close tolerance


@dataclass
class ValidationResult:
    ok: bool = True
    failures: list[str] = field(default_factory=list)

    def fail(self, msg: str) -> None:
        self.ok = False
        self.failures.append(msg)


def validate_for_rebalance(
    bars: dict[str, Optional[pd.DataFrame]],
    needed: list[str],
    expected_last_date: date,
    cross_source_closes: Optional[dict[str, float]] = None,
    corroborated_moves: Optional[set[str]] = None,
    min_bars: int = 2,
    require_cross_check: bool = False,
) -> ValidationResult:
    """
    bars: symbol -> OHLCV DataFrame (DatetimeIndex, 'Close'), from the primary/chain source.
    cross_source_closes: symbol -> latest close from an independent source.
    corroborated_moves: symbols whose big one-day move is confirmed by a second source.
    """
    res = ValidationResult()
    corroborated_moves = corroborated_moves or set()
    for sym in needed:
        df = bars.get(sym)
        if df is None or len(df) < min_bars or "Close" not in df.columns:
            res.fail(f"{sym}: no bars")
            continue
        closes = pd.to_numeric(df["Close"], errors="coerce")
        if closes.isna().iloc[-1] or (closes.iloc[-min_bars:] <= 0).any():
            res.fail(f"{sym}: zero/negative/NaN recent price")
            continue
        last = pd.Timestamp(df.index[-1]).date()
        if last != expected_last_date:
            res.fail(f"{sym}: last bar {last} != expected {expected_last_date}")
            continue
        move = abs(float(closes.iloc[-1] / closes.iloc[-2]) - 1.0)
        if move > MAX_ONE_DAY_MOVE and sym not in corroborated_moves:
            res.fail(f"{sym}: uncorroborated one-day move {move:.1%}")
        if cross_source_closes is not None and sym in cross_source_closes:
            other = cross_source_closes[sym]
            if not (other > 0) or abs(float(closes.iloc[-1]) / other - 1.0) > CROSS_SOURCE_TOL:
                res.fail(f"{sym}: cross-source close mismatch ({float(closes.iloc[-1]):.4f} vs {other})")
        elif require_cross_check:
            res.fail(f"{sym}: cross-source check unavailable")
    return res
