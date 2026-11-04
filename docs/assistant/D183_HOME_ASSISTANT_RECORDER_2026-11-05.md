# D183 — Home Assistant Recorder as historical RD6018 evidence (2026-11-05)

## Read-only discovery
- Corrected the earlier narrow conclusion that Nov 4 CC history is unavailable. Node104 `sensor_history` did not store CC/CV, but **Home Assistant Recorder on HA102 did**. Queried via the existing node104 configured HA REST credentials loaded locally from the already-installed systemd EnvironmentFile `/opt/services/rd6018-bot/.env`. Secrets were not printed or copied. All requests were read-only GET to `/api/history/period/`; no HA or RD state changes.
- For Nov 4 **11:30–13:30 UTC** the HA history endpoint returns: regulation_code 2 state records (CC=1 before OFF, 0 after), output_state_code_v2 2 (ON=1 -> OFF=0), output voltage 304, current 156, temp_ext_v2 52, battery voltage 395, safety_modbus_age 7200, set-voltage readback 1 (17.06 V), set-current readback 1 (3.08 A), protection_code 1 (0). Recorder state changes are not the same as per-heartbeat raw samples.
- The hard physical cutoff appears at `2026-11-04T12:45:22.684177Z` in output voltage (0.0 V), with current 0.0 A at 12:45:22.684239Z. Regulation code changes to 0 at 12:45:23.311311Z, and output state code to 0 at 12:45:23.311502Z. **The transition itself is verified as observed; the initiating software command is not independently proven by Recorder.** No protection-code change away from 0 is recorded in this requested interval, which is not proof that no short transient trip ever occurred.

## Offline historical replay
- Retrieved only nonsecret entity state/time pairs for Nov 4 10:15–12:46 UTC; kept them in a separate local evidence folder outside Git: `E:\CODEX\rd6018_replay_evidence\ha_recorder_20261104_1015_1246.json` (86,895 bytes). This file is deliberately NOT added to repo.
- `E:\CODEX\rd6018_ha_recorder_compare.py` generated a 30-second **last-known-state reconstruction** (301 nominal points). Mode was CC for all candidate points according to Recorder's persisted regulation state, ending at physical OFF. Compared existing `SignalAnalyzer` vs experimental D175 `HybridDeltaTrial`: old first evidence approx **10:43:00 UTC**, D175 first candidate approx **11:45:00 UTC**, difference **62 minutes**.
- Critical limitations: source values were *carried forward* between Recorder changes. Maximum sample ages in this particular reconstruction: battery V 231 s, current 455 s, temperature 1529 s, and CC mode 9000 s. This cannot satisfy the production fresh-source evidence contract. D175 candidate is experimental and `eligible_to_stop=False`; replay does not authorize OFF or validate charging thresholds.
- Previous statement that this incident has no recorded CC/CV was only correct for the local `recovery_trace_points` / `sensor_history` tables, not for external Home Assistant history. The historical HA source must be included in the canonical data-source inventory, with provenance and freshness explicitly distinguished.

## D183 source-health instrumentation
- New `runtime/charge/telemetry_source_evidence.py` reuses canonical `telemetry_freshness()` and records per-key `fresh/stale_or_invalid/unknown` states based on existing HA `_meta` and source timestamps, plus Modbus age-only evidence. It does NOT invent an independent ESP Native provenance statement when absent. Stale transitions are recorded as observation events, not hardware commands.
- Existing `runtime.production_runtime.data_logger` emits redacted telemetry-poll failure/recovery events and a `source_evidence` object alongside each standard unified telemetry sample, without changing the runtime's protection/lease algorithms.
- Focused D183 source and unified-journal tests: 26 PASS + 6 subtests PASS. Cross-component telemetry, execution and production-entrypoint test run: 89 PASS + 7 subtests PASS.

## Next
- Add a stable, read-only HA Recorder import/replay utility (bounded time ranges; no credentials in exported files) with explicit state-change versus heartbeat semantics.
- Evaluate recorder retention and loss windows, then decide whether to ingest source-identified historical observations into the append-only D180 journal as *historical import*, never indistinguishable live measurements.
- Carry actual command correlation (D181) across all physical owner paths and safety exceptions. Deploy only after trace ancestry/CI/live preflight review; node104 remains unchanged.
