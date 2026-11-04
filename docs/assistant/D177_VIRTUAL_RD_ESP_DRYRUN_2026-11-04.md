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
