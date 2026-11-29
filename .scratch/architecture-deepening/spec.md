# Architecture Deepening & Cleanup Spec

## Goal
Eliminate dead legacy code, duplicate entry-execution paths, and HTTP-coupled broker logic while preserving all trading invariants and passing all backend tests.

## Scope
1. **Migrate NasdaqTrader parser & delete `backend/ai_analyst.py`**:
   - Move `_SPECIAL_SUFFIX_CHARS`, `_NON_COMMON_NAME_RE`, and `_parse_nasdaqtrader_file()` into `backend/strategy/universe_filter.py`.
   - Update `backend/tests/test_phase_alignment_and_calendar.py` import.
   - Delete `backend/ai_analyst.py` (~1,493 lines of dead v1 scanner code).
2. **Unify Entry Monitor (`backend/jobs.py`)**:
   - Inspect `job_entry_monitor()` and `job_manual_entry_monitor()` and share a single helper/seam for candidate execution so scheduled and manual runs cannot drift.
3. **Decouple `api_server.py` broker liquidation helpers**:
   - Extract IBKR sell-all and single-stock liquidation logic from `api_server.py` into `backend/services/broker_actions.py` so route handlers only handle HTTP, auth, and validation.
