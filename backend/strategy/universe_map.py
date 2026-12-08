"""
universe_map.py — Configurable 7-slot asset-class universe map for S06_gem_plus_gold.

Domain selection (pre-registered):
  - Trade US-listed ETFs while US-situs NLV < US$60,000.
  - At or above US$60,000, switch to ASX-listed (Australian-domiciled) or Irish-domiciled UCITS
    equivalents *only on a rebalance day* and *only if every slot is verified tradable with market
    data via the IBKR API*.
  - ±10% hysteresis (revert below US$54,000) prevents flip-flopping near the threshold.

No tax claims live here. Owner action: consult a cross-border tax adviser on US estate-tax situs
and Australian tax treatment.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

SWITCH_NLV_USD = 60_000.0
REVERT_NLV_USD = SWITCH_NLV_USD * 0.90  # ±10% hysteresis


@dataclass(frozen=True)
class Instrument:
    symbol: str
    exchange: str  # IBKR exchange / routing
    currency: str  # AUD USD GBP EUR


US, ASX, UCITS = "US", "ASX", "UCITS"

# 7 canonical slots for S06_gem_plus_gold (5 Risk-On + 2 Safe-Haven)
UNIVERSE_MAP: dict[str, dict[str, Optional[Instrument]]] = {
    "EQ_US_LARGE":  {US: Instrument("SPY", "SMART", "USD"), ASX: Instrument("IVV", "ASX", "AUD"),  UCITS: Instrument("CSPX", "LSEETF", "USD")},
    "EQ_US_GROWTH": {US: Instrument("QQQ", "SMART", "USD"), ASX: Instrument("NDQ", "ASX", "AUD"),  UCITS: Instrument("CNDX", "LSEETF", "USD")},
    "EQ_INTL_DEV":  {US: Instrument("EFA", "SMART", "USD"), ASX: Instrument("IVE", "ASX", "AUD"),  UCITS: Instrument("IMEU", "LSEETF", "EUR")},
    "EQ_EM":        {US: Instrument("EEM", "SMART", "USD"), ASX: Instrument("IEM", "ASX", "AUD"),  UCITS: Instrument("EIMI", "LSEETF", "USD")},
    "GOLD":         {US: Instrument("GLD", "SMART", "USD"), ASX: Instrument("GOLD", "ASX", "AUD"), UCITS: Instrument("SGLN", "LSEETF", "GBP")},
    "BOND_INT":     {US: Instrument("IEF", "SMART", "USD"), ASX: Instrument("IGB", "ASX", "AUD"),  UCITS: Instrument("IBTM", "LSEETF", "USD")},
    "CASH":         {US: Instrument("BIL", "SMART", "USD"), ASX: Instrument("BILL", "ASX", "AUD"), UCITS: Instrument("IB01", "LSEETF", "USD")},
}

RISK_ON_SLOTS = ["EQ_US_LARGE", "EQ_US_GROWTH", "EQ_INTL_DEV", "EQ_EM", "GOLD"]
BOND_SLOT = "BOND_INT"
CASH_SLOT = "CASH"
ALL_SLOTS = RISK_ON_SLOTS + [BOND_SLOT, CASH_SLOT]


def resolve(domain: str, slots: Optional[list[str]] = None) -> dict[str, Instrument]:
    """Return slot -> Instrument for `domain`; omits slots without a configured equivalent."""
    out = {}
    for slot in slots or ALL_SLOTS:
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
    Decide the active universe domain. `verify_tradability(inst)` must be backed by the IBKR API
    (contract lookup + market-data check). If missing or any slot fails, stay on US and alert.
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
        resolved = resolve(desired)
        if len(resolved) < len(ALL_SLOTS):
            missing = [s for s in ALL_SLOTS if s not in resolved]
            return DomainDecision(current_domain, False, f"missing {desired} equivalents for {missing}", alert=True)
        bad = [i.symbol for i in resolved.values() if not verify_tradability(i)]
        if bad:
            return DomainDecision(current_domain, False, f"not tradable/no data on {desired}: {bad}", alert=True)
    return DomainDecision(desired, True, f"NLV {nlv_usd:,.0f} -> {desired}")
