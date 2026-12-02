# RD6018 — D33 adoption, FINISH limits, D34 recipe exchange
Date: 2026-12-02. Baseline: main after merge PR #190 (0d5bdd41), original FINISH 563b7d88.

## Accepted implementation vs physical installation

* **Source D33:** PR #190 (0b5dc63) merged in main as 0d5bdd41. All 86 observer tests pass in canonical checkout. Existing observer.py/connector.py extended, independent read-only D063/BW600 projection modules retained. There is still only one `rd6018-wake-observer.service`, existing Gateway route and spool.
* **Release input:** `integrations/rd6018-wake-connector/observer-runtime-manifest.json` enumerates runtime Python modules for the *existing* node104 observer path. Included by the existing git/source release archive. Preserve live `/etc/rd6018-wake-observer.env`, `/etc/rd6018-wake-observer.json`, `/var/lib/rd6018-wake-observer`; do not overwrite or automatically activate the service. Existing bot D144 release packaging and observer service installation are distinct physical targets. Only a safe explicit operator-owned release may update them.
* **Installed:** no new bot release or observer update; CASE-002 unchanged. D33 physical operation and new R7 delivery not accepted by this sprint.
* **Source FINISH:** Native ARM/CLEAR now correlates generation AND callback timestamp after invocation for changed fields, plus exact request and elapsed state. 7200-second maximum remains one-shot software/ESP limit, not a physical power cut. `finish_watchdog_covers_endpoint_hold` determines necessary, not sufficient, compatibility; methods with required hold longer than edge budget cannot be claimed completed by this path. Ordinary MAIN/diagnostics remain available. No deployed watchdog arm before first production FINISH ON yet; production `review_model_finish_physical_envelope` still absent. Device reboot/Modbus loss and flash persistence are unqualified: an actual hardware safeguard is a *separate* mode-specific requirement if the selected method requires hard interruption on ESP/Modbus failure. Do not recast this as a universal blocker for other programs. 900 s lease unchanged.

## D34 — working source interface

`tools/research_recipe_exchange.py` is a narrow operator-side CLI that invokes EXISTING Recipe Studio validation, atomic immutable RecipeLibrary/NativeRecipeDraftLibrary publication, exact readback, existing START structural selection, virtual recipe execution and durable journal reading. Not a second interpreter, DSL, server, queue, store or power owner. Runs within the installed bot code with the same Python environment; only the explicitly authorized operating account may call it against the service-owned library. It does NOT start a charger.

The live BOT step library (when deployed) is `/opt/services/rd6018-bot/state/user_recipes` (derived from bot.py); native drafts are in sibling `native_recipe_drafts`. On HOME-PC/source dry-run, use an **isolated** library root. The CLI intentionally requires an existing explicit root. Source-only usage commands, from repo root:

```bash
python tools/research_recipe_exchange.py capabilities
python tools/research_recipe_exchange.py validate --library-root /path/to/isolated/user_recipes --kind step --file /path/to/v1.json
python tools/research_recipe_exchange.py publish --library-root /path/to/isolated/user_recipes --kind step --file /path/to/v1.json
python tools/research_recipe_exchange.py readback --library-root /path/to/isolated/user_recipes --kind step --id experiment --version 1
python tools/research_recipe_exchange.py prepare --library-root /path/to/isolated/user_recipes --id experiment --version 1
python tools/research_recipe_exchange.py simulate --library-root /path/to/isolated/user_recipes --id experiment --version 1 --horizon-s 120
python tools/research_recipe_exchange.py history --library-root /path/to/isolated/user_recipes --session-id SESSION
python tools/research_recipe_exchange.py result --library-root /path/to/isolated/user_recipes --session-id SESSION
```

Actual **START** uses existing Telegram/operator START transaction after recipe id/version selection, battery/profile admission, current physical Output and lease policy. Existing journal `user_recipes/_runs/SESSION/events.jsonl` is read-only exposed by `status/history/result`; no new database. CLI `simulate` reuses `tools.rd6018_recipe_scenario.simulate_recipe` and existing virtual ExecutionPort and explicitly reports `physical_actuation=false`. A successful simulation is not an authorization for a physical experiment.

Two distinct NIR probe programs were republished as immutable v1 (6 s SET) and v2 (10 s SET), with 14.6 V / 1.5 A **synthetic test values**, and exercised by the existing virtual runner without source edits between runs; both terminate verified in the virtual fixture. Same version/digest retry is reported ALREADY_PUBLISHED; mismatched overwrite fails. Never apply these synthetic values to CASE-002 or a physical battery.

**Remaining D34 execution gaps:** live import/selection/START/status/history/result requires the safe unified release AFTER CASE-002 and a physically permitted experiment. No physical load/BW mixed recipe until D27–D32 A1–A7. Existing executable step schema supports SET/OFF/WAIT, single predicate + timeout and sequential linear steps; bounded branch/repeat/composite analytics aren't implemented in executable recipe yet. The capability response reports this explicitly, not a false promise. Native recipes use their existing catalog and validator. Programme classification (routine/recovery/research) and measurable results remain owner decisions; electrical endpoint is not equivalent to SOC or operational readiness.

## Source ownership / acceptance summary

| Boundary | Source | Installed | Physical |
|---|---|---|---|
| MAIN → FINISH → REST → D18 | previously accepted | not newly deployed | not tested in this sprint |
| ESP FINISH watchdog | candidate source + Native timing | candidate not flashed | hardware timeout not qualified |
| D33 observer | merged and 86 tests PASS | existing observer preserved | unchanged |
| D34 exchange | first source CLI + 2 NIR revisions, virtual executor | not deployed | no physical START |
| BW600 | separate candidate observation module | not deployed | A1–A7 pending |

Next: implement the exact FINISH ARM-before-first-ON and CLEAR-after-final-OFF connection through the **existing** serialized ExecutionPort without assuming physical cutoff on ESP failure; complete agent publication/selection integration in the released bot; stage one combined release and commission on safe hardware after CASE-002. Do not restart node104/ESP, alter settings or switch owner during the active experiment.
