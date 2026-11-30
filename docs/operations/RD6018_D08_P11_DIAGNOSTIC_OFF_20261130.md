# RD6018 D08 — D12.10/P11 reviewed diagnostic OFF slice

Date: 2026-11-30. Research baseline: `E:/CODEX/Pb-Research/PRACTICAL_RECOVERY_METHODS.md` D12.10 P11 and D12.11; research HEAD `504f1d87cba1d8270d016127a923e02c4f27a503`.

## Production code path

New *pure* `runtime.charge.strategy.p11_diagnostic_pause.evaluate_p11_diagnostic_pause()` consumes an exact `P11DiagnosticPauseRequest`, an already-existing `RecoveryMethodContext` with explicit phase+program budgets, a unique selected `ReviewedAlternative(target=None)` and independently documented reason. The request must match the live immutable session/review/recipe identity, exact current tick timestamp, and fresh, noninterrupted Native CC/CV Output-ON exposure. Its physical U/I and verified setpoints must match the proposed scientific exposure exactly. The existing research priority table `decide_research_operation()` must independently return `P11 / PAUSE_OFF`; any missing evidence, elapsed budget, unapproved alternative, telemetry mismatch, transition or contradictory context is rejected.

The **existing DESULF stage owner** in `runtime/charge/runtime/recovery_scaffold.py` consumes the request, behind earlier unsafe-signal and finite-stage decision gates. The only permitted effect is the existing `apply_stop_and_diagnose()` terminal OFF request, recorded as `desulfation_p11_diagnostic_off_review / TARGET_UNESTABLISHED`. The stage becomes DONE and cannot autonomously re-energize or continue after the OFF request. Native physical OFF proof remains the existing ExecutionPort/Safety owner's responsibility; a generated OFF action is **not** physical OFF evidence. No arbitrary U/I alternative, new executor, timer, observer, lock, setpoint, restart path, or automatic re-admission.

## Explicit scope limits

This provides a source-level **reviewed terminal diagnostic OFF execution route**, not a full resumable P11 diagnostic pause. There is deliberately **no production UI/review provider** that can generate a qualifying `P11DiagnosticPauseRequest` yet. The scientific numeric-domain START guard `numeric_domain_budget_not_executable` remains in effect; the system may not start an unbounded research intervention just because this safe OFF endpoint exists. Connecting a real operator/review producer requires separately executable conservative budget accounting and independent OFF readback. The code must not be presented as complete P11, experimental recovery effectiveness or live deployment.

## Evidence

Focused synthetic main-DESULF, research priority, P09 and P04 cohort: **67 tests PASS, 87 subtests PASS**, exit 0. Test covers reviewed exact P11 request entering the actual owner and its terminal OFF action, and rejects mismatched review/session/timestamp/Native data, missing independent reason, noncomparable windows and exhausted budgets. No node104, firmware, physical RD6018, external output or setpoint touched.
