"""
universe_map.py — One asset-class slot maps to a US-listed ETF and ASX / UCITS equivalents.

Domain selection (pre-registered): trade US-listed ETFs while portfolio NLV < US$60k; at or above
it, prefer ASX-listed (AU-domiciled) / UCITS (Irish-domiciled) equivalents *if every slot in use is
verified tradable with market data via the IBKR API*. Hysteresis (revert below 90%) avoids
flip-flopping. A switch only takes effect on a rebalance, never mid-cycle.

No tax statements live here. Owner action: ask a cross-border tax adviser about US-situs / estate
tax and Australian treatment of derivatives.

NOTE: non-US tickers below are best-effort defaults and MUST pass `verify_tradability` against the
live account (contract lookup + market-data subscription) before use. Edit this map, not code.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

SWITCH_NLV_USD = 60_000.0
REVERT_NLV_USD = SWITCH_NLV_USD * 0.90


@dataclass(frozen=True)
class Instrument:
    symbol: str
    exchange: str  # IBKR exchange / routing
    currency: str  # AUD USD GBP EUR


US, ASX, UCITS = "US", "ASX", "UCITS"

# slot -> domain -> Instrument (None = no equivalent; slot falls back to T-bill)
UNIVERSE_MAP: dict[str, dict[str, Optional[Instrument]]] = {
    "EQ_US_LARGE": {US: Instrument("SPY", "SMART", "USD"), ASX: Instrument("IVV", "ASX", "AUD"), UCITS: Instrument("CSPX", "LSEETF", "USD")},
    "EQ_NASDAQ":   {US: Instrument("QQQ", "SMART", "USD"), ASX: Instrument("NDQ", "ASX", "AUD"), UCITS: Instrument("CNDX", "LSEETF", "USD")},
    "EQ_TECH":     {US: Instrument("XLK", "SMART", "USD"), ASX: Instrument("TECH", "ASX", "AUD"), UCITS: None},
    "EQ_INTL":     {US: Instrument("EFA", "SMART", "USD"), ASX: Instrument("IVE", "ASX", "AUD"), UCITS: Instrument("IMEU", "LSEETF", "EUR")},
    "EQ_EM":       {US: Instrument("EEM", "SMART", "USD"), ASX: Instrument("IEM", "ASX", "AUD"), UCITS: Instrument("EIMI", "LSEETF", "USD")},
    "LEV_NASDAQ":  {US: Instrument("QLD", "SMART", "USD"), ASX: None, UCITS: None},
    "GOLD":        {US: Instrument("GLD", "SMART", "USD"), ASX: Instrument("GOLD", "ASX", "AUD"), UCITS: Instrument("SGLN", "LSEETF", "GBP")},
    "BOND_INT":    {US: Instrument("IEF", "SMART", "USD"), ASX: Instrument("IGB", "ASX", "AUD"), UCITS: Instrument("IBTM", "LSEETF", "USD")},
    "TBILL":       {US: Instrument("BIL", "SMART", "USD"), ASX: Instrument("BILL", "ASX", "AUD"), UCITS: Instrument("IB01", "LSEETF", "USD")},
}

GROWTH_SLOTS = ["EQ_US_LARGE", "EQ_NASDAQ", "EQ_TECH", "EQ_INTL", "EQ_EM"]
LEVERAGED_SLOTS = ["LEV_NASDAQ"]
DEFENSIVE_SLOTS = ["GOLD", "BOND_INT"]
CASH_SLOT = "TBILL"


def resolve(domain: str, slots: Optional[list[str]] = None) -> dict[str, Instrument]:
    """slot -> Instrument for a domain; slots with no equivalent are omitted."""
    out = {}
    for slot in slots or UNIVERSE_MAP:
        inst = UNIVERSE_MAP[slot].get(domain)
        if inst is not None:
            out[slot] = inst
    return out


@dataclass(frozen=True)
class DomainDecision:
    domain: str
    changed: bool
    reason: str
    alert: bool = False


def choose_domain(
    nlv_usd: float,
    current_domain: str,
    is_rebalance_day: bool,
    non_us_domain: str = ASX,
    verify_tradability: Optional[Callable[[Instrument], bool]] = None,
) -> DomainDecision:
    """
    Decide the active domain. `verify_tradability(inst)` must be backed by the IBKR API (contract
    details + market data). If it is missing or any needed non-US slot fails, we stay on US and alert.
    """
    want_non_us = nlv_usd >= SWITCH_NLV_USD or (current_domain != US and nlv_usd >= REVERT_NLV_USD)
    desired = non_us_domain if want_non_us else US
    if desired == current_domain:
        return DomainDecision(current_domain, False, "no change")
    if not is_rebalance_day:
        return DomainDecision(current_domain, False, f"switch to {desired} deferred until rebalance")
    if desired != US:
        if verify_tradability is None:
            return DomainDecision(current_domain, False, "tradability not verified; staying", alert=True)
        bad = [i.symbol for s, i in resolve(desired).items()
               if s not in LEVERAGED_SLOTS and not verify_tradability(i)]
        if bad:
            return DomainDecision(current_domain, False, f"not tradable/no data on {desired}: {bad}", alert=True)
    return DomainDecision(desired, True, f"NLV {nlv_usd:,.0f} -> {desired}")
