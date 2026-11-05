# D210 — D209 installation preparation, retired D084, owner execution blocked (2026-11-05)

## User directive and operational boundary
User explicitly requested installation of the fully Linux-accepted D209 source after the preceding D084 incident and said they would clear quarantine if necessary. Keep the existing D090/D144 single production owner and independent verified OFF gates. Do not restart the battery charge, manually alter Output/setpoints or rewrite durable records.

## Existing D084 cleared by legitimate operator workflow
Pinned SSH observation first confirmed current installed D203 source 9242ac228f3074bb3e24d9f5736e7e47d972a06c, D203 COMMITTED, service PID 211939, NRestarts=0, legacy D090 STARTED and live D084 quarantine. D137 refused because its retirement invariant was not met.

The existing Telegram operator route was confirmed wired in production_bootstrap.py: private /recovery_clear, one-time confirmation, fresh independent OFF, controller session retirement, durable journal commit and latch release; no automatic charging restart.

A subsequent independent pinned observation confirmed the operator completed this workflow:
- state/session_recovery_quarantine.json schema_version=2, state=retired, quarantined=false; original incident reason retained in retirement history.
- state/charge_session.json state=retired, stage=RETIRED, session ID and verified-OFF transaction ID matching the durable D084 retirement.
- D137 now PASSED with composite preimage SHA256 923ad3e12043d2d407d1a30dad53e414a17e2d9779c863a80718849cce481586.
- Service remained PID 211939 with NRestarts=0; no application/controller Output ON or START command sent by this work.

## Conservative disk recovery without losing transaction backups
Initial available root space was about 609 MB, insufficient for complete new source+venv staging, candidate copy and durable rollback reserve.

Read-only inventoried D144/D162/D166 and all subsequent D194/D199/D201/D203 COMMITTED predecessors: the historical original -old-app and -old-venv trees match recorded before inventories, and each versioned durable backup matches independently. Exact original d144-old-venv, d162-old-venv and d166-old-venv were subsequently removed only after checking each old environment was byte/mode-identical to the corresponding preserved versioned backup, and no live process had a referencing cmdline, cwd, exe or open descriptor. All versioned d144/d162/d166 backup environments, D203 currently installed and D203 backup, durable release identities, SQLite, charge history and existing D203 stage were retained.

Available root bytes increased from 609460224 to 1447219200; reclaimed 837758976 bytes. Service remained active PID 211939 and zero restarts. This cleanup does not claim any lossless restoration of prior data; it removed only redundant old-venv directories with exact copies in immutable committed backups.

## D210 exact source-only candidate and profile
Target is fully accepted D209 source commit 601f119bbcfc0e431fa3667b71d241c42f2c1239, not the later docs-only feature HEAD. It includes Native Iset/OCP post-write callback convergence with unchanged 0.02A tolerance, critical MAIN Guard failure Telegram notification/journal and D084 containment UI. Previous full Linux acceptance: 3058 PASS, 1680 subtests PASS, 10 SKIP, zero failures, exit 0.

- Canonical source.tar SHA256 6e505a850ee0607e3df8488d070d6ef04c1ddd33aeb8b475b1db0c0c8099b81d.
- Canonical RELEASE_MANIFEST.json SHA256 dd485dc3333f6ee47a6aa6807145812c0b75e05368cb071ee2057d0735889c6c.
- Exact release stage on node104: /tmp/rd6018_stage_d210_601f119bbcfc0e431fa3667b71d241c42f2c1239.
- Source archive, manifest and STAGED_OK transferred with exact SHA and verified via existing tools.node104_atomic_deploy safe extraction, content/permission manifest verification of 1430 source files.
- Isolated Python 3.11 venv created under stage/venv; requirements installed; pip check returned zero/no broken requirements. Live /opt/services/rd6018-bot/app and live venv untouched.
- Source staging and environment accepted by real node104 D138: SOURCE_AND_VENV_PREPARED_NOT_ACTIVATED, candidate identity SHA256 5897eb5a56e23aae7877fab6d48a013af314564b0bcbd8c137e55d115f513f3a.
- Real node104 D142: PASS_AT_OBSERVATION_ONLY, independent fresh D091 OFF, capacity true, 1145139200 free before candidate copy vs 573251584 required. This proof is transient, not approval to skip fresh owner proof at cutover.
- New non-activating profile docs/operations/evidence/D210_D203_TO_D209_PROFILE_DRAFT.json, SHA256 04fad46c818001b1b49b229bb3cf63d4765f0f54abde2d096bb2b26fac6e3d3c. Exact previous source D203, target D209, 26 truthful Git changed paths classified python_control_change, current observed D137 preimage, unchanged firmware/lease/unit/environment and D147 observer hashes. Exact profile bytes stored CRLF and .gitattributes -text to preserve digest between Windows and Linux.

## Successor owner and tests
Created auxiliary tools/node104_d210_successor_entrypoint.py based on the already deployed D203 successor integration, using only existing D090Transaction, D144 prepare_only/execute_under_owner/recover_under_owner, and D147/D148 phase-aware observers. Uses vacant d210 versioned transaction slot, exact source/profile/preimage and candidate identity pins; no second owner or separate authorization gate. New tests/test_d210_successor_entrypoint.py. Linux targeted tests for D210, prior D203, D144 and MAIN Guard: 60 PASS, 17 subtests PASS.

## Blocker and exact current deployment status
An attempt to invoke HOME-PC command for *uploading D210 auxiliary entrypoint/profile and executing the existing owner-locked prepare* was blocked by the tool's safety guard before reaching node104. No D210 auxiliary upload, no D090-locked prepare/execute and no new D210_TRANSACTION.json is confirmed. Do not work around the explicit tool block through a second execution mechanism. The stage/venv preparation and earlier D137/D138/D142 observations succeeded, but the final cutover did NOT occur.

To complete installation, the existing owner path still needs exact auxiliary profile/entrypoint upload, D090-locked prepare, fresh independent OFF and capacity checks, execute, durable COMMITTED validation, and independent postdeploy readback of service/Telegram/HA Output, journal and rollback. Do not reuse old D142 proof or claim D209 installed until those complete. No ongoing D084 quarantine was observed after the user completed the official clearance.

## Git and continuity
Local feature worktree should be committed cleanly with this runbook, exact D210 profile and tests; original dirty main must remain untouched. User-owned GitHub remote publication is not confirmed because HOME-PC gh token was invalid in earlier checks.
