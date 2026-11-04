# D202 — preserve charging_history.log without destructive retention (2026-11-05)

## Production read-only basis
Verified D201 production COMMITTED, active source edc3ff84e0bdafcd3a6f9becd0bd9da7a33729db; service active PID 211236 with NRestarts 0, persistent hands_off. SQLite charge_event_journal increased to 269 records: 267 measurement telemetry_sample plus two genuine startup recovery lifecycle outcomes. Legacy sensor_history 81586 rows, recovery_trace_points 7356. Both append-only journal triggers present. Root free approximately 389464064 bytes. No hardware control, service restart, database mutation or release transition performed in this D202 observation.

## Finding
Despite D201 disabling legacy SQLite row deletion, charging_log.py had two further destructive retention paths:
- trim_log_older_than_days() rewrote charging_history.log after discarding events older than the default 30 days. Startup invokes this in runtime/production_lifecycle.py and production_runtime.py.
- rotate_if_needed() shifted log files by size and deleted archives beyond keep_archives (default 10). It also constructed a timestamp-only archive name, risking overwrite if multiple rotations occur in the same second.

This contradicts the durable full charge-history objective and is independent of the SQLite retention issue. A second database or unverified retroactive reconstruction is not warranted.

## Corrected existing source
- Kept trim_log_older_than_days API but turned it into a non-destructive compatibility operation. It returns zero and never rewrites historical files.
- Kept size-based rotate_if_needed and preservation of current-session context, but removed automatic deletion of prior archives. keep_archives remains a compatibility parameter, not a deletion instruction.
- Added collision handling for archive names in the same timestamp second, choosing a unique numbered name if an archive already exists.
- No change to physical charge control, manual stop/START, battery chemistry, firmware, safety lease, D090 owner or historical release identity.
- Preserved explicit user-requested deletion APIs as explicit actions; this task only disables automatic retention expiry.

## Acceptance and deployment boundary
New tests/test_charging_log.py tests that an old historical event survives a trim request and that two consecutive rotations preserve all old archives even if keep_archives=0.
Focused Linux charging-log, unified-journal, and D123 stage-history: **33 PASS, 6 subtests PASS**.
D202 is SOURCE ONLY; installed node104 D201 still has the prior log trim and archive deletion code until a new owner-bound release is performed. Source-only acceptance must be followed by complete exact-release suite from a clean Git archive. Node104 free space is too limited for an unreviewed full candidate+rollback; do not delete D201/D199 backups or charge data to create room.

## Follow-up
Protect charging_history.log and archive files on subsequent deployments, and compare new operational events with the canonical SQLite journal. Missing real events should be repaired at existing write boundaries, not fabricated retrospectively.
