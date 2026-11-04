# D189 — D138 stage compatibility (2026-11-05)

## Verified incompatibility and fix
- The canonical node104_atomic_deploy.py source stage produces manifest schema 3: files array, archive_sha256, source.tar and STAGED_OK.
- Existing D138 inspect_candidate previously required schema D138_STAGED_SOURCE_V1, files integer and manifest_entries, and thus rejected the canonical source stage even when it was correct.
- Updated the existing D138 preflight to accept both formats without inventing a second installer. Schema 3 checks node, service, source SHA, archive SHA256, manifest SHA256 marker binding, source file contents/modes/path safety, and complete file set.
- Existing D138 requirements for actual Python 3.11 venv, dependency verification, space, fresh live preimage and D142 independent physical OFF remain. D138 still does not authorize actuation.

## Real D188 stage check
- The old D188 stage tree was used for pytest, leaving bytecode/cache files; D138 correctly rejected the modified tree. Passing tests does not make that tree suitable for installation.
- Rebuilt a pristine stage from exact D188 commit 436d6a6c1816567f093d0da54f50d70f962fc1a1 at /tmp/rd6018-d189-pristine-source/release-436d6a6c1816567f093d0da54f50d70f962fc1a1-9imufo9f.
- Ran the new D138 logic against the genuine pristine stage with D137 preimage *mocked only for source-format isolation*. Result: source manifest/archive/tree validation passed; admission stopped at candidate Python environment incomplete (expected: no production Python 3.11 venv). NOT a live operational preflight.
- Future full suite must use a disposable extracted copy, never the immutable installation stage.

## Tests and state
- D138/D142/D144/D162/D145 focused Linux: 39 passed, 5 subtests passed, with added schema3 tampering and generated cache rejection tests.
- Earlier D188 full source suite 2989 passed and 1680 subtests applies only to its exact earlier SHA. D189 requires a newly packaged full-suite run.
- node104 untouched; existing D166, HANDS_OFF, D061 OFF_PENDING and historical D090 all preserved. User-owned remote Git remains unavailable for push due to invalid HOME-PC credentials.

## D189 exact-source release acceptance — closed on 2026-11-05
- Exact code/test/runbook commit: fe5b2a399c9d7ca4f45eb5eea21fdf9e1bc5de75.
- User-owned clean feature branch exported as local Git bundle and independently cloned in HOME-PC WSL. Existing node104_atomic_deploy.py stage created immutable source-only release at /tmp/rd6018-d189-candidates/release-fe5b2a399c9d7ca4f45eb5eea21fdf9e1bc5de75-zi4k9joa.
- Verified source.tar SHA256 461d82d155133f530038d9e1b1e071aeaa128324822b7e11d8b7aff858b1b2e4.
- Verified RELEASE_MANIFEST.json SHA256 58d0a3c1655abf51d760c1c3642ff17fcfc21572f92b13dad7740d30c5b2a0a8, with STAGED_OK present.
- Entire Linux pytest suite was run FROM a separate disposable copy /tmp/rd6018-d189-test-copy, **not** within the installation stage: 2992 PASS, 10 SKIPPED, 5 WARNINGS, 1680 subtests PASS, 0 FAIL/ERROR, exit code 0, 151.38 seconds. Log /tmp/rd6018-d189-full-test.log.
- Confirmed the installation stage still contains no generated __pycache__ directories after testing, unlike disposable test copy. Historical D188 test-modified stage is not a deployable candidate.
- This is source-only acceptance. D138 will still reject the unaugmented stage for missing a Python 3.11 target venv; no full D138/D142 physical preflight has been claimed. Before node104 activation, construct exact venv, verify current D166 preimage with fresh measurements and existing D090-locked successor owner.
- This runbook update is docs-only after the exact SHA; it does not change which source archive passed full tests. Original dirty main preserved and HOME-PC GitHub remote authentication is still invalid.
