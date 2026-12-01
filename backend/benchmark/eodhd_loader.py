"""
eodhd_loader.py — EODHD Historian survivorship-free data loader & disk cache.

Reads EODHD_API_KEY from environment only (never logs or stores the key).
Caches US active + delisted symbol directories and EOD OHLCV bars under
`backend/benchmark/.cache/eodhd/` so repeated runs use 0 API calls.
"""

from __future__ import annotations

import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
import requests

_SPECIAL_SUFFIX_CHARS = set("WRUPQZL")


def _is_special_symbol(symbol: str) -> bool:
    if not symbol or any(c in symbol for c in (".", "+", "-", "^", "=", "/")):
        return True
    if symbol.startswith("$") or " " in symbol:
        return True
    if len(symbol) > 4 and symbol[-1] in _SPECIAL_SUFFIX_CHARS and len(symbol[:-1]) >= 4:
        return True
    return symbol.lower().endswith("test")

logger = logging.getLogger(__name__)

EODHD_CACHE = Path(__file__).resolve().parent / ".cache" / "eodhd"


def _api_key() -> str:
    key = os.getenv("EODHD_API_KEY", "").strip()
    if not key:
        return ""
    return key


def fetch_eodhd_symbol_list(delisted: bool = False, use_cache: bool = True) -> list[dict]:
    """Fetch US exchange symbol list (active or delisted=1) from EODHD."""
    EODHD_CACHE.mkdir(parents=True, exist_ok=True)
    fname = "us_delisted.json" if delisted else "us_active.json"
    cache_path = EODHD_CACHE / fname
    if use_cache and cache_path.exists():
        return json.loads(cache_path.read_text(encoding="utf-8"))

    url = "https://eodhd.com/api/exchange-symbol-list/US"
    params = {"api_token": _api_key(), "fmt": "json"}
    if delisted:
        params["delisted"] = "1"
    resp = requests.get(url, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    cache_path.write_text(json.dumps(data), encoding="utf-8")
    return data


def fetch_eodhd_eod(
    symbol: str,
    from_date: str = "2007-01-01",
    to_date: str = "2026-12-01",
    use_cache: bool = True,
) -> Optional[pd.DataFrame]:
    """
    Fetch split/dividend-adjusted EOD OHLCV for `<symbol>.US` from EODHD.
    Scales Open/High/Low by (adjusted_close / close) to keep bars consistent.
    """
    EODHD_CACHE.mkdir(parents=True, exist_ok=True)
    safe = symbol.replace("/", "_").replace("^", "_IDX_")
    cache_path = EODHD_CACHE / f"{safe}.csv"
    if use_cache and cache_path.exists():
        try:
            df = pd.read_csv(cache_path, index_col=0, parse_dates=True)
            if not df.empty:
                return df
        except Exception:
            pass

    key = _api_key()
    if not key:
        return None
    url = f"https://eodhd.com/api/eod/{symbol}.US"
    params = {"api_token": key, "from": from_date, "to": to_date, "fmt": "json"}
    for attempt in range(3):
        try:
            resp = requests.get(url, params=params, timeout=15)
            if resp.status_code == 429:
                time.sleep(1.0 * (attempt + 1))
                continue
            if resp.status_code != 200:
                return None
            rows = resp.json()
            if not isinstance(rows, list) or len(rows) < 20:
                return None
            df = pd.DataFrame(rows)
            df["date"] = pd.to_datetime(df["date"])
            df = df.set_index("date").sort_index()
            df = df[~df.index.duplicated(keep="last")]
            for col in ("open", "high", "low", "close", "adjusted_close", "volume"):
                df[col] = pd.to_numeric(df[col], errors="coerce")
            df = df.dropna(subset=["open", "high", "low", "close", "adjusted_close"])
            df = df[df["close"] > 0].copy()
            if df.empty:
                return None

            ratio = (df["adjusted_close"] / df["close"]).clip(0.01, 100.0)
            out = pd.DataFrame(
                {
                    "Open": df["open"] * ratio,
                    "High": df["high"] * ratio,
                    "Low": df["low"] * ratio,
                    "Close": df["adjusted_close"],
                    "RawClose": df["close"],
                    "Volume": df["volume"].fillna(0.0),
                },
                index=df.index,
            )
            if use_cache:
                out.to_csv(cache_path)
            return out
        except Exception:
            time.sleep(0.4 * (attempt + 1))
    return None


def build_survivorship_free_stock_sample(
    n_active: int = 150,
    n_delisted: int = 120,
    seed: int = 42,
) -> dict:
    """
    Build a point-in-time survivorship-free US common-stock universe from EODHD
    (active NYSE/NASDAQ stocks + delisted NYSE/NASDAQ stocks), returning bars,
    delisted_flags, and first/last traded dates.
    """
    EODHD_CACHE.mkdir(parents=True, exist_ok=True)
    manifest_path = EODHD_CACHE / f"sf_manifest_{n_active}_{n_delisted}_{seed}.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        bars = {}
        is_delisted = {}
        for sym, d_flag in manifest.items():
            df = fetch_eodhd_eod(sym, from_date="2014-01-01", to_date="2026-12-01")
            if df is not None and len(df) >= 120:
                bars[sym] = df
                is_delisted[sym] = bool(d_flag)
        return {
            "bars": bars,
            "is_delisted": is_delisted,
            "active_count": sum(1 for v in is_delisted.values() if not v),
            "delisted_count": sum(1 for v in is_delisted.values() if v),
        }

    active_list = fetch_eodhd_symbol_list(delisted=False)
    delisted_list = fetch_eodhd_symbol_list(delisted=True)

    major_exch = {"NYSE", "NASDAQ", "NYSE ARCA", "NYSE MKT", "BATS"}
    active_syms = [
        r["Code"] for r in active_list
        if r.get("Type") == "Common Stock"
        and (r.get("Exchange") or "").upper() in major_exch
        and not _is_special_symbol(r.get("Code", ""))
    ]
    delisted_syms = [
        r["Code"] for r in delisted_list
        if r.get("Type") == "Common Stock"
        and (r.get("Exchange") or "").upper() in major_exch
        and not _is_special_symbol(r.get("Code", ""))
    ]

    rng = np.random.default_rng(seed)
    # Include liquid surviving leaders from cached Nasdaq meta if available + random active/delisted
    meta_file = Path(__file__).resolve().parent / ".cache" / "universe_meta.json"
    seeded_active: list[str] = []
    if meta_file.exists():
        try:
            seeded_active = json.loads(meta_file.read_text(encoding="utf-8")).get("tickers", [])[:n_active]
        except Exception:
            pass
    if len(seeded_active) < n_active and active_syms:
        rem = [s for s in active_syms if s not in seeded_active]
        extra = list(rng.choice(rem, size=min(n_active - len(seeded_active), len(rem)), replace=False))
        seeded_active.extend(extra)

    delisted_sample: list[str] = []
    if delisted_syms:
        delisted_sample = list(rng.choice(delisted_syms, size=min(n_delisted * 2, len(delisted_syms)), replace=False))

    bars: dict[str, pd.DataFrame] = {}
    is_delisted: dict[str, bool] = {}

    def _fetch_pair(sym: str, delist_flag: bool):
        df = fetch_eodhd_eod(sym, from_date="2014-01-01", to_date="2026-12-01")
        return sym, delist_flag, df

    tasks = [(s, False) for s in seeded_active] + [(s, True) for s in delisted_sample]
    with ThreadPoolExecutor(max_workers=10) as pool:
        futs = [pool.submit(_fetch_pair, s, d) for s, d in tasks]
        delist_kept = 0
        for fut in as_completed(futs):
            sym, d_flag, df = fut.result()
            if df is None or len(df) < 120:
                continue
            # Only keep delisted stocks that actually traded in 2015+
            if d_flag:
                if df.index[-1] < pd.Timestamp("2015-06-01") or delist_kept >= n_delisted:
                    continue
                delist_kept += 1
            bars[sym] = df
            is_delisted[sym] = d_flag

    manifest_path.write_text(json.dumps(is_delisted), encoding="utf-8")
    return {
        "bars": bars,
        "is_delisted": is_delisted,
        "active_count": sum(1 for v in is_delisted.values() if not v),
        "delisted_count": sum(1 for v in is_delisted.values() if v),
    }
