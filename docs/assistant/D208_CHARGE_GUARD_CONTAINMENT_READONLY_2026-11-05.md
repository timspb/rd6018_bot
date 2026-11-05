# D208 — read-only charge observation: MAIN Guard containment (2026-11-05)

## Permission and source
User requested inspection of charge progress, telemetry, journals and events, with explicit prohibition on changing charge or setpoints. Used pinned node104 SSH identity and read-only SQLite/HA/systemd observations; no command to change Output, setpoints, control mode, safety lease, or quarantine. Did not restart any service.

## New verified incident
At approximately 2026-11-05 04:14 UTC (14:14 local time in the bot output), source D203 service PID 211939 attempted automated MAIN Guard Iset/OCP reduction after the current had tapered to approximately 0.25 A. The guard intended Iset 1.25 A and OCP 1.35 A (0.10 A headroom). Native readback reported Iset 1.25 A and OCP 1.38 A (error about +0.03 A against accepted tolerance 0.02 A). Application guard did bounded post-write polling, rejected confirmation with postflight_guard_ack_rejected:OCP_readback_mismatch and ordered verified Output OFF.

- System journal ~04:14:43 UTC: Output OFF command issued and accepted.
- ~04:14:44: Output OFF verification complete.
- ~04:14:45: MAIN Guard reduction not verified, exact OCP mismatch and diagnostic recorded.
- ~04:15 onward: D084 session recovery quarantine remains active; automatic restore and controller tick suppressed.
- Persistent state/ session_recovery_quarantine.json confirms quarantined=true, reason main_guard_current_ocp_transaction_unconfirmed:MainGuardExecutionFault:postflight_guard_ack_rejected:OCP_readback_mismatch. Durable mode remains pb_managed, but charging Output is OFF. Do not confuse mode with active charging.

## Independent physical readback and relaxation
After incident Home Assistant returned fresh output_state_code_v2 0, output voltage 0 V, current 0 A, battery voltage ~13.54 V, protection_code 0, regulation_code 0, safety_modbus_age ~2.83s. Fresh current limit readback 1.25 A; OCP readback subsequently 1.35000002 A (matching target). This later convergence does not retroactively prove the failed transaction safe or justify clearing D084. The cause of the transient 1.38 A readback remains unproven (e.g. callback timing/measurement discretization cannot be concluded without more evidence).

Repeated read-only sensor_history sampling showed 8 of latest 12 samples with current below 0.01 A. Latest at 2026-11-05T04:18:53Z: 13.51 V, 0 A, 24 C. Battery voltage relaxed from 14.83 V during charge to 13.59 then 13.54 then 13.51 V after verified OFF. No independent cell-temperature reading; reported temperature is existing external telemetry.

## Charge trend before stop
Session earlier reported Main Charge current dropping 1.86 A near 13:13 local to 0.27 A at ~13:48 local, then ~0.25 A before incident. Last 60-minute window before monitoring included constant charge voltage ~14.83 V with falling current and external temp 24 C. The reduction triggered automatic guard transaction, not a user or assistant setpoint write.

## Unified journal timeline and correlation
Read-only SQLite charge_event_journal:
- seq 1213: operation_intent_before_dispatch for execute_main_current_guard_reduction.
- seq 1214/1215: apply_current_with_ocp intent and receipt.
- seq 1216: request_verified_off receipt, returned_bool True.
- seq 1217: execute_main_current_guard_reduction receipt with failure reason MainGuardExecutionFault:postflight_guard_ack_rejected:OCP_readback_mismatch.
- seq 1220/1221: observed_session_closed and output_state_observed_change.
- seq 1222: set_current_readback_change.
- Subsequent controller ticks are in D084 quarantine and do not authorize charge continuation.
The journal reached seq 1246 at final read. The emergency OFF receipt can be a post-action safety receipt without ordinary preintent by design; do not classify it as an unpaired illegal command.

## Active service, disk and boundary
Service active, MainPID=211939 and NRestarts=0; mode pb_managed persisted. Root filesystem free ~609832960 bytes after D207 staged cleanup. No service restart, new release, Output action, setpoint adjustment, D084 clearance, SQLite mutation or rollback operation was performed by the assistant.

## Assessment and next step
The physical Output is OFF and is repeatedly independently corroborated. The program correctly retained safety containment on an unconfirmed OCP post-write readback. It is NOT proved that RD6018 was dangerously overcurrent: measured charge current was ~0.25 A, far below Iset. The error was a mismatch in *configured protection threshold* (1.38 vs 1.35 A), not an observed high output current. The later OCP reading at 1.35 A is important diagnostic evidence but cannot be substituted for a transactional fresh ACK.

Keep the D084 quarantine; never resume, clear or change output/setpoints without explicit user direction. Future focused code analysis may examine bounded callback convergence and readback quantization without weakening strict protection policy. Continue observing voltage relaxation/HA freshness and disk. User should inspect the damaged battery physically for unusual heat, swelling, leakage or gas in a safe manner; software cannot establish chemistry safety from telemetry alone.

No 30-minute automation was created by this turn.
