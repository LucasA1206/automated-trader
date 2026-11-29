---
id: T2
title: Unify scheduled and manual entry monitor seams
blocked_by: [T1]
status: pending
---

Consolidate shared entry-monitor logic in `backend/jobs.py` so `job_entry_monitor()` and `job_manual_entry_monitor()` share one execution path with no gate drift.
