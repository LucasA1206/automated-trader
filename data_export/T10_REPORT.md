# Live Database Export & T10 Reconciliation Report

## Status: BLOCKED / SKIPPED (Awaiting Read-Only `DATABASE_URL` or DB Export)

- **Production storage**: Per `DEPLOYMENT.md` and `docker-compose.yml`, the deployed backend stores live/paper records in Railway PostgreSQL (`DATABASE_URL`).
- **Local state**: `DATABASE_URL` is **unset** in this environment, and the local SQLite file `blitz_trader.db` contains **0 rows** in `trades`, `ai_picks`, `scan_results`, and `account_snapshots`.
- **Action needed from operator**: Provide a read-only `DATABASE_URL` (e.g., via environment variable) or a read-only CSV/pg_dump export of `trades`, `ai_picks`, `scan_results`, `system_logs`, `account_snapshots`, `derisk_events`, and `system_alerts` so `data_export/` and `T10_REPORT.md` can be generated.
