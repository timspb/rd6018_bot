# D209 - MAIN Guard OCP acknowledgement, Telegram alert and D084 panel (2026-11-05)

## Incident facts
On node104, previously running D203 source attempted automatic MAIN Guard Iset/OCP reduction while a damaged EFB battery was charging. It requested Iset=1.25A and OCP=1.35A. Independent ESP Native returned Iset=1.25A and OCP=1.38A, violating the unchanged 0.02A guard tolerance by reporting a 0.03A OCP disagreement. The previously acknowledged current ceiling was 1.28A: 1.38A matches the old OCP ceiling (1.28A + 0.1A), and the callback age at failure was ~5.8s while code allowed 5s post-write convergence. Later independent Native OCP reported 1.35A. These facts strongly suggest an out-of-order/delayed sensor callback, but do not conclusively establish it as the sole cause of the failed transaction.

The existing guard correctly ordered verified Output OFF and latched durable D084 quarantine, preventing automatic restart. Read-only HA evidence confirmed OFF/0V/0A, protected state and fresh Modbus. The persistent mode remains pb_managed but is NOT permission to charge while D084 is active. No manual charge action, setpoint mutation, D084 clearance, service restart or SQLite mutation was performed during this investigation.

## Two confirmed source/UI defects
1. production_runtime.py logged MAIN Guard reduction not verified as a warning, without calling the Telegram notification path. The human operator therefore received no critical stop message.
2. OperatorReadSource/OperatorSnapshotProvider prioritized the preserved controller.is_active / Main Charge stage instead of the existing SessionRecoveryGuard.quarantined flag. The photo dashboard therefore continued showing AUTO MAIN, CV and Imin with Pause/Stop controls despite verified OFF and blocked controller tick. Earlier D204 source-only Imin icon and START panel fixes are not yet in production either.

## Immediate Telegram notification
Sent exactly one incident notification from the already-configured bot to a valid authorized recipient, without printing credentials or chat IDs. Before sending, independently checked durable D084 and fresh HA Output OFF/0V/0A and protection code 0. Telegram send_message succeeded. Text identified OCP 1.38A versus target 1.35A and reported blocked automatic resumption. This was a Telegram-only operation; no charger commands were sent.

## Source-only D209 correction
- application/main_guard_transaction.py: bounded postwrite callback convergence is 18s rather than 5s. Strict 0.02A setpoint tolerance, maximum Native observation age 10s, protection-clear Output ON checks, proposal deadline and verified OFF-on-uncertainty are unchanged. The positive ACK now requires both independent Iset and OCP Native subscription_timestamp_monotonic values to strictly advance relative to the pre-write sample. Missing/unchanged callback provenance cannot authorize success even if readback values happen to match.
- runtime/production_runtime.py and new application/main_guard_alerts.py: failed physical MAIN Guard attempts now trigger one critical Telegram alert and append a best-effort allowlisted fault/main_guard/guard_containment entry into the existing unified event journal. No arbitrary error text or credentials in notification payload; journaling failures cannot change physical containment.
- application/operator_read_source.py plus application/operator_snapshot_provider.py: read the existing D084 latch without constructing a new owner. D084 overrides stale saved MAIN controller stage as FAULT/CONTAINMENT with blocked auto-resume, no START/PAUSE/RESUME capability and no misleading Imin completion indicator. Output OFF is explicitly stated only when Output and current evidence is fresh and consistent; otherwise the panel requests Output verification. Does not change physical safety gates.

## Tests and deployment boundary
Expanded Linux targeted MAIN Guard, D109 runtime, provider/panel/HMI and notification tests: 161 passed and 88 subtests passed. Negative tests cover matching values with stale callbacks (fail-closed OFF), delayed independent callback convergence inside the bounded window, true versus unverified OFF alarm text, no credential leakage, and D084 UI containment even if the old controller session claims it is active.

The running D203 remains unchanged. D137 preimage returned a blocker because the active D084 quarantine does not match the required retired-session/verified-OFF install preimage. Free space at observation was ~609755136 bytes and a future full stage+backup also needs fresh capacity proof. Do NOT fake a retired session, remove the D084 latch or weaken the D090/D144 acceptance chain to install a cosmetic/notification fix. A new exact source archive and full regression suite are required, followed by a future safety-authorized owner-bound release after this incident is resolved.

## Evidence and continuation
Historical D208 and D207 runbooks cover the exact serial and HA/SQLite observations. This change does not reconstruct old journal events, and does not restart the charge. Continue read-only review of Native callback provenance, register quantization and post-write timing. Keep the original dirty main checkout and all durable rollback snapshots intact. GitHub remote remains unsynchronized after the prior invalid HOME-PC credential.

## D209 complete exact-source Linux acceptance
- Exact code SHA: 601f119bbcfc0e431fa3667b71d241c42f2c1239.
- Clean source cloned from user-owned local Git bundle in WSL /tmp/rd6018-d209-clean-repo.
- Existing tools/node104_atomic_deploy.py source-only stage: /tmp/rd6018-d209-stage/release-601f119bbcfc0e431fa3667b71d241c42f2c1239-gm65f4m_.
- source.tar SHA256 6e505a850ee0607e3df8488d070d6ef04c1ddd33aeb8b475b1db0c0c8099b81d.
- RELEASE_MANIFEST.json SHA256 dd485dc3333f6ee47a6aa6807145812c0b75e05368cb071ee2057d0735889c6c. STAGED_OK present and zero generated __pycache__ in the pristine source stage.
- Full Linux suite on separate disposable tree copy: 3058 PASSED, 1680 subtests PASSED, 10 SKIPPED, 5 WARNINGS, 0 FAILED/ERROR, exit 0 in 152.37 seconds. Exact log /tmp/rd6018-d209-full-test.log.
- This is an exact source-only PASS, not a production D209 deployment. D084 still blocks D137 current-production preimage, which rejected retired-session/verified-OFF identity. The existing D203 service is not restarted or cleared. No charging hardware commands.
- Immediate Telegram incident message was separately and successfully sent from the existing bot after authenticating current D084 and fresh HA Output OFF/0V/0A, without rearming or changing the charger. Future D209 message path itself remains pending live deployment.
- To install safely, first resolve D084 through the normal explicit owner/recovery process and preserve full charge history and rollback; next require independent OFF/D137/D138/D140/D142 and the single D090-locked successor path. Do not rewrite the current D084 guard, disable fail-closed checks or manually make the D137 preimage pass.
