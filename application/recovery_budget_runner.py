"""Opt-in budget sequencing inside the existing durable recipe owner.

No START grant or physical bound producer. The existing owner must provide
independently established bounds and already-observed typed OFF evidence.
Missing evidence leaves the reservation unresolved/invalid; no extra OFF
command, alternate port, or automatic retry is introduced here.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Callable, Any
from runtime.charge.strategy.recovery_budget_ledger import BudgetIdentity, ElapsedBounds
from runtime.charge.evidence.service_assessment import SessionServiceReview
from application.recovery_budget_action import reserve_pending_set
from application.recovery_budget_store import read_budget
from application.recovery_budget_off_evidence import record_budget_off


@dataclass(frozen=True)
class StepContainmentBounds:
    elapsed: ElapsedBounds
    through_off_upper_s: float
    enforced_voltage_upper_v: float
    enforced_current_upper_a: float
    bounds_reference: str


@dataclass(frozen=True)
class ObservedOff:
    receipt: Any
    native_report: Any
    request_started_monotonic: float
    observed_monotonic: float
    origin_monotonic: float
    elapsed: ElapsedBounds | None


@dataclass(frozen=True)
class ReviewedRecipeBudget:
    identity: BudgetIdentity
    review: SessionServiceReview
    bounds_for: Callable
    observed_off_for: Callable

    async def before_set(self, session, state_path):
        pending=session.state.pending
        if pending is None or pending.operation!="set":
            raise ValueError("budget SET pending required")
        revision,ledger=await read_budget(self.identity)
        if not ledger.reviewed or ledger.pending is not None or ledger.invalid_reason is not None or ledger.retirement is not None:
            raise ValueError("budget not available for new SET")
        bounds=self.bounds_for(pending)
        if not isinstance(bounds,StepContainmentBounds):
            raise ValueError("independently enforced containment bounds unavailable")
        await reserve_pending_set(session=session,pending=pending,identity=self.identity,
            expected_revision=revision,session_review=self.review,state_path=state_path,
            elapsed=bounds.elapsed,through_off_upper_s=bounds.through_off_upper_s,
            enforced_voltage_upper_v=bounds.enforced_voltage_upper_v,
            enforced_current_upper_a=bounds.enforced_current_upper_a,
            bounds_reference=bounds.bounds_reference)

    async def after_off(self, session, action_receipt):
        # OFF has already been requested using the ordinary port. Never gate
        # containment on a successful DB read, review or timing provider.
        if session.identity.session_id!=self.identity.session_id or session.recipe.digest!=self.identity.recipe_digest:
            raise ValueError("budget OFF identity mismatch")
        revision,ledger=await read_budget(self.identity)
        if not ledger.reviewed or ledger.invalid_reason is not None or ledger.retirement is not None:
            raise ValueError("budget OFF ledger invalid")
        if ledger.pending is None:
            if not (action_receipt.accepted and action_receipt.verified and action_receipt.output_off):
                raise ValueError("recipe OFF not verified")
            return
        evidence=None
        if action_receipt.accepted and action_receipt.verified and action_receipt.output_off:
            try:
                evidence=self.observed_off_for(action_receipt)
            except Exception:
                # Persist UNKNOWN rather than convert an observation failure
                # to a successful settlement.
                evidence=None
        if not isinstance(evidence,ObservedOff):
            evidence=ObservedOff(None,None,0.,0.,0.,None)
        _,closed=await record_budget_off(self.identity,revision,
            operation_id=ledger.pending.operation_id,receipt=evidence.receipt,
            native_report=evidence.native_report,request_started_monotonic=evidence.request_started_monotonic,
            observed_monotonic=evidence.observed_monotonic,origin_monotonic=evidence.origin_monotonic,
            elapsed=evidence.elapsed)
        if closed.invalid_reason is not None:
            raise ValueError(closed.invalid_reason)
