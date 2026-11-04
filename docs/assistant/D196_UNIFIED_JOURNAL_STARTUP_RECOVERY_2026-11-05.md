# D196 - unified journal startup recovery coverage (2026-11-05)

## Observed live node104, pinned SSH read-only
- D194 COMMITTED, D191 source 4e7f65bd025f4857708cc2af7d4875655cd1c0b2 active; PID 209663, NRestarts 0; hands_off; D061 completed/Output verified OFF.
- Unified SQLite journal has 36 rows, all measurement / telemetry_sample / sensor_history. Legacy sensor_history 81574 and recovery_trace_points 7356 rows. Triggers preventing UPDATE and DELETE on charge_event_journal present.
- Disk free 427835392 bytes. Old staging trees and D194 backup retained untouched.
- Telemetry coverage is observed; completeness of command/receipt coverage is not established. Absence of command events alone cannot prove a lost action. But the D194 startup recovery result is known from the service and D061 state, while startup_recovery had no unified lifecycle writer.

## Code fix, source only
- runtime/startup_recovery.py appends best-effort lifecycle / startup_recovery / managed_startup_recovery_outcome into the existing database.record_operational_event for successful managed recovery and for blocked guard/manager cases.
- Payload contains only outcome=completed|blocked and owner=managed_startup|session_recovery_guard|managed_mix|managed_live|live_observer.
- Failed or unavailable journal writes do not change the recovery result or alter physical ownership; no new database, service, gate, replay action or synthetic historical evidence.
- Tests added for success, blocked owner not invoking later owners, and DB error preserving safe result. Linux focused test_startup_recovery, test_unified_charge_journal, test_d183_source_evidence and test_rd_live_adoption: 45 PASS, 6 subtests PASS.

## Deployment boundary
- Production still runs the earlier exact D191 source, not D196. No installation, service restart or physical action occurred.
- A new full exact Git source suite and separate existing owner-bound successor transaction are prerequisites for a future D196 deployment.
- Do not delete historical stage trees or D194 rollback, modify D061/D090, or forge retroactive journal events.
- Local GitHub credentials remain invalid from prior attempts; no remote publication asserted.

## D196 clean Linux archive test / D194 profile byte determinism
- First full Linux run from immutable Git source 794d5a2702a4a606dd67e86ea3e431df783b4360: 3004 PASSED, 1680 subtests PASS, 10 SKIP, 5 FAIL, 5 warnings. All five failures were pre-existing D194 pinned profile byte-sha checks. There were no D196 new-journal failures.
- Root cause: repository-wide Git text=auto normalizes checked-in D193 profile JSON CRLF to LF. The actual Windows profile uploaded under D194 had CRLF and SHA256 4d103125e79ad356c1a07ed4c18a9801cd6ed765d753dd868b09e064ee833201, which the frozen D194 controller correctly pins. Fresh Linux source checkout returned LF SHA256 ddfba4265fa98c328696f33a6fe552ddb95ab830edda342269a9d00a4aaf321f. This was a source portability error, not authority or service failure.
- Fix: specific .gitattributes line for docs/operations/evidence/D193_D166_TO_D191_PROFILE_DRAFT.json uses -text to preserve exact original CRLF bytes in Git. No general disabling of integrity checks or change to the installed D194 controller SHA.
- Verified indexed Git blob, Windows worktree and WSL copy are all exactly SHA256 4d103125e79ad356c1a07ed4c18a9801cd6ed765d753dd868b09e064ee833201; length 4392 bytes. Focused Linux D194/D190/startup/journal regressions: 41 PASSED, 6 subtests PASSED.
- A new full-source archive and full-suite run are necessary for the corrected Git commit. The earlier failed source-only D196 stage remains rejected.
