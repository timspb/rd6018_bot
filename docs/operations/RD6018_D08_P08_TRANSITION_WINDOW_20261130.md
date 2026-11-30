# RD6018 / D08 — P08 interrupted Native windows, 2026-11-30

Research source: `E:/CODEX/Pb-Research/PRACTICAL_RECOVERY_METHODS.md`, D12.10 P08–P11. P08 says a transition or uncomparable measurement window cannot justify changing U/I or declaring a plateau, but a known interruption alone is not a hazardous fault when existing independent physical Safety and finite budgets remain valid.

Functional correction in `runtime.charge.strategy.desulf_workpoint.decide_lower_current`: a **valid, fresh Native sample explicitly marked `interrupted=True`** now yields `HOLD / p08_transition_observe_no_adaptation`. It does not propose a current reduction or extra voltage, nor request premature diagnostic termination. The existing DESULF stage clock and physical safety owner continue. Missing/invalid/stale Native evidence remains `p09_native_window_unqualified` and continues to be treated fail-closed by the existing stage owner; an interruption is not permission to ignore mandatory telemetry. No new timers, window thresholds, owner, or alternate executor.

Scope: P08/P09 boundary correction, **not** completed P11 physically confirmed diagnostic OFF pause with reviewed independent reason and bounded continuation. No numeric recovery envelope enabled. Tests check both interrupted-valid and unqualified-source cases plus the existing physical `ExecutionPort` P09 path. No hardware operation.
