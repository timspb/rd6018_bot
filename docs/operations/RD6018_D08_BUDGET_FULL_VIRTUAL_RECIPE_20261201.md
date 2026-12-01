# D08 Native/step recovery budget — positive complete software lifecycle via real stage owner

Date: 2026-12-01, base `babd254f`.

## Functional implementation, not a parallel runner

The existing `ReviewedRecipeBudget` already supplied reviewed program/phase reservation, monitoring, physical OFF settlement, append-only `recovery_budget_revisions` SQLite, and hard STOP/HALT. The missing end of the sequence was **RETIRE** from the **actual existing stage owner** after a verified completed program. Added `ReviewedRecipeBudget.retire_if_completed` and invoked it in `application.recipe_session_lifecycle.advance_recipe_session` only after a fully verified terminal OFF and durable runner completion. It reopens the existing SQLite ledger by exact immutable `BudgetIdentity`, requires exact same live session/recipe, all configured SET phase reservations and **each independently settled typed OFF** (unique receipt_key), no outstanding PENDING, no HALT or INVALID, and then appends the existing `ProgramRetirement(reason='recipe_completed_verified_terminal_off',verified_off=True,last_off_evidence_reference)` via existing revision CAS. It never refunds exposure, creates a new clock, resets the phase allocator, or issues Output commands. If retirement fails, the existing owner faults/STOPs fail-closed; a completed durable runner cannot replay a SET.

In `application.charge_session_tick`, any bound ReviewedRecipeBudget now requires strict Native physical OFF proof via the existing `ExecutionPort` for **each** OFF (not just exact-model FINISH). This deliberately means `off_clock`/typed same-producer physical receipt and strict post-command Native R18 remain separate physical qualifications and a real positive Native budget cannot become executable by this source-only integration.

## Real software path exercised

`tests/test_d08_native_budget_full_virtual_owner.py` opens actual ephemeral SQLite battery registry and existing append-only budget journal, persists independently reviewed typed recovery `ServiceReviewEvidence` with the exact selected immutable step recipe, binds current registry review and `SessionServiceReview` to `BudgetIdentity`, and issues a real `create_reviewed_budget` BEGIN. Via real `application.charge_session_tick.run_charge_session_tick`, `ExistingRecipeBinding`, real fsynced runner, and existing `ReviewedRecipeBudget.before_set`/`after_off`, it performs two software-controlled exposure cycles:

`BEGIN → RESERVE step:0 → SET → OFF/SETTLE → REST → RESERVE step:3 → SET → OFF/SETTLE → terminal OFF → RETIRE`.

It checks SQLite revision 5, two independently spent attempts (no refunds), no PENDING/INVALID/HALT, exact receipt keys and immutable `ProgramRetirement`, identical hardware owner actions on a **fake port**, no actual device, no extra runtime, durable runner completed and original host retired. The synthetic time bounds and typed fake post-OFF receipts are **emulator evidence only**. Additional tests: absence of bounded containment before first SET fails with HALT; superseding the current battery review prevents first physical SET and leaves durable pending with NO reservation; deliberately missing valid OFF evidence writes invalid SETTLE and blocks future SET/RETIRE; restoring the step runner leaves it inactive and spent reservation permanently pending, forbids automatic re-entry. No hardware commands occurred.

## Explicit readiness

Model: YES; existing application runtime caller: YES (guarded by reviewed budget binding supplied to current stage owner); user-facing reviewed budget execution: NO; actual positive reviewed recipe on emulator: YES with synthetic physical-clock/receipt owner; physical accepted: NO; deployed: NO. Native DESULF authoritative MAIN/P09/P11 phase schedule and independent REST/relaxation decision integration remain incomplete. Real physical through-OFF upper-bound owner and all experimental HV START remain HOLD. Numeric synthetic U/I values are not manufacturer recommendations. 900-second lease unchanged; no second actuator.
