# RD6018 / D08: P09 restart containment — 2026-11-30

## Functional correction

P09 can change the DESULF current setpoint through the existing ExecutionPort, but the post-write workpoint is not yet durably committed to the canonical session snapshot. On a restart, an active DESULF snapshot with a positive pinned P09 boundary/lower-current option therefore requires explicit Native reconciliation. It must not silently auto-restore using the original Iset.

The existing `runtime.charge.session_restore.restore_session` checks the already validated immutable native selection before any controller-state mutation. When the persisted stage is DESULFATION and its P09 alternatives are enabled, automatic restoration is denied with a specific Native-reconciliation reason. No new restore executor, storage, telemetry, lock, scheduler, gate or physical operation was added. Unrelated ordinary MAIN/AGM and inactive P09 recipes retain their current restore behavior. A denied restore is not a claim that the physical RD output is OFF; its status requires independent Native R18 evidence.

## Verification and scope

The real `restore_session` entrypoint was exercised using a persisted synthetic active DESULF document and pinned P09 selection. The test asserts denial before any controller-state mutation, preservation of the file, and an explicit reconciliation reason. Existing restore/guard/native recipe regressions and P09 physical-port tests: **46 passed, 70 subtests passed**, exit 0, on HOME-PC Windows. Node104, ESP and physical RD6018 not touched.

This is conservative fail-closed containment, **not** full parity for automatic restart of adaptive DESULF. Full release will require committing and validating a persistent workpoint together with the canonical stage/session state and fresh Native Iset/R18 reconciliation; P11 remains independent work. No numerical recovery envelope or unreviewed voltages have been enabled. Research ref `504f1d87cba1d8270d016127a923e02c4f27a503` unchanged.
