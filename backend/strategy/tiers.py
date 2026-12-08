"""tiers.py — Capital tier selection from live net liquidation value (USD)."""

from __future__ import annotations

from dataclasses import dataclass

TIER2_MIN_NLV = 50_000.0
TIER_D_MIN_NLV = 100_000.0


@dataclass(frozen=True)
class TierPlan:
    tier: int
    sleeve_a: float
    sleeve_b: float
    sleeve_c_enabled: bool  # still needs verified IBKR options permission at runtime
    sleeve_d_enabled: bool  # still needs verified futures permission + Commodities funds


def select_tier(nlv_usd: float) -> TierPlan:
    if not (nlv_usd > 0):
        raise ValueError("net liquidation value must be positive")
    if nlv_usd < TIER2_MIN_NLV:
        return TierPlan(1, 0.75, 0.25, False, False)
    # Tier 2 weights are provisional until sleeves C/D are built and validated.
    return TierPlan(2, 0.75, 0.25, True, nlv_usd >= TIER_D_MIN_NLV)
