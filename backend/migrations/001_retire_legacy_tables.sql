-- V2 Rebuild Migration: Archive legacy scan-and-score tables before dropping them.
-- Compatible with PostgreSQL (Railway) and SQLite (local).
-- Does NOT drop data silently: creates timestamped backup tables first.
--
-- Tables archived & retired:
--   - ai_picks
--   - scan_results
--   - shadow_evaluations
--
-- Run manually after taking a full pg_dump / SQLite file copy:
--   psql "$DATABASE_URL" -f backend/migrations/001_retire_legacy_tables.sql

BEGIN;

CREATE TABLE IF NOT EXISTS _archive_v1_ai_picks AS SELECT * FROM ai_picks;
CREATE TABLE IF NOT EXISTS _archive_v1_scan_results AS SELECT * FROM scan_results;
CREATE TABLE IF NOT EXISTS _archive_v1_shadow_evaluations AS SELECT * FROM shadow_evaluations;

DROP TABLE IF EXISTS ai_picks;
DROP TABLE IF EXISTS scan_results;
DROP TABLE IF EXISTS shadow_evaluations;

COMMIT;
