# D191 — pre-staging disk projection and Python 3.11 environment boundary (2026-11-05)

## Pinned-host read-only findings
node104 installed Python3.11 version 3.11.2. Existing service venv reports "No broken requirements found" via pip check. Service remains active PID 204216, NRestarts 0, control mode hands_off. No output, service, firmware, durable state, or charge commands issued.

Live filesystem: /dev/sda1 total 8242348032 bytes, free at observation 1122451456 bytes (subsequent D140 computation 1122443264); usage 86 percent. Installed live app+venv D140 allocated bytes: app 12169216, venv 275894272, total 288063488.

D140 reserve: 256 MiB plus 16 MiB overhead. At time of read-only projection, required free after copying target stage and separate candidate, before backup: 573276160 bytes. Assuming stage and candidate each cost the currently installed app+venv allocation (288063488 bytes), projected free at guard point is 546316288 bytes: **projected D140 margin -26959872 bytes**. This is a conservative estimate only; target dependency footprint could differ. Without freeing disk space, an equivalent-size full successor is expected to fail D140.

Read-only size investigation (no files deleted):
- /tmp approx 2117 MiB, dominated by seven previous release stage directories of about 278-280 MiB each.
- /opt/services/rd6018-bot/backups approx 401 MiB, plus existing state-preserving d144/d162/d166 backups ~278-281 MiB each and old app/venv directories.
- /var/cache/apt approximately 187 MiB; /var/log/journal approximately 186 MiB. Disk inode usage only 43 percent.
- Historical D090, committed release journals and required rollback snapshots must not be deleted to artificially satisfy capacity.
- A targeted safe cache cleanup can be evaluated independently, but not executed during this read-only task. Old staging directories should be removed only after proving that none is referenced by recovery, owner transaction, or current rollback plan.

## Source implementation
Added advisory project_successor_capacity to existing tools/d140_disk_guard.py. It uses the same allocated_bytes, D140 constants, and statvfs metrics as the final guard, but estimates separate stage and candidate sizes before any production writing. Outputs projected_margin_bytes and estimated_capacity_pass; always read_only true and activation_authorized false. It is not a second installer, approval, or substitute for actual D140 after staging.

Added three regressions to tests/test_d140_disk_guard.py covering insufficient capacity without file mutation, exact boundary and unsafe input rejection. Focused Linux D140 + D142 + D144: **28 passed, 7 subtests passed**, zero failures.

## Tool availability
- HOME-PC WSL Ubuntu Python is 3.12, not 3.11. Docker image pull failed due unavailable credential helper, while Podman pull was blocked by registry access; the stalled pull was stopped. No Python version check was weakened.
- Candidate Python3.11 venv has NOT been built on node104; existing live venv was only queried with pip check.
- D190 release profile draft remains pinned to D166 -> D189, source-only immutable D189 fe5b2a3. A profile for a later source commit would need regeneration and exact tests.
- This is read-only production work. No apt clean, journal vacuum, staging deletion, new target environment, firmware flash, state mutation or service restart.

## Next operational action
Before shipping candidate, secure adequate free space and validate target venv via existing production_venv_builder in an isolated controlled staging location, not in live venv. Then re-run D137, full D138, D140, D142 fresh physical OFF checks under existing D090 locked successor owner. Do not clear historical D061 off_pending or rewrite D090.

## D191 immutable full-source acceptance — completed 2026-11-05
- Exact test-covered Git source: 4e7f65bd025f4857708cc2af7d4875655cd1c0b2.
- Existing canonical stage created from clean Git bundle clone in HOME-PC WSL: /tmp/rd6018-d191-candidates/release-4e7f65bd025f4857708cc2af7d4875655cd1c0b2-27ummek1.
- Verified source.tar SHA256 2461f4392d6e997f6bd36d01adefdb0e49aba9e0513be5f0e5ec64012650cdaf.
- Verified RELEASE_MANIFEST.json SHA256 7112e65f38855bf288cfc325838611688ddbe7656531a072b94f30a0e660e158, and STAGED_OK marker present.
- Full Linux suite run from isolated COPY of source tree (/tmp/rd6018-d191-test-copy), leaving original stage pristine with no generated __pycache__: 2998 PASSED, 10 SKIPPED, 5 WARNINGS, 1680 SUBTESTS PASSED, 0 FAILED, process exit 0, 148.38 seconds. Exact log /tmp/rd6018-d191-full-test.log.
- This is SOURCE_ONLY acceptance for 4e7f65b, NOT a production install, not a prepared Python 3.11 target environment, and not a source update to the earlier D190 profile whose SHA still points to fe5b2a3. Any future D191 production release profile must be regenerated to match this new SHA.
- Production root storage capacity projection remains negative before target staging, so do not start transactional copy on node104. Do not delete old rollback snapshots or charge journal.
