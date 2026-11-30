# RD6018 / D08 — P11 reviewed diagnostic OFF: durable source binding

Date: 2026-11-30. Research: `E:/CODEX/Pb-Research/PRACTICAL_RECOVERY_METHODS.md`, D12.10 P11 and integration D12.11; inherited source head `c21f8909`.

## Implementation

`ServiceReviewEvidence.p11_diagnostic_off_reference` is an optional, explicitly reviewed reference stored in **the existing append-only battery-service-review registry**. It defaults to empty for all historical reviews and is rejected unless a typed reviewed DESULF domain, complete reviewed budget, and independent method reference already exist. Existing JSON persistence and deserialization round-trip the new field; no parallel database or new writer.

`application/p11_review_source.py` is a distinct source-binding module, not an execution or analysis owner. For an explicitly pending terminal P11 request, it independently fetches the latest existing service review and the existing SQLite budget journal. It validates the exact pinned native recipe digest, session, battery, scope, review identity/current revision, single reviewed OFF alternative with matching independent reason, matching complete program/phase plan, active reviewed DESULF reservation and nonretired/nonhalted ledger. Claimed cumulative reserve/attempt coverage cannot be less than the durable journal. The result is a short-lived `P11ReviewPermit` and **does not authorize START or ON**.

The existing `application/charge_session_tick.py` obtains a fresh permit **only when a caller has already supplied a P11 request** and the current Native sample is valid. Permit is cleared on every stage tick; the original DESULF owner consumes only the permit for that same request, then reruns the original exact-tick Native/P11 scientific decision and uses its existing terminal STOP/OFF path. Raw memory-only `host._p11_diagnostic_pause_request` alone now cannot trigger P11. Physical OFF still requires the existing ExecutionPort post-command Native R18 proof; no autonomous resume, profile escalation, timer or alternative actuator was introduced. Independent safety gates precede this optional decision.

## Actual operational boundary

The existing `native_budget_phase_coverage_unestablished` and `numeric_domain_budget_not_executable` START refusals **remain active**: the necessary physical upper-bound and full native stage coverage producers do not yet exist. There is also **no production operator UI that creates the P11 request / review budget**. This implementation connects the previously unconstrained in-memory request to authoritative durable sources; it does not claim complete actionable P11 on the real charger. Do not bypass these constraints or infer fresh physical OFF from test-model callbacks.

Source and synthetic full-stack/Native regression cohort: **110 pytest PASS, 127 subtests PASS**; includes genuine isolated SQLite service-review roundtrip, mock current ledger/review revision binding, real DESULF stage-owner P11 effect and virtual RD6018 Native OFF tests. Physical node104, ESP and RD6018 unchanged.

## Post-command physical witness in existing operator history

`ExecutionPort.execute_controller_actions` now passes through the **actual** `VerifiedOffEvidence.transaction_id` as `p11_off_evidence_id` only after a fresh post-OFF Native R18 proof; an ACK-only or missing callback returns None. The existing `application.controller_action_execution` writes `P11_DIAGNOSTIC_OFF_CONFIRMED | witness=execution-port-off:<id>` via its **existing** `log_event` callback *after* verifying both the typed receipt and expected owner-issued witness prefix. On an uncertain OFF, the prior containment/quarantine failure path remains, and **no positive event is emitted**. This event describes a verified Output OFF, not a fully performed post-OFF diagnostic or recovered battery function. No new journal/database or execution port.

Virtual RD FC06 R18 and callback tests now cover the full existing `controller_action_execution` application route: exactly one post-proof event, zero events on an ACK with no newer Native callback, and quarantine. Expanded focused cohort: **126 PASS / 127 subtests PASS**, 0 failures, including FullStackVirtual, physical-executor dryrun and source review/ledger acceptance. No physical node104 or RD6018 actions.
