"""
sector_map.py — GICS-style equity sector mapping, ETF asset-class tags,
SEC SIC fallback, and >2% Unknown validation gate.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

ETF_ASSET_CLASSES: dict[str, str] = {
    "SPY": "ETF:US_Equity",
    "QQQ": "ETF:US_Tech_Equity",
    "EFA": "ETF:Intl_Developed_Equity",
    "EEM": "ETF:Emerging_Markets_Equity",
    "IEF": "ETF:US_Treasury_7_10Y",
    "TLT": "ETF:US_Treasury_20Y_Plus",
    "AGG": "ETF:US_Aggregate_Bond",
    "BND": "ETF:US_Aggregate_Bond",
    "BIL": "ETF:Cash_T_Bill",
    "SHV": "ETF:Cash_T_Bill",
    "GLD": "ETF:Commodity_Gold",
    "DBC": "ETF:Commodity_Broad",
    "VNQ": "ETF:Real_Estate",
    "MTUM": "ETF:Factor_Momentum",
    "QUAL": "ETF:Factor_Quality",
    "USMV": "ETF:Factor_MinVol",
    "VLUE": "ETF:Factor_Value",
    "XLK": "ETF:Sector_Technology",
    "XLV": "ETF:Sector_HealthCare",
    "XLF": "ETF:Sector_Financials",
    "XLY": "ETF:Sector_ConsDiscretionary",
    "XLP": "ETF:Sector_ConsStaples",
    "XLE": "ETF:Sector_Energy",
    "XLI": "ETF:Sector_Industrials",
    "XLB": "ETF:Sector_Materials",
    "XLU": "ETF:Sector_Utilities",
    "XLRE": "ETF:Sector_RealEstate",
    "XLC": "ETF:Sector_Communication",
}


def sic_to_gics_sector(sic_code: int | str | None) -> str:
    """Map an SEC 4-digit SIC code to a GICS-style sector name."""
    if sic_code is None:
        return "Unknown"
    try:
        sic = int(sic_code)
    except (TypeError, ValueError):
        return "Unknown"
    if 100 <= sic <= 999:
        return "Consumer Staples"
    if 1000 <= sic <= 1499:
        return "Energy" if 1300 <= sic <= 1399 else "Basic Materials"
    if 1500 <= sic <= 1799:
        return "Industrials"
    if 2000 <= sic <= 2199:
        return "Consumer Staples"
    if 2200 <= sic <= 2799:
        return "Consumer Discretionary"
    if 2800 <= sic <= 2899:
        return "Health Care" if sic in (2833, 2834, 2835, 2836) else "Basic Materials"
    if 2900 <= sic <= 2999:
        return "Energy"
    if 3000 <= sic <= 3499:
        return "Industrials"
    if 3500 <= sic <= 3699:
        return "Technology" if sic in (3570, 3571, 3572, 3577, 3674) else "Industrials"
    if 3700 <= sic <= 3999:
        return "Health Care" if 3841 <= sic <= 3845 else "Industrials"
    if 4000 <= sic <= 4899:
        return "Telecommunications" if 4800 <= sic <= 4899 else "Industrials"
    if 4900 <= sic <= 4999:
        return "Utilities"
    if 5000 <= sic <= 5999:
        return "Consumer Discretionary"
    if 6000 <= sic <= 6499:
        return "Finance"
    if 6500 <= sic <= 6599:
        return "Real Estate"
    if 6700 <= sic <= 6799:
        return "Finance"
    if 7370 <= sic <= 7379:
        return "Technology"
    if 8000 <= sic <= 8099:
        return "Health Care"
    return "Unknown"


def build_sector_map(
    tickers: Iterable[str],
    provider_sectors: dict[str, str] | None = None,
    sic_codes: dict[str, int | str] | None = None,
    overrides: dict[str, str] | None = None,
    overrides_path: Path | None = None,
) -> dict[str, str]:
    """Build deterministic sector map: overrides -> ETF tags -> provider -> SIC fallback."""
    file_overrides: dict[str, str] = {}
    if overrides_path and overrides_path.exists():
        file_overrides = json.loads(overrides_path.read_text(encoding="utf-8"))

    p_sec = provider_sectors or {}
    sics = sic_codes or {}
    ov = overrides or {}
    out: dict[str, str] = {}

    for raw in tickers:
        tk = raw.strip().upper()
        if tk in ov:
            out[tk] = ov[tk]
        elif tk in file_overrides:
            out[tk] = file_overrides[tk]
        elif tk in ETF_ASSET_CLASSES:
            out[tk] = ETF_ASSET_CLASSES[tk]
        elif p_sec.get(tk) and p_sec[tk] != "Unknown":
            out[tk] = p_sec[tk]
        elif tk in sics:
            out[tk] = sic_to_gics_sector(sics[tk])
        else:
            out[tk] = "Unknown"
    return out


def validate_sector_coverage(
    tickers: Iterable[str],
    sector_map: dict[str, str],
    max_unknown_pct: float = 2.0,
) -> dict:
    """Fail loudly (ValueError) if > max_unknown_pct of universe resolves to 'Unknown'."""
    t_list = [t.strip().upper() for t in tickers]
    if not t_list:
        return {"total": 0, "unknown_count": 0, "unknown_pct": 0.0}
    unknowns = [t for t in t_list if sector_map.get(t, "Unknown") in ("", "Unknown", None)]
    pct = (len(unknowns) / len(t_list)) * 100.0
    if pct > max_unknown_pct:
        raise ValueError(
            f"Sector coverage check failed: {len(unknowns)}/{len(t_list)} ({pct:.2f}%) "
            f"tickers are Unknown (> {max_unknown_pct:.1f}% limit): {unknowns[:10]}"
        )
    return {"total": len(t_list), "unknown_count": len(unknowns), "unknown_pct": round(pct, 2)}
