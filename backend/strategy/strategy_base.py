"""
strategy_base.py — Canonical Strategy interface & portfolio domain types.

Used identically by both live execution and the backtest harness so signal
generation cannot diverge between research and production.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Protocol, runtime_checkable

import pandas as pd


@dataclass(frozen=True)
class PortfolioState:
    as_of: date
    cash: float
    equity: float
    positions: dict[str, int] = field(default_factory=dict)
    entry_prices: dict[str, float] = field(default_factory=dict)
    stop_prices: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class TargetPortfolio:
    as_of: date
    target_weights: dict[str, float]
    stop_prices: dict[str, float] = field(default_factory=dict)
    target_prices: dict[str, float] = field(default_factory=dict)
    reasons: dict[str, str] = field(default_factory=dict)
    data_timestamps: dict[str, str] = field(default_factory=dict)
    hold_existing: bool = False


class DataView:
    """Read-only, strictly point-in-time market data view (never exposes bars > as_of)."""

    def __init__(self, bars: dict[str, pd.DataFrame], as_of: pd.Timestamp, sector_map: dict[str, str] | None = None):
        self._bars = bars
        self._as_of = pd.Timestamp(as_of)
        self.sector_map = sector_map or {}

    @property
    def as_of(self) -> pd.Timestamp:
        return self._as_of

    def symbols(self) -> list[str]:
        return list(self._bars.keys())

    def history(self, symbol: str, lookback: int | None = None) -> pd.DataFrame:
        df = self._bars.get(symbol)
        if df is None or df.empty:
            return pd.DataFrame()
        pos = int(df.index.searchsorted(self._as_of, side="right"))
        if pos <= 0:
            return df.iloc[0:0]
        if lookback is not None and pos > lookback:
            return df.iloc[pos - lookback : pos]
        return df.iloc[:pos]


@runtime_checkable
class Strategy(Protocol):
    name: str

    def generate_targets(
        self,
        as_of: pd.Timestamp,
        data_view: DataView,
        portfolio_state: PortfolioState,
    ) -> TargetPortfolio:
        ...


def ibkr_fixed_commission(shares: int, price: float) -> float:
    """IBKR Fixed US Equity pricing: $0.005/share, $1.00 minimum, capped at 1% of trade value."""
    if shares <= 0 or price <= 0:
        return 0.0
    notional = shares * price
    return round(min(0.01 * notional, max(1.00, 0.005 * shares)), 4)
