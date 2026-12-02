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

## FINISH original ExecutionPort ARM/CLEAR bridge — source implementation

The original `ESPHomeTransport → ESPDirectConnector → HassClient → RuntimeSafetyGuard → ExecutionPort` now delegates FINISH Native ARM/CLEAR to the *same* existing physical connector, not another writer or START. An opt-in original single-session `ModelFinishContinuation` uses `arm_existing_finish_watchdog` after exact-model/through-OFF envelope revalidation and independent Native R18 OFF, and **before the first existing SET/ON**. ARM computes the current model worst-case nonrenewable budget and requires a post-command correlated Native response; missing action, wrong ID, stale callback, ambiguous timeout or reconnect fail closed **without retry and without ON**. No other NORMAL, MIX, DESULF or diagnostic route invokes this ARM.

After both original FINISH OFF witnesses and the canonical terminal CAS, `clear_existing_finish_watchdog_after_off` issues one guarded Native CLEAR through the same ExecutionPort. CLEAR must acknowledge the same request, zero remaining time and release ARM; uncertain response leaves the edge ON inhibition unapologetically unresolved and reports a specific operator warning; no re-ON, no second START, no false assertion of completed CLEAR. The one-session attempt is reset only after confirmed CLEAR. Remaining manufacturer full-charge/REST/Q assessments are independent.

**Source is not installed:** production `ExecutionPort.review_model_finish_physical_envelope` still has no qualified provider; no physical FINISH has been activated and no new hardware guarantee is implied. Local ESP watchdog cannot ensure OFF on ESP or Modbus death and ESP8266 crash-marker flash persistence is not independently established. For a method that requires hard interruption on those faults, independent containment is a **separate mode-specific requirement**; other ordinary maintenance remains available via the unchanged existing owner. If SET/ON fails after ARM, the edge remains armed or trips and requires the existing owner's explicit safe reconciliation; source does not silently clear an unverified OFF. Lease remains 900 s.

Next: perform source/firmware-version preflight and independent physical safe-OFF admission AFTER CASE-002, then stage/activate one unified release under the established installer; finish standard agent recipe publishing/selection in installed bot; no observer/charger restarts before safe handover.


### 2026-12-02 — unified source release staging at 39b6bbd0

Using the EXISTING `tools/node104_atomic_deploy.py stage`, prepared an exact-git-archive source candidate from `39b6bbd0525ec866bbf98a1c9a93cbf5ffe4d4ee`, containing FINISH ARM/CLEAR original ExecutionPort, D33 observer merged module, and D34 Recipe Studio exchange, all in one SHA. First staging under `E:/CODEX/rd6018_bot/.recipe-studio-local/d33d34-release-stage` failed strict source-manifest verification at `.gitattributes` due to NTFS/WSL file-mode representation; no manifest protection was weakened. The failed newly created staging directory was cleaned. The same canonical command on WSL ext4 then succeeded with `STAGED_OK` + `RELEASE_MANIFEST.json` + 27 MiB `source.tar`, and the verified release directory was moved without modifying its content to a persistent local WSL directory:
`/home/home-pc/.local/share/rd6018/release-candidates/release-39b6bbd0525ec866bbf98a1c9a93cbf5ffe4d4ee-ccnuopes/`.
Independently checked that extracted tree contains `application/main_finish_continuation.py`, `tools/research_recipe_exchange.py`, `integrations/rd6018-wake-connector/observer-runtime-manifest.json`, `esphome/packages/rd6018_finish_watchdog.yaml`. Archive successfully staged only (no node104 install, firmware flash, separate observer service activation or R7 change). Source update plan requires the installed original bot and separate D33 observer release owner to commission their components after CASE-002; no claim that source archive automatically activates the observer service. Physical FINISH edge limit, independent full-method evidence and BW600 load remain unaccepted.
