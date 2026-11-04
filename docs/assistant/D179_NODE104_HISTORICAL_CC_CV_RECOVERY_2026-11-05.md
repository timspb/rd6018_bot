# D179 — node104 historic CC/CV recovery, read-only (2026-11-05)

## Live source inventory: observed, not inferred
- Inspected `/opt/services/rd6018-bot/state/rd6018.db` over pinned and known-host-verified SSH, with SQLite URI `mode=ro`. No production writes, output commands, restarts, or schema changes.
- `sensor_history`: **82,943** U/I/T points, UTC timestamp span `2026-10-05T03:05:55Z` to `2026-11-04T14:59:08Z` (sample point count as queried; this table does **not** store CC/CV flags).
- `recovery_trace_points`: **7,356** points; source columns include session_id, timestamp_s, stage, `is_cc`, `is_cv`, voltage_v, current_a, temp_c, output_on, decision metadata. All 7,356 inspected flags have **is_cc=0**; 7,330 have `is_cv=1` and 26 have neither mode flag. There are zero saved CC=1 points. This does **not** prove that physical charging never operated in CC: only that this history does not capture positive CC mode for the covered sessions.
- Temporal limitation: `recovery_trace_points` maximum timestamp `1793607221.7542493` (Nov 2 UTC); no recovery traces for Nov 3–4. `sensor_history` continues through Nov 4 but cannot independently establish regulation. Consequently the Nov 4 Mix OFF event cannot be replayed as ground-truth CC/CV using trace alone.
- `charge_sessions` and `charge_log` tables were empty at inspection; a separate file `charging_history.log` exists. No speculative CC/CV reconstruction was performed.

## Actual data extraction and replay
- Exported **9 sessions / 7,254 points** from the node's SQLite with strictly read-only SELECT into local external evidence directory `E:\CODEX\rd6018_replay_evidence`. Source database was not copied into Git and the extracted session JSON files are not committed.
- Compared stored explicit CV flags against canonical `SignalAnalyzer` and D175 `HybridDeltaTrial` on the original timestamp order. All 7,254 selected rows were structurally accepted by the replay; the experiment did not authorize actuation.
- Six of nine sessions produced old `END_OF_CHARGE_LIKELY` evidence; one of nine produced a D175 candidate. These are **different evidence rules**, not validated true/false finishing labels. The result is not a clinical/chemistry proof that one cutoff is correct.
- Example session `89d5a774d4314cd3bab141146df8f26a` (2,335 points): old evidence first `2026-09-26T13:18:07.305315Z`; D175 candidate first `2026-09-26T17:45:28.166357Z`, difference **267.35 minutes**. Since the saved flags are CV only, this comparison tests CV evidence, not the CC-specific voltage decline responsible for the later Mix concern.
- Added local-only `tools/replay_recovery_trace_json.py` to reproduce results from already-exported JSON files, requiring mutually exclusive persisted `is_cc=1/is_cv=0` or `is_cv=1/is_cc=0` for each point; unknown modes reset evidence rather than interpolating CC/CV from U/I.
- Focused validation: `19 passed, 5 subtests passed` from D179 test, D175 trial, D177 differential plotting and scenario replay. Production node untouched.

## Further work / evidence boundary
- To replay Nov 4 Mix with reliable mode timestamps, inspect any retained Home Assistant recorder/history or ESPHome Native state history, not merely contemporary live readback. Timestamp alignment, freshness and authoritativeness must be verified per source.
- Before interpreting apparent old early evidence, review `SignalAnalyzer` events and stage boundaries: candidate status alone is not OFF authority; mixing MAIN and MIX histories can mislead.
- No real battery safety cutoff recommendation follows from these exploratory comparisons. D177 branch remains local until its ancestor lineage is reconciled with GitHub main; do not flatten or publish mismatched histories.
