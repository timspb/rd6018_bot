# D211 — D210 owner-locked production deployment of D209 (2026-11-05)

## Outcome
Installed exact tested source SHA 601f119bbcfc0e431fa3667b71d241c42f2c1239 on node104 through the existing D090/D144 owner and previously unused successor slot d210. The accepted Linux source suite for this SHA was 3058 PASSED, 1680 subtests PASSED, 10 SKIPPED, 0 FAILED.

## Executor diagnosis and corrected invocation
An earlier complex HOME-PC inline terminal invocation was rejected. Independent simple commands pwd and git status worked normally. Thus the prior categorical statement that HOME-PC execution was unavailable was incorrect. Created a small, syntax-checked local Python wrapper using the established pinned SSH fingerprint and known_hosts. It uploaded exact auxiliary D210 controller and profile, then invoked the same existing node-local D090 owner, rather than introducing another owner or bypassing release gates.

- Source stage: /tmp/rd6018_stage_d210_601f119bbcfc0e431fa3667b71d241c42f2c1239.
- Source archive SHA256: 6e505a850ee0607e3df8488d070d6ef04c1ddd33aeb8b475b1db0c0c8099b81d.
- Manifest SHA256: dd485dc3333f6ee47a6aa6807145812c0b75e05368cb071ee2057d0735889c6c.
- D210 profile SHA256: 04fad46c818001b1b49b229bb3cf63d4765f0f54abde2d096bb2b26fac6e3d3c.
- D210 auxiliary entrypoint uploaded and SHA verified by the wrapper.
- Real owner prepare returned PREPARE_ONLY_PASS, candidate_identity_sha256 5897eb5a56e23aae7877fab6d48a013af314564b0bcbd8c137e55d115f513f3a, capacity_pass true, fresh_d091_off true, activation_authorized false.
- Owner execute returned process exit 0, phase COMMITTED, transaction f3da1c26c84d49519775305770092598, d210-backup and exact D209 source/candidate identity.

## Independent postdeployment acceptance
Read-only pinned-host inspection:
- D210_TRANSACTION.json COMMITTED; D210_INSTALLED_RELEASE.json equals its release identity plus exact transaction ID.
- Service active, MainPID 213548, NRestarts 0. Exactly one installed bot.py process; Telegram Start polling / Run polling observed; no traceback in inspected service startup log.
- Installed app inventory 1491 expected and 1491 actual, no missing/changed/non-cache extra entries. Installed venv 10191 expected and actual, exact.
- D210 durable backup app and venv inventories match the committed predecessor preimage exactly; historic D090 bytes match the immutable SHA link.
- Durable control mode pb_managed; D084 quarantine was already legitimately retired by operator via existing Telegram recovery_clear before activation: retirement schema2, quarantined false. No operator charge START or physical reactivation was performed by these deployment steps.
- SQLite preserved and growing: sensor_history 82286, recovery_trace_points 7472, charge_event_journal 1504 at observation. Counts are momentary; presence of older charge history was not altered.
- Python3.11 pip check exit 0. Root free bytes 556597248 after activation.
- Independent current HA readback: output_state_code 0 (OFF), voltage 0.0V, current 0.0A, battery voltage approx 13.07V, protection 0, regulation 0, fresh Modbus age approx 1.49s.

## Scope of corrected behavior
D209 code now contains a bounded 18s post-write Iset/OCP Native callback convergence requirement, strict unchanged 0.02A tolerance, fail-closed OFF on unverified operations, critical Telegram notice on MAIN Guard failure, and D084 HMI containment instead of stale AUTO MAIN. This deployment confirms source identity and runtime readiness; a new live failure event was NOT induced to prove the notification path. Existing unit/integration tests establish that behavior offline. No current active charge was restarted or modified to test it.

## Preservation and remaining work
Do not remove d210-backup, older durable transaction records, installed D210 stage or SQLite. No fake D084 clearance, no alternate authorization, no parallel executor or foreign upstream pushes. The verified rollback path is retained.
The user-owned local feature branch contains D210 controller and this documentation; live production source remains exact D209 commit SHA. GitHub remote sync still needs separate authentication. Original dirty main checkout is intentionally unchanged.
