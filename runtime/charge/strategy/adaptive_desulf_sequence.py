"""D12.10 adaptive DESULF: sequence only pre-reviewed research operations.

This planner is pure. The single canonical P01-P12 policy remains the decision
owner; the existing budget ledger is the sole durable attempt history.
Nothing here writes U/I, starts a charger, asserts an OFF receipt, or grants
physical containment. All positive examples require synthetic or independently
qualified caller-supplied bounds and evidence.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from typing import Any

from runtime.charge.strategy.desulfation import (
    DesulfationAction, DesulfationExposure, DesulfationResearchDomain,
    ResearchDesulfationDecision,
)
from runtime.charge.strategy.recovery_budget_ledger import BudgetLedger
from runtime.charge.strategy.recovery_method_policy import (
    RecoveryMethodContext, ReviewedAlternative, decide_research_operation,
)


class AdaptiveDisposition(str, Enum):
    OBSERVE = "OBSERVE"
    CANDIDATE = "CANDIDATE"
    REST_OFF = "REST_OFF"
    REASSESS_OFF = "REASSESS_OFF"
    FINISHED = "FINISHED"
    STOP = "STOP"


@dataclass(frozen=True)
class AdaptiveSequenceDecision:
    disposition: AdaptiveDisposition
    rule: str
    reason: str
    alternative_id: str | None = None
    target_voltage_v: float | None = None
    target_current_a: float | None = None
    may_actuate: bool = False

    def metadata(self) -> dict[str, Any]:
        return {
            "disposition": self.disposition.value,
            "rule": self.rule,
            "reason": self.reason,
            "alternative_id": self.alternative_id,
            "target_voltage_v": self.target_voltage_v,
            "target_current_a": self.target_current_a,
            "may_actuate": False,
            "budget_owner": "existing_recovery_budget_ledger",
        }


def choose_adaptive_desulf_operation(
    domain: DesulfationResearchDomain,
    exposure: DesulfationExposure,
    *, context: RecoveryMethodContext,
    ledger: BudgetLedger,
    independent_rest_comparable: bool = False,
) -> AdaptiveSequenceDecision:
    """Select only an unused reviewed alternative; never reserve or dispatch.

    Operation IDs in the one existing ledger are the durable high-water mark;
    used IDs stay spent after OFF and restart. Multiple alternatives are
    ordered by reviewed tuple order, NOT by maximizing I, U or dI/dt.
    A prior verified OFF does not imply isolated, comparable relaxation.
    A pending/invalid ledger cannot produce a positive candidate. All P01-P12
    priorities are evaluated by the existing research policy first.
    """
    def make(kind: AdaptiveDisposition, rule: str, reason: str,
             alt: ReviewedAlternative | None = None,
             decision: ResearchDesulfationDecision | None = None):
        target=decision.target if decision is not None else None
        return AdaptiveSequenceDecision(kind,rule,reason,
            alternative_id=alt.alternative_id if alt is not None else None,
            target_voltage_v=target.voltage_v if target is not None else None,
            target_current_a=target.current_a if target is not None else None)

    if (not isinstance(context,RecoveryMethodContext)
            or not isinstance(ledger,BudgetLedger)
            or type(independent_rest_comparable) is not bool):
        return make(AdaptiveDisposition.STOP,"P02","invalid_adaptive_sequence_source")
    if (ledger.plan.mixed is not None or ledger.retirement is not None
            or ledger.halt is not None or ledger.invalid_reason is not None
            or ledger.pending is not None):
        return make(AdaptiveDisposition.STOP,"P03","budget_not_available_for_next_operation")
    if (ledger.plan.identity.recipe_scope.startswith("native:")
            and not ledger.reviewed):
        # An unreviewed ledger must never impersonate a reviewed Native
        # runtime. Simulators use explicit step-scoped synthetic identity.
        return make(AdaptiveDisposition.STOP,"P05","native_reviewed_budget_required")
    used={entry.reservation.operation_id for entry in ledger.entries}
    # First evaluate safety, function, budget and method completion using the
    # same canonical policy WITHOUT giving it a candidate to select. Its
    # top-priority terminal/hold decisions must win over any alternative.
    base=replace(context,alternatives=(),selected_alternative_id=None)
    governing=decide_research_operation(domain,exposure,context=base)
    action=governing.decision.action
    if action is DesulfationAction.STOP_AND_DIAGNOSE:
        return make(AdaptiveDisposition.STOP,governing.rule,governing.decision.reason)
    if action is DesulfationAction.COMPLETE_PROGRAM:
        return make(AdaptiveDisposition.FINISHED,governing.rule,governing.decision.reason)
    if action is DesulfationAction.REASSESS_OFF:
        return make(AdaptiveDisposition.REASSESS_OFF,governing.rule,governing.decision.reason)
    # P04 and P06 precede candidate availability: a sufficient function or
    # completed phase must never be treated as a reason to require another
    # optional intervention just because its reviewed list is empty.
    if (not context.alternatives or any(
            not isinstance(a,ReviewedAlternative)
            or not isinstance(a.alternative_id,str)
            or not a.alternative_id.strip()
            or not isinstance(a.evidence_reference,str)
            or not a.evidence_reference.strip() for a in context.alternatives)
            or len({a.alternative_id for a in context.alternatives})!=len(context.alternatives)):
        return make(AdaptiveDisposition.STOP,"P05","reviewed_alternatives_missing_or_duplicated")
    if context.transition_active or context.comparable_window is not True:
        return make(AdaptiveDisposition.OBSERVE,governing.rule,governing.decision.reason)
    # The first exposure can be selected by a qualified research window.
    # Subsequent exposures need independent, comparable rest evidence too.
    if (used.intersection(a.alternative_id for a in context.alternatives)
            and independent_rest_comparable is not True):
        return make(AdaptiveDisposition.REASSESS_OFF,"P08",
                    "repeat_exposure_requires_independently_comparable_rest")
    for alt in context.alternatives:
        if alt.alternative_id in used:
            continue
        candidate_context=replace(context,alternatives=(alt,),
                                  selected_alternative_id=alt.alternative_id)
        decision=decide_research_operation(domain,exposure,context=candidate_context)
        if decision.decision.action is DesulfationAction.STOP_AND_DIAGNOSE:
            return make(AdaptiveDisposition.STOP,decision.rule,decision.decision.reason)
        if decision.rule == "P09" and decision.target is not None:
            return make(AdaptiveDisposition.CANDIDATE,decision.rule,
                        decision.decision.reason,alt,decision)
        if (decision.rule == "P11"
                and decision.decision.action is DesulfationAction.PAUSE_OFF
                and decision.target is None):
            return make(AdaptiveDisposition.REST_OFF,decision.rule,
                        decision.decision.reason,alt,decision)
        if decision.rule == "P11" and decision.target is not None:
            return make(AdaptiveDisposition.CANDIDATE,decision.rule,
                        decision.decision.reason,alt,decision)
    return make(AdaptiveDisposition.STOP,"P12",
                "reviewed_alternatives_exhausted_no_automatic_repeat")


__all__=["AdaptiveDisposition","AdaptiveSequenceDecision",
         "choose_adaptive_desulf_operation"]
