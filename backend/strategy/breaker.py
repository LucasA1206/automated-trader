"""
breaker.py — Equity-curve drawdown breaker (monotonic ladder, automatic de-escalation).

Levels (thresholds pre-registered in PREREGISTRATION_V2.md):
  0 Normal           growth 1.0x, leverage allowed
  1 Caution (>=15%)  growth 0.5x, leverage off
  2 Defensive (>=25%) growth 0.0x (defensive / T-bill only)
  3 Halt (>=40%)     flatten and halt; never auto-resumes

Two peaks are tracked:
  * hard_peak     all-time equity high, used only for the Level 3 halt (the owner's 40% limit)
  * rebased_peak  reset to current equity on each de-escalation, used for Levels 1-2,
                  so the ladder can re-risk after a cool-off instead of staying stuck
                  until equity recovers to the old high.

De-escalation (levels 1-2 only): one level at a time, after `cooloff_days` trading days at the
current level AND the trend re-confirmation flag is true. Level 3 requires owner review.
Pure logic: no I/O, so it is identical in backtest and live. Persist `to_dict()` in the DB.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Optional

L1_DD = 0.15
L2_DD = 0.25
L3_DD = 0.40
COOLOFF_DAYS = 21


@dataclass(frozen=True)
class BreakerModifiers:
    level: int
    growth_multiplier: float
    leverage_allowed: bool
    flatten: bool
    halted: bool


_MODS = {
    0: BreakerModifiers(0, 1.0, True, False, False),
    1: BreakerModifiers(1, 0.5, False, False, False),
    2: BreakerModifiers(2, 0.0, False, False, False),
    3: BreakerModifiers(3, 0.0, False, True, True),
}


def modifiers_for(level: int) -> BreakerModifiers:
    return _MODS[max(0, min(3, int(level)))]


class DrawdownBreaker:
    def __init__(
        self,
        l1: float = L1_DD,
        l2: float = L2_DD,
        l3: float = L3_DD,
        cooloff_days: int = COOLOFF_DAYS,
        state: Optional[dict] = None,
    ):
        if not (0 < l1 < l2 < l3 < 1):
            raise ValueError("thresholds must satisfy 0 < l1 < l2 < l3 < 1")
        self.l1, self.l2, self.l3, self.cooloff_days = l1, l2, l3, cooloff_days
        s = state or {}
        self.level: int = int(s.get("level", 0))
        self.hard_peak: float = float(s.get("hard_peak", 0.0))
        self.rebased_peak: float = float(s.get("rebased_peak", 0.0))
        self.days_at_level: int = int(s.get("days_at_level", 0))
        self.events: list[dict] = list(s.get("events", []))

    def to_dict(self) -> dict:
        return {
            "level": self.level,
            "hard_peak": self.hard_peak,
            "rebased_peak": self.rebased_peak,
            "days_at_level": self.days_at_level,
            "events": self.events[-50:],
        }

    def _log(self, as_of, frm: int, to: int, kind: str, dd_hard: float, dd_rebased: float) -> None:
        self.events.append(
            {"as_of": str(as_of), "from": frm, "to": to, "kind": kind,
             "dd_hard": round(dd_hard, 4), "dd_rebased": round(dd_rebased, 4)}
        )

    def update(self, as_of, equity: float, trend_ok: bool) -> BreakerModifiers:
        """Advance one trading day. Call at most once per day. Returns active modifiers."""
        if not (equity > 0):
            return modifiers_for(self.level)  # bad input never changes protection state
        self.hard_peak = max(self.hard_peak, equity)
        self.rebased_peak = max(self.rebased_peak, equity)
        dd_hard = 1.0 - equity / self.hard_peak
        dd_reb = 1.0 - equity / self.rebased_peak

        if self.level == 3:
            return modifiers_for(3)

        # Escalation: monotonic, may skip levels.
        target = self.level
        if dd_hard >= self.l3:
            target = 3
        elif dd_reb >= self.l2:
            target = max(target, 2)
        elif dd_reb >= self.l1:
            target = max(target, 1)
        if target > self.level:
            self._log(as_of, self.level, target, "escalate", dd_hard, dd_reb)
            self.level, self.days_at_level = target, 0
            return modifiers_for(self.level)

        # De-escalation: automatic, one level, after cool-off and trend re-confirmation.
        self.days_at_level += 1
        if self.level in (1, 2) and self.days_at_level >= self.cooloff_days and trend_ok:
            self._log(as_of, self.level, self.level - 1, "deescalate", dd_hard, dd_reb)
            self.level -= 1
            self.days_at_level = 0
            self.rebased_peak = equity
        return modifiers_for(self.level)

    def resume_after_owner_review(self, as_of, equity: float) -> None:
        """Explicit owner action only (Level 3 halt). Not part of normal trading."""
        self._log(as_of, self.level, 0, "owner_resume", 0.0, 0.0)
        self.level, self.days_at_level = 0, 0
        self.hard_peak = self.rebased_peak = float(equity)
