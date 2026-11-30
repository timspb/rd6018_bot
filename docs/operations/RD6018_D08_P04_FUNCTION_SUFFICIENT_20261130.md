# RD6018 / D08 — functional sufficiency ends DESULF (D12.10/P04)

2026-11-30. Scientific source: `E:/CODEX/Pb-Research/PRACTICAL_RECOVERY_METHODS.md`, D12.10 P04 and D12.11.

The existing `desulf_response_assessment` now recognizes *independently established adequate service function* in the current-session analytical conclusion, only if Native is fresh, output is confirmed ON, the window is comparable and current-session/current-battery identity and exact tick timestamp match. A non-empty independent function reference is mandatory. Unsafe signals are handled first by the existing owner.

When such evidence exists, existing `apply_desulfation_authority_tick` calls the existing `stop_and_diagnose` effect and requests Output OFF. It does not raise U/I, enable MIX, extend the stage or repeat recovery. `FUNCTION_SUFFICIENT` is a distinct terminal reason, **not** electrical `PROFILE_COMPLETE`, recovered capacity, SOC, SOH or proof of physical Output OFF. The actual verified OFF condition still belongs to independent Native R18/ExecutionPort safety paths. Inconclusive/unmatched/old observations continue the original finite stage; no invented function is created by telemetric proxies.

No independent functional measurement provider was invented or activated by this change: functionality is consumed only when the established analytical interface actually supplies a qualified independent result. Existing ordinary charge, AGM, P09 execution and stage budgets unchanged. Synthetic owner integration and pure tests PASS; no real equipment operated. P11 executable diagnostic pauses and alternative U/I still open.

## Adjacent RD-only regression

After the P04 change and the conflicting-evidence precedence fix, seven focused DESULF/source regression modules passed: 70 tests and 59 subtests. Existing full-stack software dryrun, physical-executor dryrun and virtual-device dryrun test modules additionally passed: **35 tests and 15 subtests**, exit 0. This is regression coverage, not a new comprehensive ESP firmware and BOT end-to-end release acceptance; node104 and physical ESP/RD6018 remain untouched.
