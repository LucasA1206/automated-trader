"""
Centralized Configuration for the Automated Systematic Trader
=============================================================
Stores non-secret operational defaults (overridable via DB `settings` table).
Strategy signal parameters live in `PREREGISTRATION_V2.md` and `tiered_strategy.py`
so they cannot be tuned ad-hoc via UI settings.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "active_strategy": "T1_growth_defensive_v2",
    "trading_mode": "paper",
    "alert_cooldown_minutes": 60,
    # Drawdown breaker thresholds (pre-registered: 15% / 25% / 40%)
    "breaker_l1_dd_pct": 15.0,
    "breaker_l2_dd_pct": 25.0,
    "breaker_l3_dd_pct": 40.0,
    "breaker_cooloff_days": 21,
    # Weekly narrative report schedule
    "weekly_report_day": "sat",
    "weekly_report_hour": 9,
    "weekly_report_minute": 0,
    "weekly_report_min_bucket_trades": 10,
}


def get_system_config(db=None, overrides: Optional[dict] = None) -> dict:
    """Return merged system config (DEFAULT_CONFIG + DB settings + overrides)."""
    cfg = dict(DEFAULT_CONFIG)
    if db is not None:
        try:
            from models import Setting
            rows = db.query(Setting).all()
            for r in rows:
                if r.key in cfg:
                    default_val = cfg[r.key]
                    if isinstance(default_val, bool):
                        cfg[r.key] = str(r.value).lower() == "true"
                    elif isinstance(default_val, int):
                        cfg[r.key] = int(float(r.value))
                    elif isinstance(default_val, float):
                        cfg[r.key] = float(r.value)
                    else:
                        cfg[r.key] = str(r.value)
        except Exception as exc:
            logger.debug("[Config] Could not load DB settings: %s", exc)
    if overrides:
        cfg.update(overrides)
    return cfg
