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

## Final exact-source acceptance — D196 corrected source
- Git commit under test: 60b395df2938052aaa0f677d7646d6382f6acc67. Earlier 794d5a2 stage rejected for five pre-existing D194 profile digest failures, and intermediate 5814332 stage rejected because committed Git blob was still LF.
- Exact deployed historical D193 profile retained CRLF byte identity SHA256 4d103125e79ad356c1a07ed4c18a9801cd6ed765d753dd868b09e064ee833201, verified in a fresh Linux Git clone after explicit binary Git index renormalization and .gitattributes -text for that profile only. Existing strict D194 hash pin unchanged.
- Clean local user-owned Git bundle cloned to WSL /tmp/rd6018-d196-profilefixed-clean. Existing node104_atomic_deploy.py stage produced immutable HOME-PC candidate /tmp/rd6018-d196-final-stage/release-60b395df2938052aaa0f677d7646d6382f6acc67-32wxl7g_ with source.tar SHA256 e90c80a5732d702dc23ff07945398be9464a6b20669474df21bd1278e3ab244f, RELEASE_MANIFEST.json SHA256 fef95711b20d0e1e169279d08cde9bf45c57fa34578237696d5ce988eec3b5fc, and STAGED_OK present.
- Entire Linux pytest suite run from a disposable COPY of the stage tree, never the pristine install stage: 3009 PASS, 1680 subtests PASS, 10 SKIP, 5 WARNINGS, 0 FAIL/ERROR, exit code 0 in 147.54 seconds. Exact log: /tmp/rd6018-d196-final-full-test.log.
- This is SOURCE_ONLY ACCEPTED, not a Python 3.11 target-stage or node104 production deployment. D196 startup recovery journaling is not live until a separately accepted owner-bound successor release. D194 D191 remains the active production release.
- D196 code does not synthesize historical events or replay physical commands. Journal coverage must be checked during future observed operator action, without inducing charging solely to generate test data.
