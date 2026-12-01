"""
data_loader.py — Cached daily OHLCV & universe loader for the benchmark suite.

Uses Yahoo Finance Chart HTTP API (free, no key required) with split/dividend-
adjusted OHLC bars (scaling Open/High/Low by AdjClose/Close) and persistent
disk caching under `backend/benchmark/.cache/` so re-runs are fast and deterministic.
"""

from __future__ import annotations

import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import requests

from strategy.universe_filter import is_special_symbol

logger = logging.getLogger(__name__)

CACHE_DIR = Path(__file__).resolve().parent / ".cache"
ETF_SYMBOLS = ["SPY", "QQQ", "EFA", "AGG", "IEF", "GLD", "DBC", "VNQ", "BIL", "^VIX"]
SECTOR_ETFS = ["XLK", "XLV", "XLF", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU", "XLRE", "XLC"]

# Yahoo period1 = 2015-01-01 00:00:00 UTC, period2 = 2026-12-02 00:00:00 UTC
DEFAULT_PERIOD1 = 1420070400
DEFAULT_PERIOD2 = 1796169600


def _ensure_cache_dir() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)


def fetch_yahoo_daily(
    symbol: str,
    period1: int = DEFAULT_PERIOD1,
    period2: int = DEFAULT_PERIOD2,
    use_cache: bool = True,
) -> Optional[pd.DataFrame]:
    """
    Fetch daily OHLCV bars from Yahoo Finance Chart API and adjust OHLC by AdjClose/Close.
    Returns DataFrame indexed by UTC date (pd.Timestamp) with columns:
      Open, High, Low, Close, Volume
    """
    _ensure_cache_dir()
    safe_name = symbol.replace("^", "_IDX_").replace("/", "_")
    cache_path = CACHE_DIR / f"{safe_name}.parquet"
    csv_cache_path = CACHE_DIR / f"{safe_name}.csv"

    if use_cache and csv_cache_path.exists():
        try:
            df = pd.read_csv(csv_cache_path, index_col=0, parse_dates=True)
            if not df.empty:
                return df
        except Exception:
            pass

    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
        f"?period1={period1}&period2={period2}&interval=1d&events=history"
    )
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

    for attempt in range(3):
        try:
            resp = requests.get(url, headers=headers, timeout=12)
            if resp.status_code == 429:
                time.sleep(1.0 * (attempt + 1))
                continue
            if resp.status_code != 200:
                return None
            payload = resp.json()
            result = (payload.get("chart") or {}).get("result")
            if not result:
                return None
            res = result[0]
            ts = res.get("timestamp") or []
            if not ts:
                return None
            quote = ((res.get("indicators") or {}).get("quote") or [{}])[0]
            adj_list = ((res.get("indicators") or {}).get("adjclose") or [{}])
            adj_close = adj_list[0].get("adjclose") if adj_list else None

            dates = pd.to_datetime([datetime.fromtimestamp(t, timezone.utc).date() for t in ts])
            df = pd.DataFrame(
                {
                    "Open": quote.get("open"),
                    "High": quote.get("high"),
                    "Low": quote.get("low"),
                    "Close": quote.get("close"),
                    "Volume": quote.get("volume"),
                },
                index=dates,
            )
            df = df.dropna(subset=["Close", "Open", "High", "Low"]).copy()
            df = df[~df.index.duplicated(keep="last")].sort_index()
            if df.empty:
                return None

            # Adjust OHLC consistently using adjclose ratio (unless index like ^VIX)
            if adj_close is not None and not symbol.startswith("^"):
                adj_s = pd.Series(adj_close, index=dates).reindex(df.index)
                valid = adj_s.notna() & (df["Close"] > 0) & (adj_s > 0)
                ratio = pd.Series(1.0, index=df.index)
                ratio.loc[valid] = adj_s.loc[valid] / df.loc[valid, "Close"]
                for col in ("Open", "High", "Low", "Close"):
                    df[col] = (df[col] * ratio).astype(float)

            df["Volume"] = df["Volume"].fillna(0).astype(float)
            if use_cache:
                df.to_csv(csv_cache_path)
            return df
        except Exception as exc:
            logger.debug("Yahoo fetch %s attempt %d failed: %s", symbol, attempt + 1, exc)
            time.sleep(0.4 * (attempt + 1))
    return None


def fetch_liquid_us_universe(max_tickers: int = 160) -> tuple[list[str], dict[str, str], dict[str, float]]:
    """
    Fetch surviving liquid US equities from Nasdaq screener API (cached on disk).
    Returns (tickers, sector_map, mcap_map).
    Note: Nasdaq screener only includes currently listed stocks (survivorship-biased).
    """
    _ensure_cache_dir()
    meta_cache = CACHE_DIR / "universe_meta.json"
    if meta_cache.exists():
        try:
            cached = json.loads(meta_cache.read_text(encoding="utf-8"))
            tickers = cached.get("tickers", [])[:max_tickers]
            return tickers, cached.get("sectors", {}), cached.get("mcaps", {})
        except Exception:
            pass

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Accept": "application/json",
        "Origin": "https://www.nasdaq.com",
        "Referer": "https://www.nasdaq.com/",
    }
    url = "https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=5000&offset=0"
    resp = requests.get(url, headers=headers, timeout=20)
    resp.raise_for_status()
    rows = resp.json().get("data", {}).get("table", {}).get("rows", [])

    candidates = []
    sectors: dict[str, str] = {}
    mcaps: dict[str, float] = {}
    for row in rows:
        sym = (row.get("symbol") or "").strip().upper()
        if is_special_symbol(sym):
            continue
        try:
            px = float((row.get("lastsale") or "").replace("$", "").replace(",", "").strip() or 0.0)
            mcap = float((row.get("marketCap") or "").replace(",", "").strip() or 0.0)
            vol = float((row.get("volume") or "").replace(",", "").strip() or 0.0)
        except (ValueError, TypeError):
            continue
        if px < 3.0 or mcap < 150_000_000.0:
            continue
        dollar_vol = px * vol
        sec = (row.get("sector") or "Unknown").strip() or "Unknown"
        candidates.append((sym, dollar_vol, sec, mcap))

    candidates.sort(key=lambda x: x[1], reverse=True)
    selected = candidates[:max_tickers]
    tickers = [c[0] for c in selected]
    for sym, _, sec, mcap in selected:
        sectors[sym] = sec
        mcaps[sym] = mcap

    meta_cache.write_text(
        json.dumps({"tickers": tickers, "sectors": sectors, "mcaps": mcaps}, indent=2),
        encoding="utf-8",
    )
    return tickers, sectors, mcaps


def load_all_market_data(
    max_universe: int = 160,
    max_workers: int = 12,
) -> dict:
    """Load ETFs, VIX, Sector ETFs, and liquid equity universe bars into memory."""
    tickers, sector_map, mcap_map = fetch_liquid_us_universe(max_tickers=max_universe)
    all_symbols = list(dict.fromkeys(ETF_SYMBOLS + SECTOR_ETFS + tickers))

    bars: dict[str, pd.DataFrame] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = {pool.submit(fetch_yahoo_daily, sym): sym for sym in all_symbols}
        for fut in as_completed(futs):
            sym = futs[fut]
            try:
                df = fut.result()
                if df is not None and len(df) >= 260:
                    bars[sym] = df
            except Exception:
                pass

    valid_universe = [t for t in tickers if t in bars]
    return {
        "bars": bars,
        "universe": valid_universe,
        "sector_map": sector_map,
        "mcap_map": mcap_map,
        "etfs": [s for s in ETF_SYMBOLS if s in bars],
        "sector_etfs": [s for s in SECTOR_ETFS if s in bars],
    }
