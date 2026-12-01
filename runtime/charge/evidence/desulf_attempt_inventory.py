"""Reconcile current reviewed DESULF choices against the only durable ledger.

This is inventory, not a physical permit. A consumed attempt remains consumed
across a process restart and even when its physical OFF is unresolved.
No OFF receipt is generated, no new persistence or clock is introduced.
"""
from __future__ import annotations

from dataclasses import dataclass

from runtime.charge.strategy.recovery_budget_ledger import BudgetLedger
from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan
from runtime.charge.strategy.recovery_method_policy import ReviewedAlternative
from runtime.charge.evidence.reviewed_desulf_alternatives import (
    validate_reviewed_desulf_alternatives,
)


@dataclass(frozen=True)
class DesulfAttemptInventory:
    status: str
    reason: str
    reviewed_ids: tuple[str, ...] = ()
    spent_ids: tuple[str, ...] = ()
    unspent_ids: tuple[str, ...] = ()
    verified_off_ids: tuple[str, ...] = ()
    pending_ids: tuple[str, ...] = ()
    independently_comparable_rest: bool = False
    next_numeric_exposure_authorized: bool = False
    may_actuate: bool = False


def reconcile_desulf_attempts(
    ledger: BudgetLedger,
    plan: ReviewedBudgetPlan,
    alternatives: tuple[ReviewedAlternative, ...],
    *,
    method_reference: str,
    domain,
    p11_reference: str,
) -> DesulfAttemptInventory:
    """Fail closed on mismatched attempt identity, phase, OFF, or journal.

    All desulfation entries must be in the reviewed alternative inventory.
    Other canonical stages may spend their own budget, but cannot reuse a
    DESULF alternative ID. Every settled entry needs already validated
    canonical ledger settlement (including typed OFF proof for reviewed
    journals) to be considered closed. Closed does NOT prove isolated REST.
    """
    def hold(reason, reviewed=(), spent=(), pending=()):
        return DesulfAttemptInventory(
            "HOLD",reason,tuple(reviewed),tuple(spent),
            tuple(i for i in reviewed if i not in spent),
            (),tuple(pending))
    if not isinstance(ledger,BudgetLedger) or not isinstance(plan,ReviewedBudgetPlan):
        return hold("typed_reviewed_ledger_required")
    try:
        validate_reviewed_desulf_alternatives(
            alternatives,method_reference=method_reference,
            domain=domain,plan=plan,p11_reference=p11_reference)
    except (ValueError,TypeError,AttributeError):
        return hold("desulf_alternative_review_invalid")
    reviewed=tuple(a.alternative_id for a in alternatives)
    ids=set(reviewed)
    desulf_phases=set(plan.desulfation_phase_ids)
    if (ledger.plan!=plan.bind(ledger.plan.identity)
            or ledger.reviewed is not True
            or ledger.plan.mixed is not None
            or ledger.invalid_reason is not None
            or ledger.retirement is not None or ledger.halt is not None):
        return hold("desulf_budget_not_current",reviewed)
    spent=[]
    verified=[]
    pending=[]
    for entry in ledger.entries:
        reservation=entry.reservation
        is_desulf=reservation.phase_id in desulf_phases
        if is_desulf != (reservation.operation_id in ids):
            return hold("desulf_operation_phase_or_review_mismatch",
                        reviewed,spent,pending)
        if not is_desulf:
            if entry.settlement is None:
                pending.append(reservation.operation_id)
            elif (entry.settlement.operation_id!=reservation.operation_id
                    or entry.settlement.verified_off is not True
                    or not entry.settlement.evidence_reference.strip()):
                return hold("other_phase_off_settlement_invalid",
                            reviewed,spent,pending)
            continue
        if reservation.operation_id in spent:
            return hold("desulf_operation_replayed",reviewed,spent,pending)
        spent.append(reservation.operation_id)
        if entry.settlement is None:
            pending.append(reservation.operation_id)
        elif (entry.settlement.operation_id!=reservation.operation_id
              or entry.settlement.verified_off is not True
              or not entry.settlement.evidence_reference.strip()
              or entry.settlement.receipt_key is None
              or entry.settlement.request_started_elapsed_s is None
              or entry.settlement.at is None):
            return hold("desulf_off_settlement_unqualified",
                        reviewed,spent,pending)
        else:
            verified.append(reservation.operation_id)
    if pending or ledger.pending is not None:
        return DesulfAttemptInventory(
            "HOLD","prior_exposure_pending_no_new_attempt",
            reviewed,tuple(spent),tuple(i for i in reviewed if i not in spent),
            tuple(verified),tuple(pending),
        )
    return DesulfAttemptInventory(
        "REVIEWED_ONLY",
        ("prior_desulf_physically_off_rest_still_unqualified"
         if spent else "reviewed_desulf_attempts_not_executed"),
        reviewed,tuple(spent),tuple(i for i in reviewed if i not in spent),
        tuple(verified),
    )


__all__=["DesulfAttemptInventory","reconcile_desulf_attempts"]
