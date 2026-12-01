"""Opt-in budget sequencing inside the existing durable recipe owner.

No START grant or physical bound producer. The existing owner must provide
independently established bounds and already-observed typed OFF evidence.
Missing evidence leaves the reservation unresolved/invalid; no extra OFF
command, alternate port, or automatic retry is introduced here.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Callable, Any
from runtime.charge.strategy.recovery_budget_ledger import BudgetIdentity, ElapsedBounds, BudgetHalt
from runtime.charge.evidence.service_assessment import SessionServiceReview
from runtime.charge.strategy.recovery_budget_monitor import check_inflight_budget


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
    observed_off_for: Callable | None
    # Supplied by existing clock/containment owner; no default physical bound.
    monitor_bounds: Callable | None = None
    # Clock owner supplies origin and conservative elapsed at the captured
    # observation time. No default; not a proof of bounded physical OFF.
    off_clock: Callable | None = None

    async def check_tick(self,session):
        from application.recovery_budget_store import read_budget, halt_budget
        if session.identity.session_id!=self.identity.session_id or session.recipe.digest!=self.identity.recipe_digest:
            raise ValueError("budget_runner_identity_mismatch")
        revision,ledger=await read_budget(self.identity)
        if ledger.halt is not None:
            raise ValueError("budget_program_halted")
        try:
            if self.monitor_bounds is None:
                raise ValueError("budget_monitor_bounds_unavailable")
            bounds=self.monitor_bounds()
            if not isinstance(bounds,tuple) or len(bounds)!=2:
                raise ValueError("budget_monitor_bounds_unavailable")
            step=session.state.step
            phase_id=None
            if step is not None and step.step_index<len(session.recipe.steps):
                if session.recipe.steps[step.step_index]["action"]=="set":
                    phase_id=f"step:{step.step_index}"
            check_inflight_budget(ledger,phase_id=phase_id,elapsed=bounds[0],off_upper_s=bounds[1])
        except Exception as exc:
            if ledger.reviewed and ledger.retirement is None:
                # The existing owner contains on this exception. HALT is not
                # OFF evidence and must never erase the pending exposure.
                reason=str(exc) if isinstance(exc,ValueError) else "budget_monitor_unavailable"
                await halt_budget(self.identity,revision,BudgetHalt(reason or "budget_monitor_unavailable"))
            raise

    async def before_set(self, session, state_path):
        from application.recovery_budget_action import reserve_pending_set
        from application.recovery_budget_store import read_budget
        pending=session.state.pending
        if pending is None or pending.operation!="set":
            raise ValueError("budget SET pending required")
        revision,ledger=await read_budget(self.identity)
        if not ledger.reviewed or ledger.halt is not None or ledger.pending is not None or ledger.invalid_reason is not None or ledger.retirement is not None:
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
        # SQLite/fsync can itself consume the remaining time. Recheck after
        # commit, immediately before returning to the existing dispatcher.
        await self.check_tick(session)

    async def retire_if_completed(self, session, action_receipt) -> None:
        """Existing durable recipe owner retires an independently OFF-settled plan.

        A completed recipe is NOT physical retirement until all configured SET
        phases are recorded with valid independent OFF settlements. No new
        hardware permission or refund is created.
        """
        from runtime.charge.strategy.recovery_budget_ledger import ProgramRetirement
        from application.recovery_budget_store import read_budget, retire_budget
        if (session.restored_inactive or not session.state.completed
                or session.state.pending is not None
                or session.identity.session_id != self.identity.session_id
                or session.recipe.digest != self.identity.recipe_digest
                or not action_receipt.verified or not action_receipt.output_off):
            raise ValueError("budget_terminal_off_or_session_unqualified")
        rev,ledger=await read_budget(self.identity)
        # A count of successful OFFs cannot prove full reviewed treatment:
        # require exactly the immutable, ordered SET phase inventory, including
        # deterministic operation IDs. A duplicate attempt in one phase may
        # spend a real budget but can never count as a skipped phase.
        from runtime.charge.programs.recipe_engine import StepDecision, StepState
        from runtime.charge.programs.recipe_dispatch import propose_action
        expected=tuple((f"step:{i}",propose_action(
            session.recipe,StepDecision(
                StepState(session.recipe.digest,i,0.),False,False,
                "set",dict(step["params"]))).action_id)
                for i,step in enumerate(session.recipe.steps)
                if step["action"]=="set")
        actual=tuple((entry.reservation.phase_id,
                      entry.reservation.operation_id) for entry in ledger.entries)
        settlements=tuple(entry.settlement for entry in ledger.entries)
        if (ledger.reviewed is not True or ledger.retirement is not None
                or ledger.pending is not None or ledger.halt is not None
                or ledger.invalid_reason is not None or not expected
                or actual!=expected
                or any(item is None
                       or item.verified_off is not True
                       or not item.receipt_key or not item.evidence_reference
                       or item.operation_id!=expected[i][1]
                       for i,item in enumerate(settlements))
                or len({item.receipt_key for item in settlements}) != len(expected)
                or len({item.evidence_reference for item in settlements}) != len(expected)):
            raise ValueError("budget_unsettled_or_phase_coverage_incomplete")
        last=ledger.entries[-1].settlement
        assert last is not None
        await retire_budget(self.identity,rev,ProgramRetirement(
            "recipe_completed_verified_terminal_off",True,
            last.evidence_reference))

    async def after_off(self, session, action_receipt, *, captured=None):
        from application.recovery_budget_store import read_budget
        from application.recovery_budget_off_evidence import record_budget_off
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
            if ledger.halt is not None:
                raise ValueError("budget_program_halted")
            return
        evidence=None
        if action_receipt.accepted and action_receipt.verified and action_receipt.output_off:
            try:
                if self.off_clock is not None:
                    from application.verified_off_observation import VerifiedOffObservation
                    if isinstance(captured,VerifiedOffObservation):
                        origin,elapsed=self.off_clock(captured.observed_monotonic)
                        evidence=ObservedOff(captured.receipt,captured.native_report,
                            captured.request_started_monotonic,captured.observed_monotonic,origin,elapsed)
                elif self.observed_off_for is not None:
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
        if closed.halt is not None:
            raise ValueError("budget_program_halted")
