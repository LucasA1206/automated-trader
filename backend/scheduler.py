"""
scheduler.py — APScheduler configuration for Dual-Strategy Paper Testing & Live Monitoring.

Schedule (Eastern Time):
  Mon 08:30 ET            trader_skill_weekly_scan — Strategy 1 weekly NASDAQ scan & paper orders
  Mon-Fri 09:00-15:55/5m  exit_monitor             — Strategy 1 restored exit monitor (4 caveats fixed)
  Mon,Thu 09:45 ET        tauric_agents_cycle      — Strategy 2 Tauric TradingAgents cycle (credit-guarded)
  Mon-Fri 16:15 ET        eod_snapshot             — Virtual $50k paper snapshots + live snapshot
  Mon-Fri 16:25 ET        daily_reconciliation     — Broker position/order/cash reconciliation
  Sat 09:00 ET            weekly_report            — Observational weekly narrative report
"""

import logging
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import pytz

logger = logging.getLogger(__name__)
ET = pytz.timezone("America/New_York")


def create_scheduler() -> BackgroundScheduler:
    from jobs import (
        job_daily_reconciliation,
        job_eod_snapshot,
        job_exit_monitor,
        job_tauric_agents_cycle,
        job_trader_skill_weekly_scan,
        job_weekly_report,
    )
    from strategy.config import get_system_config

    scheduler = BackgroundScheduler(timezone=ET)
    cfg = get_system_config()

    scheduler.add_job(
        func=job_trader_skill_weekly_scan,
        trigger=CronTrigger(day_of_week="mon", hour=8, minute=30, timezone=ET),
        id="trader_skill_weekly_scan",
        name="Strategy 1: Trader-Skill Weekly Pre-Open Scan (Mon 08:30 ET)",
        replace_existing=True,
        misfire_grace_time=1800,
        max_instances=1,
    )

    scheduler.add_job(
        func=job_exit_monitor,
        trigger=CronTrigger(day_of_week="mon-fri", hour="9-15", minute="*/5", timezone=ET),
        id="exit_monitor",
        name="Strategy 1: Exit Monitor (5m, 09:00-15:55 ET)",
        replace_existing=True,
        misfire_grace_time=120,
        max_instances=1,
    )

    scheduler.add_job(
        func=job_tauric_agents_cycle,
        trigger=CronTrigger(day_of_week="mon,thu", hour=9, minute=45, timezone=ET),
        id="tauric_agents_cycle",
        name="Strategy 2: Tauric TradingAgents Cycle (Mon/Thu 09:45 ET)",
        replace_existing=True,
        misfire_grace_time=1800,
        max_instances=1,
    )

    scheduler.add_job(
        func=job_eod_snapshot,
        trigger=CronTrigger(day_of_week="mon-fri", hour=16, minute=15, timezone=ET),
        id="eod_snapshot",
        name="EOD Virtual Paper & Live Snapshots (16:15 ET)",
        replace_existing=True,
        misfire_grace_time=300,
        max_instances=1,
    )

    scheduler.add_job(
        func=job_daily_reconciliation,
        trigger=CronTrigger(day_of_week="mon-fri", hour=16, minute=25, timezone=ET),
        id="daily_reconciliation",
        name="Daily Broker Reconciliation (16:25 ET)",
        replace_existing=True,
        misfire_grace_time=600,
        max_instances=1,
    )

    scheduler.add_job(
        func=job_weekly_report,
        trigger=CronTrigger(
            day_of_week=str(cfg.get("weekly_report_day", "sat")),
            hour=int(cfg.get("weekly_report_hour", 9)),
            minute=int(cfg.get("weekly_report_minute", 0)),
            timezone=ET,
        ),
        id="weekly_report",
        name="Weekly Performance Report",
        replace_existing=True,
        misfire_grace_time=3600,
        max_instances=1,
    )

    return scheduler


def get_next_job_times(scheduler: BackgroundScheduler) -> list[dict]:
    return [
        {
            "id": job.id,
            "name": job.name,
            "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
        }
        for job in scheduler.get_jobs()
    ]
