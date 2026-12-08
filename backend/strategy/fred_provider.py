"""
fred_provider.py — Small FRED client for the risk-free rate (DTB3) and VIX (VIXCLS).

* Key comes from the FRED_API_KEY environment variable (backend only). It is never logged and never
  included in exception text we surface.
* Results are cached (TTL) so repeated calls do not hammer FRED.
* If the key is missing or FRED is down, `get_cash_hurdle()` falls back to the trailing return of a
  T-bill ETF (BIL, then SGOV) from the bars supplied by the caller.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Callable, Optional

logger = logging.getLogger(__name__)

FRED_URL = "https://api.stlouisfed.org/fred/series/observations"
TBILL_SERIES = "DTB3"
VIX_SERIES = "VIXCLS"
CACHE_TTL_SECONDS = 6 * 3600


class FredProvider:
    def __init__(self, http_get: Optional[Callable[..., dict]] = None, clock: Callable[[], float] = time.time):
        self._http_get = http_get or self._default_get
        self._clock = clock
        self._cache: dict[str, tuple[float, list[tuple[str, float]]]] = {}

    @staticmethod
    def _default_get(url: str, params: dict) -> dict:
        import requests
        r = requests.get(url, params=params, timeout=15)
        r.raise_for_status()
        return r.json()

    def is_configured(self) -> bool:
        return bool(os.getenv("FRED_API_KEY"))

    def fetch_series(self, series_id: str, start: Optional[str] = None) -> Optional[list[tuple[str, float]]]:
        """[(YYYY-MM-DD, value)] ascending with FRED's '.' missing markers dropped, or None on any failure."""
        key = os.getenv("FRED_API_KEY")
        if not key:
            return None
        ck = f"{series_id}|{start}"
        hit = self._cache.get(ck)
        if hit and self._clock() - hit[0] < CACHE_TTL_SECONDS:
            return hit[1]
        params = {"series_id": series_id, "api_key": key, "file_type": "json", "sort_order": "asc"}
        if start:
            params["observation_start"] = start
        try:
            payload = self._http_get(FRED_URL, params)
            rows = [(o["date"], float(o["value"])) for o in payload.get("observations", [])
                    if o.get("value") not in (None, ".", "")]
        except Exception as exc:  # type only: message could echo the request URL (with key)
            logger.warning("[FRED] %s fetch failed: %s", series_id, type(exc).__name__)
            return hit[1] if hit else None
        if not rows:
            return None
        self._cache[ck] = (self._clock(), rows)
        return rows

    def latest_tbill_rate(self) -> Optional[float]:
        """Annualised 3-month T-bill rate as a decimal (e.g. 0.045), or None."""
        rows = self.fetch_series(TBILL_SERIES, start="2000-01-01")
        return rows[-1][1] / 100.0 if rows else None

    def latest_vix(self) -> Optional[float]:
        rows = self.fetch_series(VIX_SERIES, start="2000-01-01")
        return rows[-1][1] if rows else None


def etf_cash_return(bars_by_symbol: dict, lookback: int = 252, symbols=("BIL", "SGOV")) -> Optional[float]:
    """Trailing `lookback`-day return of the first available T-bill ETF; None if none usable."""
    for sym in symbols:
        df = bars_by_symbol.get(sym)
        if df is None or len(df) <= lookback:
            continue
        p0, p1 = float(df["Close"].iloc[-1 - lookback]), float(df["Close"].iloc[-1])
        if p0 > 0 and p1 > 0:
            return p1 / p0 - 1.0
    return None


def get_cash_hurdle(
    bars_by_symbol: dict, fred: Optional[FredProvider] = None, lookback: int = 252
) -> tuple[float, str]:
    """
    Return (12m cash hurdle as a decimal return, source). FRED first (annual rate used as the
    trailing-year return proxy), then BIL/SGOV, else 0.0 with source 'none' (caller should alert).
    """
    fred = fred or FredProvider()
    rate = fred.latest_tbill_rate()
    if rate is not None:
        return rate, "fred:DTB3"
    etf = etf_cash_return(bars_by_symbol, lookback)
    if etf is not None:
        return etf, "etf:BIL/SGOV"
    return 0.0, "none"
