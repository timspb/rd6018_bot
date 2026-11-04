# D184 — Bounded Home Assistant Recorder import/replay (2026-11-05)

## Implementation
- `runtime/charge/ha_recorder_replay.py` consumes locally exported, numeric HA Recorder `[timestamp,state]` sequences. No HA network, credentials, hardware actuator or controller authority. Explicit required entities: register-17 `regulation_code`, register-18 `output_state_code_v2`, battery voltage, current and external temperature.
- Enforces timezone-aware ordered timestamps, bounded 7-day window, bounded record counts and configurable per-source age budgets. Unknown/unavailable state introduces an invalid marker and cannot silently carry a preceding reading across it. CC/CV derives **only** from saved regulation_code, never from inferred voltage/current shape.
- Two intentionally different modes: **strict** retains points whose last Recorder state change falls inside an explicit age budget (default 20 seconds); it does NOT run the Delta comparison on such sparse retained points, because skipping gaps does not preserve continuity. **Exploratory** carries forward last-known states, returns a per-field age/provenance/admissibility flag and runs D175-vs-legacy comparison clearly marked experimental. Either mode sets physical_actuation=false.
- Added `tools/replay_ha_recorder_json.py` CLI for an already-exported local JSON file; emits bounded summary without logging raw historical series or any credential.

## Real HA Recorder evidence: 4 Nov 2026
- Previously extracted local-only evidence: `E:\CODEX\rd6018_replay_evidence\ha_recorder_20261104_1015_1246.json`; **not committed**. Test window 2026-11-04 10:15:00–12:46:00 UTC, 30-second grid, uses 5 relevant source histories.
- Strict 20-second freshness: **1 accepted candidate sample**; comparison deliberately NULL/not established. Across all grid points, age-limited rejection counts by source: regulation_code 301; output_state_code_v2 301; temperature 279; current 179; battery voltage 110. Each entity's first sample at window start is HA history's interval baseline, **not proof of an ESP/Modbus heartbeat at that instant**; therefore even the nominally accepted first point is not independent physical freshness proof.
- Exploratory: 301 carried-forward samples; legacy first evidence at 10:43 UTC and D175 first experimental candidate at 11:45 UTC (62-minute difference), exactly reproducing the earlier exploratory reconstruction. Only 1/301 points passes age-budget screen; none of these findings proves that a cutoff was correct or that the 2-hour hold was physically verified.
- Maximum per-field time since latest HA state change in this replay: battery voltage 230.6s, current 455.3s, temperature 1529.4s, regulation_code and Output state 9000s. Recorder's lack of state changes does not necessarily indicate a stale physical register; it indicates the recorder export **cannot attest fresh source timestamps**.
- The physical Output went OFF 12:45:22–12:45:23 UTC, but HA Recorder alone cannot identify which software owner issued OFF.

## Validation and next steps
- Initial importer tests: 4 PASS. Additional D183/D180 source evidence and port regression will be run before sealing. No node104/HA modifications or deployment.
- Next: inspect whether HA Recorder retains `last_reported` in history attributes or another timestamped source (not just `last_changed`); otherwise join Recorder history with the bot's independent timestamps only where strictly proven. Provide visual U/I/T graph with stale spans shaded, then investigate D061 owner/ACK event separately.
- All D175/D180-D184 code is in local `feature/dryrun-virtual-devices`, not deployed or remotely pushed; the user's working `main` changes are retained.
