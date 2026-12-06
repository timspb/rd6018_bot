# Root Python modules: bounded import audit

**Status: current source-backed inventory, 2026-12-07.** Baseline `a74512e8bb391f3c1a7da33e5a5ab0b09c8da845`. This is a navigation/maintenance audit, not a proposal for a second runtime or a change to an actuator.

## Findings

A Python AST inspection covered **1,640 tracked Python source files** and found **80 root-level Python modules**; all 1,640 files parsed. Direct static import counts (occurrences, not distinct callers) show the following existing dependency hubs:

| Root module | Source imports | Tests/tools imports |
|---|---:|---:|
| `pb_domain.py` | 89 | 157 |
| `rd6018_telemetry.py` | 67 | 17 |
| `battery_registry.py` | 64 | 82 |
| `signal_analyzer.py` | 17 | 27 |
| `recipe_engine.py` | 17 | 2 |
| `database.py` | 16 | 70 |
| `config.py` | 13 | 31 |
| `operator_hmi.py` | 12 | 27 |
| `operator_output_truth.py` | 10 | 5 |
| `bot.py` | 1 | 14 |

These are established module and external-call boundaries. A mass relocation would either break imports or introduce compatibility forwarding files that recreate the very sprawl being removed. Do not move them merely to get a visually empty root.

Seven root modules have **zero production source static import occurrences**: `ai_engine.py`, `ai_system_prompt.py`, `battery_fault_calibration.py`, `bench_capture.py`, `probe_characterization.py`, `recovery_trace_export.py`, and `ui_callback_acceptance_support.py`. This is **not evidence of dead code**: tests, external callers, direct command-line use, and dynamically imported names were not counted. In particular, AI root exports are explicitly documented compatibility surfaces, and recovery trace export is a possible CLI invocation.

## Actual ownership vs location

- `bot.py`, `production_bootstrap.py` and many `operator_*`/`physical_test_control_*` files are composition/installers, not dynamically loadable optional plugins.
- `runtime/optional_modules.py` actually registers only AI and Service Assessment by default; BW600 is a separate, unaccepted research candidate.
- `application/execution_port.py`, safety and physical connectors already have a single execution ownership chain.
- `esphome/` is the canonical ESP8266 firmware source, while the ESP8684 development source is in the local NIR workspace. These are not interchangeable build targets.

## Execution rule for future relocation

For each individual candidate: identify static, dynamic and command-line users; verify persisted type/module names, deployment launcher and tests; move implementation only into an existing semantic owner; update importers without adding duplicate engines or generic shims; run module-specific and full regression. If a move has no functional benefit, retain the established path. No root-module relocations were performed in this pass.

## Safely preserved unfinished work

Old local changes to `runtime/charge/analytics/research_conditions.py` plus `research_completed_visit.py` were an **unfinished prototype**, not a working feature. They were saved to local Git branch `archive/incomplete-d34-completed-visit-20261207`, commit `c19bab3d`, and separately backed up at `E:\CODEX\Archive\rd6018-local-wip-20261206`. The prototype has incomplete `_calculate()` call propagation; it was **not merged** into main. The primary local `E:\CODEX\rd6018_bot` working tree was then fast-forwarded to the actual GitHub main and is clean.

## UART source consistency

The user confirmed **921600 8N1** on both ESPs. The tracked ESP8266 `esphome/rd6018.yaml` setting was corrected from 115200 to 921600. Experimental ESP8684 sources include `rd6018-c2-nvs1-uart921600.yaml`; older local snapshots `rd6018-c2-nvs1.yaml` and `wifi-nvs1-tested.yaml` retain 115200 and must not be mistaken for the current 921600 variant. Do not modify those research snapshots or flash hardware as a side effect of this organization pass.
