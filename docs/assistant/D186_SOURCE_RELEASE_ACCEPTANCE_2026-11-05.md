# D186 — D180–D185 clean source candidate verification (2026-11-05)

## Immutable candidate boundary
- Live node104 stayed read-only. No source install, service restart, hardware output, control-mode, D061 state or SQLite mutation.
- Candidate source originally staged at commit `33a50e119ee5f7db229a248d74eabe69012ae1de` from a clean **Linux clone** of the Windows Git worktree created with `git bundle`. The Windows-native `stage` failed `manifest mismatch: .gitattributes` because Windows Git was applying CRLF working-tree transforms. No manifest checks were weakened. Linux `stage` of exact immutable source was successful.
- Linux staged original source: `/tmp/rd6018-d185-source-candidates/release-33a50e119ee5f7db229a248d74eabe69012ae1de-_u9dyr78/`. `source.tar` SHA256 `e1eeaffab8d19af4ae6a19b5d37e868c10ad9c8ef0d04ec2e170b5dd95cf8149`; `RELEASE_MANIFEST.json` SHA256 `9cc3577ba7d4b24c0813bc8fd36c53b49ad79814a8f106e353e221602c334d91`. `STAGED_OK` produced by existing packager. This is **not** a production-ready candidate until full suite passes.
- Full Python/Linux suite run from unpacked source in independent WSL venv (`requirements.txt`, pytest installed there only): **2965 passed, 15 failed, 10 skipped, 1677 subtests passed**, 5 warnings in 148.52s. All 15 failures were source-text architectural AST scans rejecting unexpected UTF-8 BOM (`U+FEFF`) added in D177–D184 Python files. Source behavior tests passed; still NOT accepted.
- Source correction removes only BOM prefix from 14 Python files (5 runtime/charge, 7 tests, 2 tools) without changing Python logic. A new commit and exact-source candidate must be staged and independently retested; the earlier failed archive is retained for forensic comparison.

## Release policy
- Build and test exact clean Git commit, never dirty Windows worktree; use existing Linux source staging to preserve byte-exact hashes.
- No tests skipped artificially. No partial module deployment. Do not merge 180+ commits into main without review or overwrite unrelated dirty checkout files.
- Physical node104 activation remains HOLD until owner-confirmed OFF state, precise installed-source and D090/D145 lifecycle review, existing service owner, archived data/state and transaction path are verified. D061 historical OFF_PENDING must not be cleared by editing state directly.
