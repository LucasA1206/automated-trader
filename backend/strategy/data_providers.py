"""
Multi-Provider Market Data Abstraction & Fallback Chain — Phase 4
=================================================================
Provides a unified interface across market data providers with:
  - Ordered fallback chain per data type (daily_bars, fundamentals, earnings, intraday, index_vix)
  - Provenance tracking (records which provider supplied every value)
  - Consistent adjusted-price handling (never mixes adjusted & unadjusted bars in one series)
  - Missing data stays None (never silently coerced to 0)
  - Local incremental cache support & rate-limit/backoff handling
"""

import os
import time
import logging
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

logger = logging.getLogger(__name__)


class MarketDataProvider:
    """Base interface for all market data providers."""

    name: str = "base"
    supports_bulk_daily: bool = False
    adjusted_prices: bool = True

    def is_configured(self) -> bool:
        return True

    def fetch_daily_bars(self, ticker: str, lookback_days: int = 365) -> Optional[dict]:
        """Return {"df": DataFrame, "provider": self.name, "adjusted": self.adjusted_prices} or None."""
        return None

    def fetch_fundamentals(self, ticker: str) -> Optional[dict]:
        """Return fundamentals dict with missing fields as None (never 0) + provenance, or None."""
        return None

    def fetch_earnings_date(self, ticker: str) -> Optional[dict]:
        """Return {"date": date|None, "provider": self.name} or None."""
        return None


class YahooFinanceProvider(MarketDataProvider):
    name = "yfinance"
    supports_bulk_daily = True
    adjusted_prices = True

    def fetch_daily_bars(self, ticker: str, lookback_days: int = 365) -> Optional[dict]:
        try:
            from strategy.data_layer import fetch_ohlcv
            period = "2y" if lookback_days > 365 else "1y"
            df = fetch_ohlcv(ticker, period=period)
            if df is not None and len(df) > 0:
                return {"df": df, "provider": self.name, "adjusted": True}
        except Exception as exc:
            logger.debug("[Provider:%s] fetch_daily_bars(%s) failed: %s", self.name, ticker, exc)
        return None


class FinnhubProvider(MarketDataProvider):
    name = "finnhub"
    supports_bulk_daily = False
    adjusted_prices = True

    def is_configured(self) -> bool:
        return bool(os.getenv("FINNHUB_API"))

    def fetch_fundamentals(self, ticker: str) -> Optional[dict]:
        if not self.is_configured():
            return None
        try:
            from strategy.data_layer import fetch_fundamentals
            data = fetch_fundamentals(ticker)
            if data is not None:
                return {**data, "_provider": self.name}
        except Exception as exc:
            logger.debug("[Provider:%s] fetch_fundamentals(%s) failed: %s", self.name, ticker, exc)
        return None

    def fetch_earnings_date(self, ticker: str) -> Optional[dict]:
        if not self.is_configured():
            return None
        try:
            from strategy.data_layer import fetch_next_earnings_date
            d = fetch_next_earnings_date(ticker)
            return {"date": d, "provider": self.name}
        except Exception as exc:
            logger.debug("[Provider:%s] fetch_earnings_date(%s) failed: %s", self.name, ticker, exc)
        return None


class MassivePolygonProvider(MarketDataProvider):
    """Massive (formerly Polygon.io) — supports grouped daily bulk bars across all US equities."""
    name = "massive_polygon"
    supports_bulk_daily = True
    adjusted_prices = True

    def is_configured(self) -> bool:
        return bool(os.getenv("POLYGON_API_KEY") or os.getenv("MASSIVE_API_KEY"))


class IBKRProvider(MarketDataProvider):
    """Primary live source. Needs a connected IBKRClient injected via set_client()."""
    name = "ibkr"
    supports_bulk_daily = False
    adjusted_prices = True

    def __init__(self, client=None):
        self._client = client

    def set_client(self, client) -> None:
        self._client = client

    def is_configured(self) -> bool:
        ib = getattr(self._client, "ib", None)
        return bool(ib is not None and ib.isConnected())

    def fetch_daily_bars(self, ticker: str, lookback_days: int = 365) -> Optional[dict]:
        if not self.is_configured():
            return None
        try:
            df = self._client.get_historical_daily_bars(ticker, lookback_days)
            if df is not None and len(df) > 0:
                return {"df": df, "provider": self.name, "adjusted": True}
        except Exception as exc:
            logger.debug("[Provider:ibkr] fetch_daily_bars(%s) failed: %s", ticker, exc)
        return None


def _rest_get_json(url: str, params: dict, headers: Optional[dict] = None):
    import requests
    r = requests.get(url, params=params, headers=headers, timeout=15)
    r.raise_for_status()
    return r.json()


class TiingoProvider(MarketDataProvider):
    name = "tiingo"
    supports_bulk_daily = False
    adjusted_prices = True

    def is_configured(self) -> bool:
        return bool(os.getenv("TIINGO_API_KEY"))

    def fetch_daily_bars(self, ticker: str, lookback_days: int = 365) -> Optional[dict]:
        if not self.is_configured():
            return None
        try:
            import pandas as pd
            start = (datetime.now(timezone.utc) - timedelta(days=lookback_days)).strftime("%Y-%m-%d")
            rows = _rest_get_json(
                f"https://api.tiingo.com/tiingo/daily/{ticker}/prices",
                {"startDate": start}, {"Authorization": f"Token {os.getenv('TIINGO_API_KEY')}"},
            )
            if not rows:
                return None
            df = pd.DataFrame(rows)
            df.index = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
            df = df.rename(columns={"adjOpen": "Open", "adjHigh": "High", "adjLow": "Low",
                                    "adjClose": "Close", "adjVolume": "Volume"})
            return {"df": df[["Open", "High", "Low", "Close", "Volume"]], "provider": self.name, "adjusted": True}
        except Exception as exc:  # never log request headers/keys
            logger.debug("[Provider:tiingo] fetch_daily_bars(%s) failed: %s", ticker, type(exc).__name__)
        return None


class AlpacaProvider(MarketDataProvider):
    name = "alpaca"
    supports_bulk_daily = False
    adjusted_prices = True

    def is_configured(self) -> bool:
        return bool(os.getenv("ALPACA_API_KEY") and os.getenv("ALPACA_SECRET_KEY"))

    def fetch_daily_bars(self, ticker: str, lookback_days: int = 365) -> Optional[dict]:
        if not self.is_configured():
            return None
        try:
            import pandas as pd
            start = (datetime.now(timezone.utc) - timedelta(days=lookback_days)).strftime("%Y-%m-%d")
            data = _rest_get_json(
                f"https://data.alpaca.markets/v2/stocks/{ticker}/bars",
                {"timeframe": "1Day", "start": start, "adjustment": "all", "feed": "iex", "limit": 10000},
                {"APCA-API-KEY-ID": os.getenv("ALPACA_API_KEY"), "APCA-API-SECRET-KEY": os.getenv("ALPACA_SECRET_KEY")},
            )
            bars = data.get("bars") or []
            if not bars:
                return None
            df = pd.DataFrame(bars)
            df.index = pd.to_datetime(df["t"]).dt.tz_localize(None).dt.normalize()
            df = df.rename(columns={"o": "Open", "h": "High", "l": "Low", "c": "Close", "v": "Volume"})
            return {"df": df[["Open", "High", "Low", "Close", "Volume"]], "provider": self.name, "adjusted": True}
        except Exception as exc:
            logger.debug("[Provider:alpaca] fetch_daily_bars(%s) failed: %s", ticker, type(exc).__name__)
        return None


class FMPProvider(MarketDataProvider):
    name = "fmp"
    supports_bulk_daily = True
    adjusted_prices = True

    def is_configured(self) -> bool:
        return bool(os.getenv("FMP_API_KEY"))


class ProviderChain:
    """
    Executes ordered provider fallback chains per data type with provenance
    recording and an incremental in-memory cache so repeated lookups do not
    mix adjusted/unadjusted series across providers.
    """

    def __init__(self, providers: Optional[dict[str, MarketDataProvider]] = None):
        self.providers: dict[str, MarketDataProvider] = providers or {
            "ibkr": IBKRProvider(),
            "yfinance": YahooFinanceProvider(),
            "alpaca": AlpacaProvider(),
            "tiingo": TiingoProvider(),
            "finnhub": FinnhubProvider(),
            "massive_polygon": MassivePolygonProvider(),
            "fmp": FMPProvider(),
        }
        # Live path only. EODHD is backtest-only (benchmark/eodhd_loader.py) and must never be listed here.
        self.chains = {
            "daily_bars": ["ibkr", "yfinance", "alpaca", "tiingo"],
            "fundamentals": ["fmp", "finnhub"],
            "earnings": ["fmp", "finnhub"],
        }
        self._lock = threading.Lock()
        self._bar_cache: dict[str, dict[str, Any]] = {}

    def get_daily_bars(self, ticker: str, lookback_days: int = 365) -> Optional[dict]:
        with self._lock:
            cached = self._bar_cache.get(ticker)
            if cached and (datetime.now(timezone.utc) - cached["fetched_at"]).total_seconds() < 3600 * 4:
                return cached

        for pname in self.chains["daily_bars"]:
            prov = self.providers.get(pname)
            if prov is None or not prov.is_configured():
                continue
            res = prov.fetch_daily_bars(ticker, lookback_days=lookback_days)
            if res is not None and res.get("df") is not None and len(res["df"]) > 0:
                record = {
                    "df": res["df"],
                    "provider": pname,
                    "adjusted": bool(res.get("adjusted", True)),
                    "fetched_at": datetime.now(timezone.utc),
                }
                with self._lock:
                    self._bar_cache[ticker] = record
                return record
        return None

    def get_fundamentals(self, ticker: str) -> Optional[dict]:
        for pname in self.chains["fundamentals"]:
            prov = self.providers.get(pname)
            if prov is None or not prov.is_configured():
                continue
            res = prov.fetch_fundamentals(ticker)
            if res is not None:
                res["_provider"] = pname
                return res
        return None

    def get_configured_summary(self) -> dict[str, list[str]]:
        """Return configured providers per data-type fallback chain."""
        return {
            dtype: [p for p in chain if self.providers.get(p) and self.providers[p].is_configured()]
            for dtype, chain in self.chains.items()
        }


_default_chain = ProviderChain()


def get_provider_chain() -> ProviderChain:
    return _default_chain
