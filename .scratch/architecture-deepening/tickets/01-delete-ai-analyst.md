---
id: T1
title: Migrate NasdaqTrader parser and delete ai_analyst.py
blocked_by: []
status: in_progress
---

Move `_parse_nasdaqtrader_file` and its suffix/name filters to `backend/strategy/universe_filter.py`, update `test_phase_alignment_and_calendar.py`, and remove `backend/ai_analyst.py`.
