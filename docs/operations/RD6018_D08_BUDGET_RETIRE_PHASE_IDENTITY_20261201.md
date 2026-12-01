# D08 — reviewed recipe budget RETIRE must cover exact immutable phase/operation identity

Date: 2026-12-01, base `8d77d866`.

## Fixed functional defect

`ReviewedRecipeBudget.retire_if_completed` previously checked only that the number of settled attempts equalled the number of recipe `SET` steps, with each OFF independently verified. This was insufficient: a duplicated reservation for an earlier phase could occupy the count of a later skipped phase, allowing a review report to claim that the full reviewed method was completed. While `before_set` already checks sequence on the ordinary path, retrospective retirement must not depend solely on its historical correctness, especially after journal replay or corrupted source state.

The existing terminal owner now compares the *ordered* `(phase_id, operation_id)` tuple from the immutable canonical recipe with the durable SQLite ledger's reservations. Each operation identity is calculated by the original `recipe_dispatch.propose_action` from the exact digest, phase index and reviewed parameters; no new digest or source of authority. It checks all settlements have matching operation IDs, individual `verified_off`, nonempty actual typed receipt key and evidence reference, and **unique receipt keys and evidence references across all required phases**. Duplicate, reordered or substituted phases, mismatched operation hashes or replayed OFF evidence prohibit `RETIRE` before the existing SQLite CAS, with durable already-paid exposures unchanged. Generic, unreviewed recipe completion is unchanged.

`tests/test_d08_native_budget_full_virtual_owner.py` adds five retrospective corrupted-ledger cases against a genuinely completed two-exposure SQLite/runner virtual program; in each case `retire_budget` is not called. Positive full terminal sequence remains verified. Focused recovery/START/MIX/VirtualESP regressions: **161 PASS / 70 subtests PASS**; `git diff --check` PASS.

No new user-visible treatment or hardware action. Synthetic witnesses are not physical proof. Actual numeric Native DESULF and real hardware remain HOLD.
