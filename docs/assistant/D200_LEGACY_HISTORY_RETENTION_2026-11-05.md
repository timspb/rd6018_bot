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

## D200 exact-source full acceptance
- Exact committed source SHA: edc3ff84e0bdafcd3a6f9becd0bd9da7a33729db.
- Clean WSL clone from local feature Git bundle; existing tools/node104_atomic_deploy.py staged pristine source-only release at /tmp/rd6018-d200-stage/release-edc3ff84e0bdafcd3a6f9becd0bd9da7a33729db-6tht0w40.
- source.tar SHA256 0fd09eebcc023dec59a43422e688ad988cf40c627d17c2d0e3109c9b8550539c.
- RELEASE_MANIFEST.json SHA256 7a07f93b97fd2369a8c6b08c28790cc76f0bc6e00e87cb5ee4836d09f78dd663, STAGED_OK present.
- Full Linux pytest on a separate disposable test copy: **3021 PASS, 1680 subtests PASS, 10 SKIP, 5 warnings, 0 failure**, process exit code 0, 148.74 seconds. Log /tmp/rd6018-d200-full-test.log. The installation stage remains distinct from the test copy.
- This confirms exact source code only. There is NO D200 installation on node104. Existing D199 production source remains 2699cdac2dd4894d5432ed055f4bc879094b905f with the old 30-day legacy retention code. Future D200 deployment needs a new pinned successor profile, adequate free disk space, D138/D142, fresh independent OFF and D090-locked state-preserving transition.
- The preceding D199 production acceptance and 30-day historical deletion findings remain documented in D199_PRODUCTION_D197_CUTOVER_2026-11-05.md and this D200 runbook. No retrospective restoration of deleted records was claimed.
