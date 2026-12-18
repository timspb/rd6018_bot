# BW600 CC discharge — optional module (M1 source-only)

Single RD6018 production composition root; `ModuleManager` loads this UI plugin when explicitly enabled. **Default: disabled.** Never add a second bot/DB/ExecutionPort/hardware writer.

## Architecture / exact owners

- `runtime/discharge/cc_profiles.py`: typed PACK/CELL × STANDARD/CUSTOM resolver; C20 rated Ah unchanged for series elements. No START admission.
- `runtime/discharge/cc_measurements.py`: immutable timestamped samples and measured U·I trapezoid integrals; broken telemetry epochs or gaps are not interpolated.
- `runtime/discharge/cc_session.py`: offline policy tick and sticky STOP using existing `runtime/discharge/stop_policy.py`. Neither commands OFF nor authorizes ON.
- `runtime/discharge/cc_evidence.py`: raw evidence JSON/CSV formatting for later connection to the existing journal (no new database).
- `runtime/ui/telegram/discharge_cc.py`: selected-battery read-only menu on the original Telegram router/dashboard. The existing `battery_registry` does **not** yet store qualified C20 method, nominal pack V or series cell count; any standard preview using 12V/6 is labeled provisional. No START button.
- `runtime/ui/telegram/discharge_cc_chart.py`: adapter to the **existing** `graphing.generate_chart`, not another chart engine; refuses to hide data gaps.
- `integrations/bw600_cc/module.py`: optional installer. Different from legacy `integrations/bw600` protocol-reader candidate; no physical action.
- Existing `ExecutionPort`, D18, safety, production chart and database owners remain unchanged.

## Operator flag / gate

`RD6018_MODULE_BW600_CC=1` enables **read-only UI preview** on next production restart, subject to normal UI availability. Missing flag means disabled. **Never enables BW600 physical START, programming or local cutoff.**

Live CC requires a separately accepted BW600 Native provider, readback, qualified local cutoff, independent OFF evidence, one-writer ownership and M2 physical acceptance. XH charge/discharge interlock is separate. The installed charging runtime has not been redeployed.

## Execution

`python -m pytest tests/test_bw600_cc_mvp_profiles.py tests/test_bw600_cc_modularity.py -q`

Next: remove assumptions from registry by adding reviewed C20/series_cells/nominal voltage metadata via existing owner; connect physical BW provider only after acceptance, wire existing D18 session owner and shared recorder. No new monolithic BOT.

## M1 custom-input increment

- `runtime/discharge/cc_custom_input.py`: pure PACK/CELL custom CC parser + immutable draft; finite time/Ah/Wh budgets required.
- `runtime/ui/telegram/discharge_cc_custom.py`: `/bwcc_set PACK|CELL I Ucut minutes Ah Wh` command, read-only.
- `runtime/ui/telegram/discharge_cc_wizard.py`: expiring five-value conversational form on the **existing sole text ingress**, behind the opt-in module. No parallel catch-all; charge capacity and OFF retain priority. Forms are in-memory only, reset on restart or battery change, and never represent admission to hardware START.

## M1.3 — D18 callback-to-owner bridge (source-only)

- `application/bw600_native_cc_bridge.py` accepts **already delivered** original Native Live/Settings callbacks into one `NativeFrameStream` and delegates complete pairs to the **existing** `application.bw600_existing_discharge_tick.advance_existing_bw600_discharge` D18 reducer. No second active CC session or START authority.
- Partial callbacks are not a synthetic zero-current sample. The original owner calls `expire_unobserved()` at its qualified deadline: sticky DATA_INVALID -> original-owner STOP request. Malformed Native frame/epoch mismatch also fail-closed. An operator cancellation requests STOP immediately, even before the settings frame arrives.
- Physical stopping delegates only to `application.research_discharge_handoff.stop_original_paired_owner`. This is a request to the already-existing owner, not a local GPIO/DP104 writer or proof of independent OFF.
- `runtime/discharge/cc_d18_journal.py` formats the **authoritative D18** tick into the existing `JournalRecorder`; `cc_session.py` remains an **offline policy/integration test helper** and is **not** to be activated as another production execution engine. No new persistence.
- Historical real MCU original-frame fixtures were recorded with BW physically OFF. Their successful replay tests source parsing, not CC current polarity, metrology, physical OFF or A1–A7 acceptance.
