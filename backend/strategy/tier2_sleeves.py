"""
tier2_sleeves.py — Tier 2 (NLV >= US$50k) runtime permission checks & sleeve specifications.

Sleeves:
  - Sleeve C-Premium (~20-25% capital as margin, NLV >= US$50k):
      Defined-risk put credit spreads on SPY/XSP/SPX, 30-45 DTE, ~15-20 delta,
      close at 50% max profit, cut at 2x credit received, never hold to expiry,
      1-2% equity risk/cycle, no entries when VIX < 15 or > 30, no 0DTE, no rolling losers.
      Orders placed as ib_insync BAG combo after whatIfOrder margin check.
  - Sleeve D-Trend (~15-20% capital, NLV >= US$100k):
      Donchian 50/100-day trend following across 8-12 micro futures (MES, MNQ, 2Y/10Y yields,
      M6E, M6J, MGC, MCL, MHG), volatility-targeted to ~10% annualised. Requires IBKR
      Commodities segment funding & futures trading permissions.

Runtime rule: verify permissions via IBKR API before enabling; if missing, skip sleeve & alert.
No tax advice is encoded here — owner must consult a cross-border tax adviser on SPX options /
futures estate-tax situs and Australian derivatives taxation.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from strategy.alerting import emit_alert
from strategy.tiers import TIER2_MIN_NLV, TIER_D_MIN_NLV

logger = logging.getLogger(__name__)

SLEEVE_C_SPEC = {
    "underlyings": ["SPY", "XSP", "SPX"],
    "dte_range": (30, 45),
    "short_delta_range": (0.15, 0.20),
    "take_profit_pct_of_credit": 0.50,
    "stop_loss_multiple_of_credit": 2.0,
    "max_risk_per_cycle_pct": 0.02,
    "vix_entry_range": (15.0, 30.0),
    "allow_0dte": False,
    "allow_roll_losers": False,
}

SLEEVE_D_SPEC = {
    "markets": ["MES", "MNQ", "2YY", "10Y", "M6E", "M6J", "MGC", "MCL", "MHG"],
    "donchian_entry_days": 50,
    "donchian_exit_days": 100,
    "target_vol_annualised": 0.10,
    "requires_commodities_segment": True,
}


@dataclass(frozen=True)
class Tier2Readiness:
    sleeve_c_ready: bool
    sleeve_d_ready: bool
    reasons: list[str]


def check_tier2_permissions(db, client, nlv_usd: float) -> Tier2Readiness:
    """
    Check runtime IBKR eligibility for Sleeve C (options) and Sleeve D (micro futures).
    Degrades gracefully (skips sleeve + alerts) whenever permissions or capital are missing.
    """
    reasons: list[str] = []
    if nlv_usd < TIER2_MIN_NLV:
        return Tier2Readiness(False, False, [f"NLV ${nlv_usd:,.0f} < Tier 2 threshold ${TIER2_MIN_NLV:,.0f}"])

    acct = client.get_account_summary() or {} if client is not None else {}
    # Margin / options eligibility check (conservative: requires positive BuyingPower > NetLiquidation)
    bp = float(acct.get("BuyingPower") or 0.0)
    has_margin = bp > nlv_usd * 1.1
    sleeve_c_ok = has_margin and bool(client and client.check_tradability("SPY", "SMART", "USD").get("ok"))
    if not sleeve_c_ok:
        reasons.append("Sleeve C skipped: margin/options permissions not verified via IBKR API")

    # Futures / Commodities segment check
    sleeve_d_ok = False
    if nlv_usd >= TIER_D_MIN_NLV:
        comm_cash = float(acct.get("CommoditiesCash") or 0.0)
        if comm_cash > 0:
            sleeve_d_ok = True
        else:
            reasons.append("Sleeve D skipped: IBKR Commodities segment unfunded or futures permission missing")
    else:
        reasons.append(f"Sleeve D requires NLV >= ${TIER_D_MIN_NLV:,.0f}")

    if reasons and db is not None:
        emit_alert(
            db,
            alert_key="tier2:permissions_missing",
            severity="info",
            category="system",
            title="Tier 2 sleeves degraded — permissions/funding check",
            message="; ".join(reasons),
            cooldown_minutes=1440,
        )
    return Tier2Readiness(sleeve_c_ok, sleeve_d_ok, reasons)
