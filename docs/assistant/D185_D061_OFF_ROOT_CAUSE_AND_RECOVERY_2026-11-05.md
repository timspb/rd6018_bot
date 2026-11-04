# D185 — Mix OFF 2026-11-04: D061 evidence and OFF_PENDING reliability

## Read-only production evidence
- Checked node104 through the existing pinned-SSH helper; no output writes, service restarts, package installs, DB migrations, HA configuration changes or operator state edits.
- node104 `/opt/services/rd6018-bot/state/rd_live_mix_observer_v2.json`: Leoch_72Ah, `mode=delta_then_off`, `state=off_pending`, `last_status="fresh Delta + 2h hold complete; verified Output OFF pending"`; saved timestamp around **2026-11-04 12:45:18 UTC**, following the earlier Delta+2h authorization.
- Home Assistant **full** Recorder history showed output voltage/current becoming 0 at **2026-11-04 12:45:22.684 UTC**, followed by register-17 regulation_code to 0 at 12:45:23.311311 UTC and register-18 output_state_code_v2 to 0 at 12:45:23.311502 UTC. These are corroborating observed transitions, **not proof of a particular command sender or positive command receipt**.
- `rd6018-bot.service`: active, no restarts, MainPID 204216, ExecMainStartTimestamp 2026-11-04 03:04:30 UTC; therefore the same service instance remained running after the event. Its live `rd_live_adoption.py` has old `_finish_verified_off` and `_run` code: OFF call return value ignored, and outer exception handler ends task after an unexpected error during OFF_PENDING.
- `journalctl -u rd6018-bot.service` returned no entries for 12:40–12:52 UTC. `/opt/services/rd6018-bot/state/charging_history.log` last changed at 03:05 UTC, no D061 lifecycle entries; `/opt/services/rd6018-bot/logs` empty. SQLite `rd6018.db` contains legacy sensor_history and recovery_trace_points but no canonical command/receipt journal, and recovery_trace_points does not cover this event.
- **Conclusion**: D061 is the leading probable initiator, supported by the durable pending state and precise timing. However there is no surviving command dispatch/ACK record or process task exception for this event; the exact reason the task remained pending is **not established**. Candidate mechanisms: cancellation during await, unexpected exception terminating `_run`, or post-OFF persistence failure. These are not interchangeable facts.

## Source-only corrective work
- Integrated into canonical D184 feature ancestry the focused D176 principle: `_finish_verified_off` may mark COMPLETED only when `operator_output_off(...) is True`. False/None keep OFF_PENDING without completion notice.
- `_run` now retains its existing OFF-only retry loop after unexpected errors while OFF_PENDING; ordinary active observer failure remains FAILED. `asyncio.CancelledError` still propagates as required for shutdown, but when OFF_PENDING it durably records the cancellation before re-raising. It cannot resume external Mix or authorize physical Output ON.
- Added three targeted regressions: unconfirmed False must never complete/notify, transient failure must not strand OFF_PENDING task, cancellation persists OFF_PENDING with explicit reason and no physical action.
- Regression: **88 PASS, 7 subtests PASS**, including D061, `rd_control_mode`, verified OFF contract, unified event journal, full HA Recorder replay, production entrypoint, HANDS_OFF dashboard, runtime composition. No live deployment.

## Remaining proof and operational boundary
- Do not manually rewrite the node104 OFF_PENDING file or restart its service merely to make the status look complete. Reconciliation should be performed only through existing verified OFF owner with fresh authoritative readback during a reviewed maintenance operation; no synthetic state/receipt.
- D180-D184 unified journal with precommand intent/receipt correlation is source-only and not on node104; this explains why the 4 Nov historical command cannot be proved retrospectively.
- The precise HA clock and current source age do not prove device ACK delivery; supplement with actual native/Modbus command evidence when available.
- If deploying, stage a single clean candidate from owner-controlled Git, preserve current data and recipes, compare exact node104 installed source, run tests, and avoid interrupting a live charge. No deploy performed here.
