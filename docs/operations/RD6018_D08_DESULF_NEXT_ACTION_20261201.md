# D08 / D12.10 — scientific next-step decision inside the existing DESULF trace

**Date:** 2026-12-01; base `e0b5f103`. Read current `E:/CODEX/Pb-Research/PRACTICAL_RECOVERY_METHODS.md` D12.10 P01–P12, D12.11; `RD6018_RD_ONLY_FUNCTIONAL_MATRIX_20261130.md` A.3. Objective: select a meaningful next service observation or previously reviewed procedure without silently escalating current or voltage.

## Delivered functionality

New pure module `runtime/charge/evidence/desulf_next_action.py` takes the **already existing** DESULF stage's action dictionary and the current stage transition. It translates current P01/P02/P07 unsafe or missing evidence, P08/P10 noncomparable windows and phase-only CV tail, P09 existing approved lower-current proposal, P11 reviewed terminal diagnostic OFF, and P06 stage completion into a typed **advisory next step**: `STOP_AND_REVIEW`, `CHECK_FUNCTION`, `COMPARE_RESPONSE`, `OBSERVE_REVIEWED_PHASE`, `REVIEW_CURRENT_REDUCTION`, `DIAGNOSTIC_OFF`, `OBSERVE_RELAXATION`. STOP and terminal diagnostic OFF have precedence over favorable signals. No voltage/current/time/pulses are generated from slopes or electrochemical inferences; no automatic restart or extra exposure is granted.

`application/charge_session_tick.py` now places `desulf_next_step` in its existing `recovery_shadow.trace_point` for actual `STAGE_DESULFATION` samples, alongside `desulf_response`, `desulf_workpoint` and the established recovery exposure record. The original authority, physical command handling, safety, P09 setter readback, P11 terminal OFF and finite runtime remain unchanged. After DESULF→SAFE_WAIT, the advice is to observe relaxation and independently compare useful battery function, not automatically resume based on one rest-voltage point.

This completes **operator-readable next-action classification**, NOT all P01–P12 execution. Missing work: typed selectable bounded reviewed workpoint sequences (beyond P09), independently qualified rest and repeatable response comparison inside the Native stage owner, linkage of positive synthetic NEXT candidates to the existing durable emulator-only budget, restart re-entry accounting, and finite OFF after all simulated stages. Physical numeric RECOVERY START remains HOLD until independent physical cutoff qualification. Ordinary charging unaffected.

## Acceptance

Existing DESULF P09 tests plus new pure next-step and real `run_charge_session_tick` stop-path trace checks pass; combined START/Native/DESULF/MAIN/MIX/VirtualESP cohort **214 passed / 129 subtests passed**, 0 failures, `git diff --check` PASS. No real charger operations, deploy, firmware or Battery review writes.
