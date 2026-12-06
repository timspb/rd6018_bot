# RD6018: current component and development boundaries

**Status: current source-backed inventory, 2026-12-06.** Baseline main `55c3a704e5872d13541f5ab49586bc3ce51c06ec`. This is a navigation map, **not** a new execution authority or physical acceptance. Binding contracts remain [V3 architecture](../V3_MODULAR_ARCHITECTURE.md), [composition model](../RD6018_COMPOSITION_ROOT_MODEL.md), [fail-safe](../RD6018_FAILSAFE.md), and the [documentation index](../README.md).

## One production application

| Boundary | Code owner | Invariant |
|---|---|---|
| Startup/composition | `bot.py`: `ProductionComposition`, `runtime/production_runtime.py`, `production_bootstrap.py` | One production lifecycle; registration is explicit, not dynamic plugin discovery |
| Application/programs | `application/`, `runtime/charge/programs/`, `runtime/discharge/` | D18 workflow chooses original operations but does not become an independent actuator |
| Charging decisions/safety | `runtime/charge/`, `runtime/safety/` | Policies are separated from physical dispatch |
| Physical operations | `application/execution_port.py` → existing composed safety guard → `hass_api.py` and `runtime/physical/connectors/`, `runtime/physical/transports/` | Single execution authority; HA-ESP and ESP-direct are independent connectors, not silent fallback |
| Operator interface | `runtime/ui/`, `telegram/`, top-level operator installers | UI may not bypass action owner or physical OFF checks |
| Configuration | `config/`, typed readers, external environment | YAML proposal does not imply every runtime reader already uses it; secrets outside Git |
| Optional integrations | `runtime/optional_modules.py`, `integrations/` | Restart-scoped allowlist; see [integration catalog](../../integrations/README.md) |
| Firmware source | `esphome/` | Source/build differs from installed/accepted firmware |
| Development tests | `tests/`, `tools/` | Simulated PASS is not hardware acceptance |

**Root Python inventory:** 80 tracked `.py` files at repository root in this baseline. Includes established entrypoints and import surfaces (`bot.py`, `charge_controller.py`, `battery_registry.py`, `hass_api.py`, operator installers). This is a maintainability issue, not evidence of duplicate physical controllers. Do not mechanically relocate them: first audit import edges, persisted names, launchers, deployment and tests. The existing top-level imports are stable until explicitly migrated.

## Separate engineering and research responsibilities

| Area | Source/development location | What actually qualifies it |
|---|---|---|
| RD6018 BOT | This repository `main` | Code/CI followed by exact installed-source verification on node104 |
| RD/ESP firmware | `esphome/`; experimental local `E:\CODEX\Pb-Research\sources\RD6018_firmware` | Independent source, build, flash/OTA and real Native/Modbus evidence for each ESP variant |
| BW600-FX / XH protocol R&D | Local `E:\CODEX\Pb-Research`: `BW600_INTEGRATION_CONTRACT.md`, `BW600_ACCEPTANCE_HANDOFF.md`, `sources\BW600_firmware`, `tools\d19_*`, `tools\d20_*`, `tools\d22_*` | Research/firmware decoding and synthetic wire fixtures are not a production physical driver |
| BW600 candidate inside BOT | `integrations/bw600/module.py`, `runtime/discharge/bw600_candidate_*.py`, `application/bw600_*.py` | Read-only optional candidate is not in default module allowlist; A1–A7 OPEN |
| Paired XH/D18 | `runtime/discharge/cdc_interlock.py` and original shared execution-port callbacks | Virtual interlock does not prove actual switching/off-state |
| Scientific decision library | Local `E:\CODEX\Pb-Research` and curated GitHub branch `research/pb-acid-nir` | Experimental method, battery-specific decision and authorization are distinct; private cases and vendor firmware stay local |

No independently running BW600 charge/discharge engine exists in the BOT. Future physical integration must reuse the single shared original `ExecutionPort` and independently accepted A1–A7 method and telemetry. **Absence of BW600 must not block RD-only programs.**

## Optionality that actually exists

Default `runtime.optional_modules.OPTIONAL_MODULES` includes **only `ai` and `service_assessment`**. These can be disabled via `RD6018_MODULE_<NAME>=false` and normal restart. `python -m runtime.optional_modules status` reports Python package availability/configuration, **not** physical device readiness. BW600 is a manually composable, test-oriented protocol candidate, not an installed physical owner.

## Documentation status

- [Index](../README.md) identifies current authority.
- [Operational runbook](../V3_PROJECT_RUNBOOK.md) is chronological: earlier entries do not necessarily describe the installed release.
- [Integration catalog](../../integrations/README.md) distinguishes default, optional and candidate packages.
- [Phase-1 ownership inventory](../RD6018_OWNERSHIP_MANIFEST.md), [Phase-5.2 domain plan](../RD6018_DOMAIN_MODULE_MODEL.md), and [Phase-2 config plan](../RD6018_CONFIGURATION_CANONICAL_MODEL.md) are historical proposal/evidence documents, not current live owner maps.
- Dated `docs/acceptance/` and `docs/operations/` reports are evidence rather than hardware authorization.

## Known gaps (not silently declared complete)

1. Physical BW600/XH A1–A7 and measured comparable CAPACITY/C20 are not accepted.
2. **UART source aligned (2026-12-07):** user confirmed both ESP run at **921600 8N1**; canonical tracked ESP8266 `esphome/rd6018.yaml` was updated to 921600 (previous 115200). Local ESP8684 experimental YAML is developed separately in `E:\CODEX\Pb-Research\sources\RD6018_firmware`. This corrects the repository UART setting only; exact installed full firmware binary/configuration must still be verified independently. No device was flashed.
3. Root import surface remains large: [the source-backed audit of 80 root Python modules](ROOT_PYTHON_BOUNDARY_AUDIT_20261207.md) identifies actual import hubs and why mechanical moves would be unsafe. Move a particular owner only with dependency, CLI and test parity proof.
4. The chronological runbook, checkpoint and local NIR handoff contain historical statuses; use exact dates and current source rather than treating older instructions as today's order.
5. **Local checkout reconciled 2026-12-07:** the two unfinished analytical changes were archived in local Git branch `archive/incomplete-d34-completed-visit-20261207` at `c19bab3d` and backed up to `E:\CODEX\Archive\rd6018-local-wip-20261206`. Main was then fast-forwarded without reset, with a clean working tree. This archived code is incomplete, not part of current main.

**No physical deployment, firmware modification, output command or safety-policy change is part of this source-only architectural documentation.**
