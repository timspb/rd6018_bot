# RD6018 optional integrations

**Status: current inventory (2026-12-06).** Actual loader: [`runtime/optional_modules.py`](../runtime/optional_modules.py). The core charge/safety/execution system is not a plugin.

| Package | Loader policy | Purpose |
|---|---|---|
| [`ai/`](ai/README.md) | Default allowlist, UI-required; `RD6018_MODULE_AI` | Optional AI context, analytics and presentation, no physical command ownership |
| `service_assessment/` | Default allowlist, UI-required; `RD6018_MODULE_SERVICE_ASSESSMENT` | Operator service-assessment UI; core decision/safety stay mandatory |
| [`bw600/`](bw600/README.md) | Not default-registered; explicitly constructed protocol candidate in tests | Read-only source candidate only, not A1–A7 hardware acceptance |
| `rd6018-wake-connector/` | Separate observer service, **not** a ModuleManager entry | Research/history observation, not an actuator |

Run `python -m runtime.optional_modules status` to check local package/configuration availability; this does **not** probe physical hardware. Optional allowlisted components can be disabled at startup via `RD6018_MODULE_<UPPERCASE_NAME>=false`; a restart is required. No runtime hot unload or auto discovery.

Core RD6018/ESP telemetry, charge strategy, safety, lease, ownership, `ExecutionPort` and physical adapter are mandatory composition owners, not optional modules.

See [component/development map](../docs/architecture/CURRENT_COMPONENT_BOUNDARIES_20261206.md), [V3 module rules](../docs/V3_MODULAR_ARCHITECTURE.md), and [fail-safe](../docs/RD6018_FAILSAFE.md).
