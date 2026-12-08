"""
Multi-Provider Market Data Abstraction & Fallback Chain (V2)
============================================================
Live data path only:
  1. IBKR (primary live source via IBKRClient historical bars)
  2. yfinance (fallback)
  3. Alpaca (free tier fallback, IEX feed)
  4. Tiingo (free tier fallback)

EODHD is backtest-only (`backend/benchmark/eodhd_loader.py`) and is NEVER called here.
Unused legacy stock-screener providers (Finnhub, FMP, Polygon) have been removed.
"""

from __future__ import annotations

import logging
import os
import threading
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

logger = logging.getLogger(__name__)


def _rest_get_json(url: str, params: dict, headers: Optional[dict] = None):
    import requests
    r = requests.get(url, params=params, headers=headers, timeout=15)
    r.raise_for_status()
    return r.json()


class MarketDataProvider:
    name: str = "base"
    adjusted_prices: bool = True

    def is_configured(self) -> bool:
        return True

    def fetch_daily_bars(self, ticker: str, lookback_days: int = 365) -> Optional[dict]:
        return None


class IBKRProvider(MarketDataProvider):
    """Primary live source. Needs a connected IBKRClient injected via set_client()."""
    name = "ibkr"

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


class YahooFinanceProvider(MarketDataProvider):
    name = "yfinance"

    def fetch_daily_bars(self, ticker: str, lookback_days: int = 365) -> Optional[dict]:
        try:
            from strategy.data_layer import fetch_ohlcv
            period = "2y" if lookback_days > 365 else "1y"
            df = fetch_ohlcv(ticker, period=period)
            if df is not None and len(df) > 0:
                return {"df": df, "provider": self.name, "adjusted": True}
        except Exception as exc:
            logger.debug("[Provider:yfinance] fetch_daily_bars(%s) failed: %s", ticker, exc)
        return None


class AlpacaProvider(MarketDataProvider):
    name = "alpaca"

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


class TiingoProvider(MarketDataProvider):
    name = "tiingo"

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
                {"startDate": start},
                {"Authorization": f"Token {os.getenv('TIINGO_API_KEY')}"},
            )
            if not rows:
                return None
            df = pd.DataFrame(rows)
            df.index = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
            df = df.rename(columns={
                "adjOpen": "Open", "adjHigh": "High", "adjLow": "Low",
                "adjClose": "Close", "adjVolume": "Volume",
            })
            return {"df": df[["Open", "High", "Low", "Close", "Volume"]], "provider": self.name, "adjusted": True}
        except Exception as exc:
            logger.debug("[Provider:tiingo] fetch_daily_bars(%s) failed: %s", ticker, type(exc).__name__)
        return None


class ProviderChain:
    def __init__(self, providers: Optional[dict[str, MarketDataProvider]] = None):
        self.providers: dict[str, MarketDataProvider] = providers or {
            "ibkr": IBKRProvider(),
            "yfinance": YahooFinanceProvider(),
            "alpaca": AlpacaProvider(),
            "tiingo": TiingoProvider(),
        }
        self.chains = {
            "daily_bars": ["ibkr", "yfinance", "alpaca", "tiingo"],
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

    def get_configured_summary(self) -> dict[str, list[str]]:
        return {
            dtype: [p for p in chain if self.providers.get(p) and self.providers[p].is_configured()]
            for dtype, chain in self.chains.items()
        }


_default_chain = ProviderChain()


def get_provider_chain() -> ProviderChain:
    return _default_chain
