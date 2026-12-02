# D34.3 — single existing START, local composite executor over original owners

As of 2026-12-02 after D34.2 `d30f39bc`. **Source-only.**
Original battery test CASE-002 is live: DO NOT install on node104, deploy,
restart, flash, command Output, or touch BW/XH until authorized. ESP lease
still **900 seconds**; all original physical protective boundaries remain.

## Executed functional route

The existing serialized START transaction in
`application.start_transaction_service.start_profile_transactional_result`
now recognizes an exact `research_program_id/version`. That selection
passes through unchanged original `production_bootstrap -> OperatorIntent ->
ProductionStartRouteAdapter -> ProductionStartRunner ->
StartTransactionRunner`. The current Telegram selected-battery START preview
offers at most three published research compositions with a simple existing
callback. The capability is NOT a second START or secondary state machine.

`application.research_program_start.start_research_nonenergizing` reuses
the **same** original START owner lock, battery registry/review,
safety preflight, physical R18 OFF, native firmware contract,
`START_PENDING` original compare-and-swap, detached/live canonical
session projection parity and exact commit/readback. It binds the immutable
composite to the original charge controller and exact D18 cursor; **does
not call ExecutionPort.enable** while the first stage is diagnostics.

`application.charge_session_tick.run_charge_session_tick` selects
`application.research_program_tick.run_existing_research_tick` **only**
for an active pinned composite. The ordinary Step/native algorithm, MAIN
guard and historical automatic stage progression cannot run concurrently.
The original `runtime.production_runtime` retains one guarded tick, one
lock and original emergency OFF independent of the lock. A research cursor
is not automatically restored into energized state on reboot
(`runtime.charge.session_restore`).

Supported **positive local software owner steps**:
- diagnostics from same accepted START battery/preflight, RD physically OFF;
- immutable Step recipe version via original
  `application.recipe_existing_session.advance_in_existing_session`
  and its original recipe journal/ExecutionPort, once per bounded visit;
- actual-time CV/tail analysis via existing qualified Native RD callbacks:
  AND/OR, hold, secant/regression trend, current, CC/CV, setpoints,
  Battery U vs RD U; warming of an initially incomplete hold window
  does not masquerade as an unqualified sensor;
- qualified active upper limits, max wall, method time/observability;
  early current/tail/declared dose endpoint calls verified original-port OFF,
  then original D18 `complete_reviewed_step`, not a fabricated whole-charge
  model finish; unknown physical result forbids further ON;
- passive REST with method working time/analytical endpoint/absolute max,
  `analysis`, `disposition`, conditional routing and bounded repeats
  with normal `planned_repetitions_finished`;
- `bw_discharge` D18 PARTIAL/LOAD_TEST/RESIDUAL_CHARGE through
  the **original paired owner** provided under the original port and
  originally accepted interlocks. The D34 tick calls `owner.advance`
  each existing tick; the original owner must drive BW/XH with
  `application.bw600_guarded_operation.advance_paired_existing_owner`,
  integrate real qualified samples with
  `runtime.discharge.offline_monitor.observe_discharge`, and return
  `D18PairedTerminal` with typed original D18 monitor and actual
  independently qualified RD OFF, BW OFF, OPEN path, exposure through OFF.
  No original paired owner with A1-A7 acceptance -> reject D18-containing
  composite BEFORE START; RD-only composition still starts without BW.

NO SECOND MEASUREMENT DATABASE. `runtime.telemetry.accumulator`
original `recovery_exposure_sample` and `summarize_recovery_exposure`
supply observed charging Ah/Wh per stage visit. Original D18 reducer
supplies discharging Ah/Wh. Both separately sum in the original cursor's
bounded visit history and the same canonical
`charge_session.json -> research_composite_session_v1`.
D34 `status/history/result` reads this historical source, reports
qualified visit data, outcome, bounds, original OFF references, parent
method bindings, per-stage/program measured Ah/Wh. Gaps do not count as
full exposure, capacity, physical fitness, or protective-dose authority.
A pending original OFF request is checkpointed BEFORE actuation and
survives in readback as `RECONCILE_UNCERTAIN_OFF`, not success or a
renewed physical permission.

## Positive virtual acceptance

`tests/test_d34_single_start_virtual_owner.py`:
Two immutable versions v1/v2 run through one original
`start_profile_transactional_result` each, actual Stage Step runner with
virtual `ExecutionPort.enable/disable` and independently qualified Native
samples; two early-CV charge visits, REST/analysis, bounded exit, actual
canonical D34 result. No artificially pre-written stage result and no
repeated human START.

`tests/test_d34_single_start_paired_d18.py`:
Two extra immutable versions v3/v4. The test-only paired owner
(`physical_acceptance_proven=True` is **synthetic fixture only**)
uses the original
`advance_paired_existing_owner` and `observe_discharge` to transition
RD OFF -> XH OPEN -> BW ON -> multiple actual synthetic Kelvin samples ->
D18 policy dose STOP -> BW OFF -> original terminal D18 result; repeats
twice per single START, then normal disposition and original D34 readback.
Both original RD and synthetic BW share the SAME virtual port owner lock.
No manually fabricated D18 stage-completed outcome.

## Limits — do not claim installed hardware readiness

1. **Installed node104 is NOT using this source** and CASE-002 is untouched.
   Source tests do not qualify real RD firmware dynamic delays, edge lease
   or independent BW600/XH acceptance A1–A7.
2. Accepted **physical D18 owner** is absent on node104: A1–A7 still HOLD.
   A test fixture's `physical_acceptance_proven=True` is not physical proof
   or a way to unlock real BW.
3. CAPACITY full-protocol still needs actual model-completed full charge,
   independent matched postcharge REST and pre-load START handoff evidence
   (D18 `ReviewedFullChargePreparation/ReviewedPostChargeRest`).
   The relative order of recipe stages and an experimental GOAL_REACHED
   do NOT establish charge preparation. Do not silently call it FULL.
4. Generic Native MAIN/FINISH/MIX/DESULF segment *dispatch* is not
   positively integrated into the one composite executor yet. Immutable
   method parameters are published/validated; the positive composite START
   explicitly refuses unsupported method bindings rather than treating a
   string reference as a hardware permission. Standalone original methods
   remain unchanged.
5. Manual SG needs specific battery, cell, collection time and sample
   temperature from the existing registry; the composite currently waits
   rather than injecting a measurement. Reconcile this via existing SG store.
6. Source-only D34 Status/History/Result results are not a physical
   inspection and restored session snapshots cannot enable hardware.
7. No small-duration pulse-controller claims: delays/sampling are governed
   by existing ESP/Modbus hardware and already-qualified callback cadence.

## Next bounded handoff after this source release

- Complete the original Native model-method segment adapter per phase
  (no new physical driver; all model authorizations reused).
- Bind owner-provided full-charge+REST into D18 CAPACITY at execution time,
  not via document order, and continue holding physical BW A1–A7.
- Bring SG from the already existing battery manual measurement owner into
  local stage condition evaluation. Add exact per-source stage scoped
  windows for historical condition on prior dose.
- Respect CASE-002; after its completion and explicit physical review,
  perform staged install, new source/native callbacks, physical admission,
  stop/restart/reconcile, then A1–A7 independently.

**Canonical source**: `timspb/rd6018_bot` main, D34.3 source revision;
check final commit ID, full targeted test count and latest GitHub CI
in `docs/V3_PROJECT_RUNBOOK.md` and
`docs/assistant/RD6018_CURRENT_CHECKPOINT.md`.


## D34.3.1 source follow-up — actual manual SG stage / original START backward compatibility

After D34.3 commit `88a5769e`, GitHub CI matrix 3.10/3.11/3.12
exercised 5219 tests and found THREE unrelated historical-callback
compatibility regressions, not physical failures: the old Step/Native
`OperatorIntent` had two new `research_*` keys with `None` and an old
registered-handler test did not yet expect the new, actually implemented
`pick_research_program_handler`. Fixed source without weakening the
original contract: `production_bootstrap.py` adds research fields ONLY
when an explicit research program is chosen, and
`runtime.ui.telegram.start_recipe_selection_buttons` retains old pending
START dataclass compatibility while independently clearing D34 selection
on real new wizard objects. The existing strict handler test now expects
the real third callback. Historical Step/Native payloads unchanged.

**Manual SG stage positive**: `application.research_program_tick` now
uses the **existing** `battery_diagnostics_store.list_specific_gravity`
and `application.research_program_observation.operator_sg_observation`
inside the existing local charge tick, never D33/Wake/second DB. The
staged record must belong to this exact published battery and must have
`measured_at >= this exact visit entered_at_wall_s`; stale previous
measurements do not end a new manual visit. Its six independent cell slots,
sample temperature, original wall timestamp, native manual source reference
and stage/session/visit scope are carried into original D18
`SequenceCursor` and original canonical D34 Result. Without the real
requested cell's SG value D18 keeps waiting and has no physical enable.
No chemistry-specific SG correction or universal target added.

`tests/test_d34_single_start_manual_sg.py` creates the existing
`battery_specific_gravity` table in temporary test SQLite through
`init_battery_diagnostics_store`, publishes one immutable program,
starts via original `start_profile_transactional_result`, verifies an
old SG record does NOT advance, records a fresh six-cell temperature-bound
reading via `record_specific_gravity`, and verifies automatic D18 manual
stage -> analysis -> disposition and D34 Result, all with **no** RD
physical commands. Local targeted old callback + manual SG 18/18 PASS
after source fix. Original uninterrupted CASE-002 not contacted.

Remaining P0/P1 functional boundaries: model MAIN/FINISH/MIX/DESULF
per-stage owner, real BW A1–A7, actual completed full charge + matching
REST before CAPACITY; source-only SG does NOT establish any of these.
