# BW600 optional candidate: research-only, not physically accepted

**Status: protocol candidate / source-only (2026-12-06).**

[`module.py`](module.py) installs a read-only `BW600CandidateReader` with externally supplied candidate transport/device identity. It has **no real USB/Wi-Fi driver, I/O polling loop, hardware Output method, independent OFF proof or safety-accepted actuator**. It is intentionally excluded from default `OPTIONAL_MODULES`.

The BOT's paired software operations in `application/bw600_existing_discharge_tick.py` and `application/bw600_guarded_operation.py` delegate to the original shared `ExecutionPort` and qualified original D18 owner. Virtual BW600/XH tests only prove software contracts, not actual device safety or physical switching.

Authoritative local R&D: `E:\CODEX\Pb-Research\BW600_INTEGRATION_CONTRACT.md`, `BW600_ACCEPTANCE_HANDOFF.md`, `sources\BW600_firmware`. See [delivery plan](../../docs/operations/RD6018_BW600_DELIVERY_SPRINTS_20261201.md) for prior scope; its dated progress sections are not live hardware proof.

BW600 physical A1–A7, live XH contact state and accepted method limits must be independently qualified before enabling a real original paired owner. The missing BW600 does not prevent RD-only programs.
