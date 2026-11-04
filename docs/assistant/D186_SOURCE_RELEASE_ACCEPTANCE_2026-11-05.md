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

## D186 corrected exact-source acceptance — completed
- Removed only the leading UTF-8 BOM marker from 14 source/test/tool `.py` files, with no logic or threshold changes. Commit: **`8ebbab3c0dd7f58e71728379bb1885143326b47a`**.
- Exact Git source was transferred on HOME-PC by **local Git bundle**, cloned into clean Linux `/tmp/rd6018-d186-clean-repo`, and packaged by the existing `tools/node104_atomic_deploy.py stage` without bypassing archive or manifest validation.
- Stage directory: `/tmp/rd6018-d186-source-candidates/release-8ebbab3c0dd7f58e71728379bb1885143326b47a-lev9ogmw`.
- Verified source.tar SHA256: **`914c4986f32becc03fd6818e6055ccb0f1fe5f579fdd229c24a68df97fd91700`**.
- Verified RELEASE_MANIFEST.json SHA256: **`7b7623ddf8f868f1af068bcd79986e94b23ee14b1955c503e96011e72532592e`**; staged marker `STAGED_OK` created by штатный stage.
- Full Linux pytest **inside the unpacked source-only staged candidate**, isolated WSL venv using requirements.txt: **2980 PASSED, 10 SKIPPED, 5 WARNINGS, 1677 SUBTESTS PASSED, 0 FAILED, 0 ERROR** in 156.23 seconds, process exit **0**. Log `/tmp/rd6018-d186-complete-test.log`.
- Earlier `33a50e1` candidate remains **rejected** (15 architectural AST failures due to BOM) and has not been installed. Windows complete pytest could not collect 34 POSIX/Linux-specific tests (fcntl and tests namespace), so Linux exact candidate result is release-source evidence.
- **No node104 activation, SSH writes, systemd changes, DB migration, hardware Output/lease changes, or D061 OFF_PENDING state edits.** The release is source/test ACCEPTED, production deployment **HOLD** until fresh live physical OFF and deployment-owner/transaction preflight.

## Next production boundary
1. Refresh node104 read-only installed-source manifest, D090/D144/D145 owner and service run state, actual HANDS_OFF and current physical output. Existing incomplete D090 journal must be reconciled, not reset to obtain a pass.
2. Determine exact dependency-closed full-app install/swap path that preserves `/opt/services/rd6018-bot/state`, `.env`, venv, user recipe catalog, and prior compatible source image.
3. Run production acceptance during a safe maintenance window; no restart or physical actuation under live external charging. The user's D061 incident state must remain evidentiary, not manually forged to COMPLETED.
4. Once actually installed, verify source SHA, single Telegram poller, physical telemetry/lease and actual append-only journal continuity in read-only mode.

## Production node104 read-only refresh — 2026-11-04 16:58 UTC host clock
- Pinned-host SSH and the already-configured HA REST readbacks: `output_state_code_v2=0`, Output voltage **0.0 V**, Output current **0.0 A**, battery voltage approximately **12.91 V**, `protection_code=0`, `regulation_code=0`. HA record ages for electrical output and protection fields approximately 3–4 s; `safety_modbus_age` ~3.4 s. **One OFF readback is not a deployment/ownership authorization.**
- `rd6018-bot.service` active, MainPID 204216, NRestarts=0, ExecMainStartTimestamp 2026-11-04 03:04:30 UTC. Exact ExecStart `/opt/services/rd6018-bot/venv/bin/python /opt/services/rd6018-bot/app/bot.py`, WorkingDirectory `/opt/services/rd6018-bot/state`, service user `rd6018`.
- Persistent control-mode file is **`state/rd_control_mode_v2.json`**, mode `hands_off`, version 1 (earlier probe for `rd_control_mode.json` was the wrong filename). Persistent D061 observer remains `state=off_pending`, `last_status="fresh Delta + 2h hold complete; verified Output OFF pending"`, with no new command or state rewrite.
- D090 owner remains unresolved: `/opt/services/rd6018-bot/D090_TRANSACTION.json` shows `phase=STARTED`, `source_sha=930239c670899e14ccb09154d99baf77df90da10`; `.deploy_sha=58321a866dd68195bf8264d1d9ebe7c18a60748f`. Neither marker is the D186 candidate. Nested inventory was read only; there was no journal correction or fabricated COMMITTED state.
- Existing node104 app and state data are preserved. D186 is verified as an **offline candidate only** and no release was copied or activated on the host. Next action is a proper reconciliation of the existing lifecycle transaction and an actual deployment executor, not a forced swap while the D090 owner remains STARTED.
