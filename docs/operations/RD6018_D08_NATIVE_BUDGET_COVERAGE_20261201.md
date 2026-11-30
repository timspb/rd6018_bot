# D08 — Native RECOVERY program-wide finite-budget coverage (source-only)

Date: 2026-12-01. Canon: D12.10–D12.12 in `E:/CODEX/Pb-Research`; parent implementation `ddd36f53`. No physical device action.

## Real runtime boundaries

Native AUTO is **not** a single DESULF timed program. Canonical existing START may enter PREP (low initial battery voltage) or MAIN. MAIN may transition to DESULFATION, MIX or another MAIN attempt; DESULFATION can request OFF via recovery SAFE_WAIT and later verified Output ON to MAIN. COOLING interrupts other stages with OFF and later restoration. Final SAFE_WAIT may resume Storage; DONE/Storage can leave Output ON for an indefinite time. Treat every possible resumed energized stage and any transition wall time as consumption under **one** program budget, without refund on phase re-entry or restart. A bounded DESULF duration alone does not bound physical exposure.

`runtime/charge/strategy/native_budget_coverage.py` introduces a **pure, read-only** phase-coverage report with explicit canonical plan phase names `native:PREP`, `native:MAIN`, `native:DESULFATION`, `native:MIX`, `native:SAFE_WAIT`, `native:COOLING`, `native:STORAGE`. This is a coverage naming contract for future implementation, not a second charging scheduler. It detects missing and extra phases, wrong DESULF phase identity, and mixed-hardware previews, and always reports the remaining independent proof obligations: stage transition/clock closure, physical maximum time-to-OFF, bounded Storage exit, and real budget dispatcher integration. Passing boolean flags by itself can **never** grant execution. Every reported result remains `executable=False` until real source-bound execution is implemented.

The existing reviewed plan **continues to be saved**, without fabricating source data or pretending absent phases have zero impact. `application/native_budget_review.py` attaches coverage blockers to its typed result and the existing Telegram `/p11_plan` reply now explicitly reports `Admission HOLD` and precise reasons. `application/start_service_review.py` still rejects numeric-domain experimental START (`numeric_domain_budget_not_executable`); reviewed Native budget binding also retains `native_budget_phase_coverage_unestablished`. No actuation, library rewrite, new timer, lease modification or alternative physical executor.

## Scientific/implementation consequence

To actually admit the first reviewed experiment, connect the already-existing durable `recovery_budget_store`/`recovery_budget_runner` to the real Native stage owner and instrument independently conservative elapsed time, U/I maxima and worst-case physical OFF latency **before START**, with atomic reservation before first Output ON and before each re-energization. Maintain a single program-wide ledger across MAIN→DESULF→SAFE_WAIT→MAIN→MIX, PREP/COOLING and restart; settle a reservation only after independent post-OFF Native R18 proof. Bounded experiments must terminate with physical OFF rather than rely on unbounded Storage; proving this requires the existing physical owner and tests, not another software flag. Until that is established, HOLD is deliberate and cannot be bypassed with a complete-looking JSON review.

## Acceptance

Pure coverage tests include incomplete DESULF-only plan, all phase labels but no physical proof, noncanonical phase names and forged boolean flags. Native operator/SQLite test verifies an all-labels reviewed plan still fails the original `review_automatic_start` production check. Existing ordinary charging functionality is unchanged. No node104/ESP/RD6018 access or deployment.
