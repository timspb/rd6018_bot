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
