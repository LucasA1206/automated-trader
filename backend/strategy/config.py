"""
Centralized Configuration for Blitz Trader (Dual Paper Strategy Harness)
========================================================================
Paper account runs two independent $50,000 USD virtual strategies simultaneously:
  1. `trader_skill_weekly` (jakeschincariol/trader-skill weekly scan + restored exit monitor)
  2. `tauric_agents`       (TauricResearch/TradingAgents via TAURIC_API_KEY + credit guard)
Live account remains untouched.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

DEFAULT_CONFIG = {
    "trading_mode": "paper",
    "trader_enabled": "true",
    "paper_starting_equity_usd": 50_000.0,
    "alert_cooldown_minutes": 60,
    "weekly_report_day": "sat",
    "weekly_report_hour": 9,
    "weekly_report_minute": 0,
    "weekly_report_min_bucket_trades": 10,
}


def get_system_config(db=None, overrides: Optional[dict] = None) -> dict:
    cfg = dict(DEFAULT_CONFIG)
    if db is not None:
        try:
            from models import Setting
            for r in db.query(Setting).all():
                if r.key in cfg:
                    d = cfg[r.key]
                    if isinstance(d, bool):
                        cfg[r.key] = str(r.value).lower() == "true"
                    elif isinstance(d, int):
                        cfg[r.key] = int(float(r.value))
                    elif isinstance(d, float):
                        cfg[r.key] = float(r.value)
                    else:
                        cfg[r.key] = str(r.value)
        except Exception as exc:
            logger.debug("[Config] Could not load DB settings: %s", exc)
    if overrides:
        cfg.update(overrides)
    return cfg
