# D32 — Existing-owner virtual charge / REST / discharge / Qout / decision functional acceptance

Date: 2026-12-01; based on `d067f3f2`. All charging and discharging observations are **synthetic**. No actual BW600-FX or XH hardware acceptance or node104/ESP/RD deployment.

## Finished user-oriented software chain

`tests/test_d32_complete_virtual_service_workflow.py` now joins the **existing** Python `ExecutionPort` and `VirtualESP` (real Modbus R18 fake register and current 900-second synthetic managed lease), the existing `FakePairedRig` for BW600/XH STOP-before-MAKE through the SAME `GuardExecutionOwnerLock`, the canonical D18 `observe_discharge` integrating reviewed CC voltage/current samples, the existing reviewed `SequenceCursor`, the real SQLite battery registry and `record_reviewed_capacity_pair`, and the **registered production Telegram `/battery_capacity` handler**.

The positive route is: synthetic independent first CAPACITY load with RD OFF and fake isolated XH path → independent fake BW OFF → reviewed sequence advance → independently selected and confirmed RD ordinary charge (BW OFF, charge path synthetic CLOSED) → RD OFF → separately reviewed diagnostic REST → renewed fake isolated XH path → second CAPACITY CC endpoint and BW OFF → independently reviewed final REST → canonical before/after D18 Qout comparison → append-only battery-service SQLite → selected-battery Telegram shows Qout with uncertainty/conservative gain and an existing `recommend_after_service` next action. All numeric U/I/durations, independent proof flags and physical FX/XH witnesses are marked SYNTHETIC-only. There is NO automatic next ON, no second execution lock or physical BW600 writer.

The same test rejects lost BW OFF (UNKNOWN state), ESP Native source generation change that invalidates a prior physical path witness, and a noncomparable diagnostic REST before the next load; all leave the actual output OFF, no Qout review written, and no operator success message. Test acceptance is full software plumbing, **not** metrology or physical safety qualification.

## Real defect found and fixed in existing D18 sequence

`runtime.discharge.sequence.complete_reviewed_step` previously accepted a generic `Decision(ENDPOINT, CANDIDATE, request_off=True)` plus separately supplied `Result.FULL`, even when the claimed result belonged to a different battery, method or test session. A sequence could falsely mark before/after tests complete without consuming the actual reviewed load's final monitor tick.

It now requires the existing **typed canonical D18 `DischargeTick`**, checks the exact immutable `ReviewedProgram` (battery, method, profile, setting, limits), the actual terminal latched stop, at least two qualified samples, matching claim, and the original `finalize_observed_discharge` with independently supplied dual-off and coverage facts. `SequenceCursor` additionally retains actual completed discharge session IDs; a second step cannot replay an earlier discharge session even with a matching reviewed program. No new DTO or alternative model; this extends the existing cursor and consumes existing canonical evidence. A mistaken or absent tick latches STOP_AND_REVIEW, never a new load start.

`tests/test_d18_discharge_sequence.py` now passes actual D18 monitored CAPACITY and PARTIAL ticks and rejects missing/wrong battery/method/program, unlatched stop, insufficient sample coverage, repeated before/after session ID. The complete virtual user workflow tests run both successful and lost-off/epoch/noncomparable-rest scenarios, with real application service registry and production HMI handler. Extended related integration cohort: **117 tests and 161 subtests PASS**; `git diff --check PASS`.

## Readiness split

- Reviewed D18 model: YES.
- Direct full route exercised through existing virtual RD/BW/XH owners, D18 monitor, real SQLite and Telegram output: YES, in the integrated **emulator acceptance** test. No duplicate runtime architecture or new device API.
- Production automatically callable charge→discharge orchestration: **NO**; real FX/XH physical actuator and metrology witness not accepted. The existing sequence remains external-admission/step-review only.
- User access to measured accepted Qout in Telegram: YES for an already reviewed and committed pair.
- Valid measured capacity from actual BW600: **NOT ESTABLISHED**; A1–A7, physical load OFF, independent I/U acquisition, Kelvin measurements and XH nonconduction still required.
- Actual node104/ESP binary matching, deployment and real hardware tests: **NOT ESTABLISHED**.

No physical experimental mode, firmware flash or change of production charging limits was performed.


## SUPERSEDED 2026-12-01 — unknown SOC baseline invalid

The earlier D32 positive route documented above, starting with `before-capacity` prior to independent full charge, is scientifically **INVALID as a baseline capacity comparison**, even though its virtual hardware/software pathway passed. The implementation and tests have since been corrected in `RD6018_D08_D18_D27_D32_SOC_METHOD_CORRECTION_20261201.md`: mandatory initial independent diagnosis, model-appropriate full charge and postcharge REST before **each** independently reviewed optional CAPACITY measurement, explicit diagnosis-linked treatment, same actual CC current/method/temperature boundaries, and a final charge if serviceable. A starting-SOC-unknown discharge is a separate `RESIDUAL_CHARGE` diagnostic with PARTIAL result; it is never evidence of full Qout. Previous binary/transport/protection tests remain valid but the former scientific conclusion is withdrawn. No actual BW hardware acceptance.
