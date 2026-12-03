"""
scheduler.py — APScheduler configuration for the systematic trading strategy.

Schedule (all times Eastern, Mon-Fri only):
  09:35  monthly_rebalance — monthly S1 Core-6 rebalance (first open NYSE trading day/month)
  16:15  eod_snapshot      — capture daily NetLiquidation snapshot
  Sat 09:00 weekly_report  — generate weekly performance report
"""

import logging
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import pytz

logger = logging.getLogger(__name__)

ET = pytz.timezone("America/New_York")


def create_scheduler() -> BackgroundScheduler:
    """
    Creates and configures the APScheduler instance.
    All jobs run in Eastern Time (NYSE market hours).
    """
    from jobs import (
        job_eod_snapshot,
        job_weekly_report,
        job_monthly_rebalance_preview,
    )

    scheduler = BackgroundScheduler(timezone=ET)

    # 16:15 ET Mon-Fri — EOD NetLiquidation snapshot
    # Runs after market close (15 min after the 16:00 ET closing bell).
    scheduler.add_job(
        func=job_eod_snapshot,
        trigger=CronTrigger(
            day_of_week="mon-fri",
            hour=16,
            minute=15,
            timezone=ET,
        ),
        id="eod_snapshot",
        name="EOD NetLiq Snapshot (16:15 ET)",
        replace_existing=True,
        misfire_grace_time=300,
    )

    # Weekly Performance Report (default: Saturday 09:00 ET, configurable)
    from strategy.config import get_system_config
    cfg = get_system_config()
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

    # 09:35 ET Mon-Fri — Monthly Strategy Rebalance (runs once per month on first open NYSE trading day)
    scheduler.add_job(
        func=job_monthly_rebalance_preview,
        trigger=CronTrigger(
            day_of_week="mon-fri",
            hour=9,
            minute=35,
            timezone=ET,
        ),
        id="monthly_rebalance",
        name="Monthly Strategy Rebalance (09:35 ET)",
        replace_existing=True,
        misfire_grace_time=600,
        max_instances=1,
    )

    return scheduler


def get_next_job_times(scheduler: BackgroundScheduler) -> list[dict]:
    """Returns a list of scheduled jobs and their next run times."""
    result = []
    for job in scheduler.get_jobs():
        result.append({
            "id": job.id,
            "name": job.name,
            "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
        })
    return result
