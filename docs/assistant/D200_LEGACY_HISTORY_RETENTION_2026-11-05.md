# D200 — disable destructive legacy retention (2026-11-05)

## Problem
Production D199 revealed that the old database.cleanup_old_records() still auto-deletes sensor_history and charge_log older than 30 days and charge_sessions beyond 100 sessions. This contradicts the durable unified charge-evidence requirement. The new charge_event_journal was append-only, but legacy measurement and operator tables silently lost older history during normal startup.

## Source correction
Kept the legacy callable cleanup_old_records for compatibility but made it a non-deleting maintenance entrypoint. It logs that charging history retention is unlimited, and executes no DELETE. This retains old sensor_history, charge_log, charge_sessions and the existing append-only charge_event_journal without a second database, migration or separate service.

Added a regression inserting a measurement/log over one year old and more than 100 sessions, then invoking cleanup_old_records and comparing counts and minimum timestamp. Existing unified journal and startup recovery regressions remain applicable.

## Scope and safety
D199 remains the active production release; D200 is source-only. The D200 change prevents future automated deletion when deployed, not a retroactive recovery of records already deleted. Historical backfill, if available, would require verified authoritative records and a separate audited import, never synthetic evidence. Root free space on the live node is approximately 404MB, so do not deploy D200 until a new candidate/backup fits D140 and physical OFF is freshly proven. Never purge SQLite or current rollback evidence to make room.

## Tests
Focused Linux tests for unified journal, startup recovery and D199 successor: 39 PASS and 6 subtests PASS. Full exact-source suite to be sealed on the precise committed SHA.
