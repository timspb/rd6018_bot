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
