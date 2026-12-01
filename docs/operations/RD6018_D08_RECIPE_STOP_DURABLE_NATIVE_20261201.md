# D08 — automatic recipe STOP now reaches existing Output owner + durable STOP/HALT

Date: 2026-12-01, source HEAD `0d7c35ea`.

## Production integration defect

`application.charge_session_tick.run_charge_session_tick` previously returned `{'turn_off':True, 'log_event':'RECIPE_STOP | DATA_INVALID/SAFETY_STOP'}` when the real step program found a missing or replayed Native R18 sample, stage fault, FINISH limit, or unqualified exposure. `runtime.production_runtime._apply_controller_output_actions` delegated to `execute_controller_action_batch`, which in the default path only called `ExecutionPort.request_verified_off()` and did **not persist the recipe STOP/HALT journal**. Only explicit operator AUTO STOP had a separate observer. After a step fault a software-only `_recipe_tick_fault` in RAM prevented immediate reruns but did not make the STOP/HALT a durable lifecycle event. Thus restart / budget revisions did not have a deterministic source STOP fence for automatic faults.

## Connected production path

`application.recipe_automatic_stop.stop_existing_recipe` is invoked from the **already existing** `application.controller_action_execution.execute_controller_action_batch` when the actual production stage owner returns a `RECIPE_STOP | ...` action. It forbids all simultaneous energizing or setpoint commands. It FIRST requests physical containment via the existing `ExecutionPort.request_verified_off_evidence()` (one R18 OFF, new Native post-command OFF proof), THEN atomically appends the existing exact recipe `STOP_REQUESTED` fsynced journal event via `request_durable_recipe_stop`. The latter invokes the existing reviewed-budget HALT path after the STOP fence when a budget is bound. It never credits a new exposure, erases pending UNKNOWN or authorizes a restart. No new transport, executor, timer or stage owner. Durable runner is re-read and identity/digest validated before STOP because an interrupted pending action may already have reached disk while the RAM binding lagged. STOP replay for same session/digest is idempotent. Positive journal event `RECIPE_STOP_DURABLE_OFF_CONFIRMED` only when fresh Native OFF and source-fsynced STOP are both proven. Missing OFF or journal persistence failure leaves the existing recovery quarantine latched; STOP_REQUESTED may still be durably preserved independently of physical clearance. Mixed STOP+SET/ON is contained by emergency OFF and quarantined; no new actuation is allowed. Generic non-recipe OFF, P11, MAIN and START unchanged.

## Acceptance

`tests/test_recipe_auto_stop_existing_owner.py` uses real `run_charge_session_tick` -> actual production action dispatcher -> real `ExecutionPort` -> VirtualESP Native callback/R18 FC06 OFF -> fsynced recipe runner/journal. Tests full successful STOP, missing Native callback with STOP still durable and quarantine, write-ahead pending state already persisted before the STOP and reloaded without replay, repeated STOP idempotence, and mixed ON/SET/STOP fail closed. No physical device commands. This is a genuine existing production call chain, not a pure helper with a test-only API.

## Remaining boundaries

This completes **automatic STOP journaling for step-recipe sessions**. It does NOT prove experimental Native DESULF RESERVE/SETTLE/RETIRE physical coverage; a reviewed numeric budget remains physically blocked. A budget HALT is recorded only when the already-established reviewed binding is present. Dynamic positive Native budget / DESULF stage owner and physical through-OFF bounds, MIX equalization, BW600/XH hardware and actual deployment remain incomplete. 900-second lease and single physical owner unchanged.
