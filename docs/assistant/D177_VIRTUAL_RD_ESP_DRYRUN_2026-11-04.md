# D177 — Hardware-inert virtual RD6018/ESPHome, first runnable slice (2026-11-04)

## Basis and constraints
- Built on D175 hybrid Delta trial branch (`5027ddf`), which descends from canonical `origin/main` e6a1fe0.
- Reuse the production recipe evaluator and `advance_in_existing_session`; the virtual execution port implements only the already-used `apply_intent`, `enable`, `disable`, and `execution_owner.get_all_live` contract.
- `runtime/charge/virtual_devices.py` imports no HA/ESPHome/Modbus libraries or credentials and cannot reach a physical unit.

## Implemented fixtures
- `VirtualClock`: deterministic, bounded time advances.
- `VirtualBattery`: deliberately synthetic open-circuit voltage/resistance and integrated charge. **Not a calibrated battery chemistry model or safe real charge cutoff criterion.**
- `VirtualRD6018`: in-memory setpoint readback, output state, current, voltage, power, protection code, events, OVP/OCP setpoint boundaries.
- `VirtualESPHome`: Native connection-loss injection, state heartbeat, canonical 900s lease and lease-expiry simulated Output OFF.
- `VirtualRecipePort`: a virtual adapter of the existing recipe engine, not a second production owner.

## Tested
- Existing production recipe engine full cycle `SET -> OFF -> WAIT -> SET -> terminal OFF` runs against virtual port and asserts exactly observed virtual actions.
- Virtual clock, basic battery integration, lease expiry, link failure, rejected over-limit setpoint; hardware actions never occur.
- Remaining work: complete ESPHome entity coverage, Native/HA timestamps and stale-source faults, injected lost ACK, Modbus timeout, thermal profile, calibrated replay from actual recorded telemetry, recipe UI Dry Run controls, event/graph report, and differential runs of D175 vs previous Delta.
- No deployment or live hardware commands. Keep PR D176 separate from D177 simulation work.

## Branch compatibility checkpoint
- Verified that current remote `origin/main` at e6a1fe0 lacks `tests/test_user_recipe_full_cycle.py` and the matching recipe adapter contract used by the D177 integration tests. A throwaway worktree based on that remote head could not collect the tests (`file or directory not found`). It was removed without modifying main.
- Therefore D177 remains committed on local `feature/dryrun-virtual-devices` at `91cfaa6`, preserving its working D175 + full-recipe ancestry. Do not represent D177 as merged, remotely published, or tested on remote main. Publish it only after reconciling the canonical recipe engine lineage.
- The branch is locally clean; `rd6018_bot` main has preexisting unrelated modifications and must not be reset or cleaned indiscriminately.

## D177 extension: fault injection and SQLite Replay (2026-11-05)
- Added `VirtualRD6018.next_ack_lost` and virtual-port receipts that distinguish a completed in-memory action from a lost acknowledgment. The recipe adapter therefore reports `verified=False` and `output_off=False` on a lost OFF ACK, even though the virtual RD output has become OFF. This must never be treated as automatically safe to replay a live command.
- Tested the existing `tools/replay_hybrid_delta_trial.py` against isolated synthetic SQLite `sensor_history` datasets. Sustained CC voltage decline yields a candidate with `eligible_to_stop=False`; invalid/null sensor input is counted and does not authorize an OFF or fabricate a candidate. Replay is explicitly mode-assumed since source `sensor_history` lacks an independent CC/CV register.
- Windows Python focused test run: `tests/test_virtual_devices_dryrun.py`, `tests/test_d177_historical_replay.py`, `tests/test_d175_hybrid_delta_trial.py`, `tests/test_user_recipe_full_cycle.py`, `tests/test_user_recipe_execution_adapter.py`: **21 PASS, 0 FAIL**.
- Scope remains synthetic/snapshot validation. Still missing calibrated electrochemical model, temperature sensor faults, full ESPHome entity parity, event trace export and UI; the simulator must not justify real high-voltage setpoints or auto-OFF.
- Source lineage intentionally remains local D175 -> D177 because GitHub `origin/main` lacks the canonical user-recipe execution modules. No production deployment, no GitHub push until branch reconciliation, and no modification to node104 or its output.

## D177 continuation — stale Native callbacks, thermal fault and timed trace
- `VirtualESPHome.callbacks_frozen` deliberately replays the last timestamped Native callback. `observed_state(max_age_s=20)` rejects it after the allowed freshness window; a reconnect/fresh heartbeat returns the new Output state. This models uncertainty and does not claim that 20 s is an authoritative production threshold.
- `VirtualRD6018.inject_temperature()` provides a synthetic trip at 45 °C, a test-only limit rather than a chemistry/firmware safety threshold. It sets simulated protection code 3, records the event, and turns virtual Output OFF. Subsequent virtual enable attempts fail while protection remains active.
- The canonical 900-second simulated ESP lease records `lease_armed`, `lease_expired`, and one `off`, preserving ordered virtual timestamps.
- `export_trace_json()` provides deterministic, schema-tagged (`synthetic=true`) read-only serialization of in-memory event evidence; there is no filesystem write or network call in the model.
- Regression suite: `test_virtual_devices_dryrun`, `test_d177_historical_replay`, `test_d175_hybrid_delta_trial`, `test_user_recipe_full_cycle`, `test_user_recipe_execution_adapter`: **25 PASS, 0 FAIL**. Replaying an old fresh-looking callback after 20 seconds raises TimeoutError; the simulator cannot silently equate that with a true current hardware status.
- Physical node104, its firmware and production output are untouched. Next priorities: independently parameterized temperature/Modbus faults, virtual HA freshness, full recipe time-series runner and side-by-side historical replay using recorded regulation-mode evidence. Do not infer CC/CV from the existing SQLite fields alone.

## D177 next slice — independent Modbus and HA telemetry
- Added in-memory `VirtualModbus`: independent polling/transport failure, cached register-18 output state, protection code, V/I and virtual timestamp; a disconnected source may retain its last cached sample but expires under an explicitly supplied freshness budget (20s default fixture).
- Added in-memory `VirtualHA`: REST-style cached snapshots and injected stale/disagreeing output-state code, compared with independent Native callback. HA/Native disagreement is surfaced as `False` and never becomes a physical action; stale HA raises TimeoutError.
- Tested disconnected Modbus with cached-but-aging register data, stale Modbus read rejection, fresh HA-versus-Native disagreement, and HA snapshot expiry. Telemetry failure alone does not turn virtual Output OFF or fabricate a protection trip.
- Composite D175/D177 + canonical recipe execution focus: **27 PASS, 0 FAIL**. No real HA requests, firmware changes, or production writes. Models are deliberately synthetic and are not faithful chemistry or safety-authority substitutes.
- Next: unify multi-source time-series into a scenario runner, inject command/ACK ambiguity at exact recipe steps, compare against recorded telemetry using source-proven regulation modes, then a report format suitable for the recipe constructor.

## D177 scenario runner — canonical recipe + injected faults (2026-11-05)
- Added `runtime/charge/scenario_dryrun.py`, a bounded in-process scenario runner using the **existing** `advance_in_existing_session`, `RecipeSession`, `SafetyContext`, durable runner store and virtual `ExecutionPort`; no second recipe evaluator or physical start owner.
- Drives a real immutable recipe through virtual clock/time-series; injects scheduled lost ACK, ESPHome Native disconnect/freeze, HA disconnect/freeze/incorrect OFF, Modbus disconnect, synthetic thermal trip and 900-second lease arm. Sources are checked before each recipe tick; disagreeing or absent telemetry stops further commands rather than assuming authority.
- Produces schema-versioned, deterministic JSON: recipe digest, terminal reason, pending action ID, measurements, timestamped device events and `physical_actuation=false`. A lost OFF ACK leaves pending action unresolved and blocks later enabling; the runner **never retries an uncertain pending physical command**.
- Tested full `SET -> OFF -> WAIT -> SET -> terminal OFF`, deterministic report serialization, lost OFF ACK containment, five fault scenarios and invalid schedule rejection. Suite `test_d177_scenario_dryrun` + virtual devices + D175 historical replay/Hybrid Delta + full-cycle recipe: **26 passed, 5 subtests passed**.
- This is an initial bounded scenario implementation, not yet full battery physics or a production simulator. Fault-at-tick model, read-only evidence and synthetic thresholds must be kept explicit. Production node104 remains untouched; branch ancestry/publication blocker is unchanged.
