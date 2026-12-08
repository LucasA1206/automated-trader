"""
scheduler.py — APScheduler configuration for the automated systematic trader.

Schedule (all times Eastern, Mon-Fri unless noted):
  09:35 ET  market_open_execution — execute pending exits, monthly rebalance / breaker trades, stops
  16:15 ET  eod_snapshot          — capture daily NetLiquidation snapshot
  16:25 ET  daily_reconciliation  — reconcile IBKR positions, open orders, stops, and cash
  Sat 09:00 weekly_report         — observational weekly narrative report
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
        job_market_open_execution,
        job_weekly_report,
    )
    from strategy.config import get_system_config

    scheduler = BackgroundScheduler(timezone=ET)
    cfg = get_system_config()

    scheduler.add_job(
        func=job_market_open_execution,
        trigger=CronTrigger(day_of_week="mon-fri", hour=9, minute=35, timezone=ET),
        id="market_open_execution",
        name="Market-Open Automated Execution (09:35 ET)",
        replace_existing=True,
        misfire_grace_time=600,
        max_instances=1,
    )

    scheduler.add_job(
        func=job_eod_snapshot,
        trigger=CronTrigger(day_of_week="mon-fri", hour=16, minute=15, timezone=ET),
        id="eod_snapshot",
        name="EOD NetLiq Snapshot (16:15 ET)",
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
