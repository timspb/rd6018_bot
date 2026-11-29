"""D12.10 P01-P12: research method decisions, not a charger or analyzer."""
from __future__ import annotations
from dataclasses import dataclass
import math
from runtime.charge.strategy.desulfation import (
    DesulfationAction, DesulfationDecision, DesulfationTarget,
    ResearchDesulfationDecision,
)
from runtime.charge.strategy.recovery_budget import RecoveryBudgetPair
from runtime.charge.evidence.service_assessment import FunctionalResult, FunctionalAssessment, UsefulEffect


@dataclass(frozen=True)
class ReviewedAlternative:
    alternative_id: str
    target: DesulfationTarget | None
    evidence_reference: str


@dataclass(frozen=True)
class RecoveryMethodContext:
    budgets: RecoveryBudgetPair
    result: FunctionalResult
    operation_reviewed: bool
    phase_complete: bool
    comparable_window: bool | None
    transition_active: bool
    cc_working_boundary: bool
    alternatives: tuple[ReviewedAlternative, ...] = ()
    selected_alternative_id: str | None = None
    independent_reason: str = ""
    assessment_complete: bool = False


def decide_research_operation(domain, exposure, *, context=None, budget_window=None,
                              proposed_target=None, proposal_evidence=None):
    """One priority table; candidate targets are pre-reviewed alternatives.

    Caller supplies independent measurements/assessment and finite limits.
    No scalar current or voltage derivative proves functional effect.
    Single-window legacy inputs cannot authorize a research operation.
    """
    def stop(rule,reason):
        return ResearchDesulfationDecision(DesulfationDecision(
            DesulfationAction.STOP_AND_DIAGNOSE,reason),rule=rule)
    def observe(rule,reason,target=None):
        return ResearchDesulfationDecision(DesulfationDecision(
            DesulfationAction.CONTINUE,reason),target,rule)
    def finish(rule,reason,action=DesulfationAction.REASSESS_OFF):
        return ResearchDesulfationDecision(DesulfationDecision(action,reason),rule=rule)
    def numeric(x):
        return type(x) in (int,float) and math.isfinite(x)
    try:
        if exposure.safe is not True:
            return stop("P01","desulfation_safety_stop")
        v,i = exposure.confirmed_target.voltage_v,exposure.confirmed_target.current_a
        electrical = (exposure.actual_voltage_v,exposure.actual_current_a,v,i)
        if all(numeric(x) for x in electrical) and (
                max(exposure.actual_voltage_v,v)>domain.max_voltage_v
                or max(exposure.actual_current_a,i)>domain.max_current_a):
            return stop("P01","desulfation_safety_stop")
        if (exposure.valid is not True or exposure.mode not in {"CC","CV"}
                or any(not numeric(x) or x<0 for x in
                       (*electrical,exposure.active_s,exposure.ah,exposure.wh))
                or min(v,i)<=0):
            return stop("P02","desulfation_data_invalid")
        if not isinstance(context,RecoveryMethodContext) or not isinstance(context.budgets,RecoveryBudgetPair):
            return stop("P02","desulfation_data_invalid")
        phase,program=context.budgets.phase,context.budgets.program
        if phase.domain != domain:
            return stop("P02","desulfation_data_invalid")
        assessments=context.budgets.assess()
        if any(a.reason=="desulfation_safety_stop" for a in assessments):
            return stop("P01","desulfation_safety_stop")
        for scope,a in zip((phase,program),assessments):
            if a.charged_upper_s is None:
                return stop("P02","desulfation_data_invalid")
            w=scope.exposure
            if max(exposure.actual_voltage_v,v)>w.enforced_voltage_upper_v or max(exposure.actual_current_a,i)>w.enforced_current_upper_a:
                return stop("P01","desulfation_safety_stop")
        if (program.exposure.potential_on_upper_s < phase.exposure.potential_on_upper_s
                or program.elapsed_wall_upper_s < phase.elapsed_wall_upper_s
                or program.reserved_attempts < phase.reserved_attempts
                or program.additional_attempts < phase.additional_attempts
                or program.next_wall_through_off_upper_s < phase.next_wall_through_off_upper_s
                or program.exposure.next_window_through_off_upper_s < phase.exposure.next_window_through_off_upper_s
                or any(getattr(assessments[0],k)>getattr(assessments[1],k)
                       for k in ("charged_upper_ah","charged_upper_wh"))):
            return stop("P02","desulfation_data_invalid")
        if (exposure.active_s>assessments[0].charged_upper_s
                or exposure.ah>assessments[0].charged_upper_ah
                or exposure.wh>assessments[0].charged_upper_wh):
            return stop("P02","desulfation_data_invalid")
        if (not isinstance(context.result,FunctionalResult)
                or any(type(x) is not bool for x in (context.operation_reviewed,
                       context.phase_complete,context.transition_active,
                       context.cc_working_boundary,context.assessment_complete))
                or (context.comparable_window is not None and type(context.comparable_window) is not bool)):
            return stop("P02","desulfation_data_invalid")
        if (any(not a.can_continue for a in assessments)
                or exposure.active_s>=domain.max_active_s
                or exposure.ah>=domain.max_ah or exposure.wh>=domain.max_wh):
            return stop("P03","desulfation_budget_exhausted")
        if context.result.function is FunctionalAssessment.ADEQUATE:
            return finish("P04","desulfation_function_adequate",DesulfationAction.COMPLETE_PROGRAM)
        if not context.operation_reviewed:
            return stop("P05","desulfation_review_required")
        if context.phase_complete and context.result.effect is UsefulEffect.UNKNOWN:
            return finish("P06","desulfation_phase_complete_effect_unknown")
        if context.result.effect in {UsefulEffect.INSUFFICIENT,UsefulEffect.WORSENED}:
            return stop("P07","desulfation_response_unestablished")
        if context.transition_active or context.comparable_window is not True:
            if context.phase_complete:
                return finish("P06","desulfation_phase_complete_reassess")
            return observe("P08","desulfation_observe_existing_phase")
        alternative=None
        if context.selected_alternative_id is not None:
            matches=[a for a in context.alternatives if a.alternative_id==context.selected_alternative_id]
            if len(matches)!=1:
                return stop("P05","desulfation_review_required")
            alternative=matches[0]
            if not isinstance(alternative.evidence_reference,str) or not alternative.evidence_reference.strip():
                return stop("P05","desulfation_review_required")
            target=alternative.target
            if target is not None:
                if (any(not numeric(x) or x<=0 for x in (target.voltage_v,target.current_a))
                        or any(target.voltage_v>d.max_voltage_v or target.current_a>d.max_current_a
                               for d in (phase.domain,program.domain))
                        or any(target.voltage_v>w.enforced_voltage_upper_v or target.current_a>w.enforced_current_upper_a
                               for w in (phase.exposure,program.exposure))):
                    return stop("P01","desulfation_safety_stop")
                if (not context.phase_complete and exposure.mode=="CC" and context.cc_working_boundary
                        and target.current_a<i and target.voltage_v<=v):
                    return observe("P09","desulfation_candidate_lower_current",target)
        # An old free-form target or reference is not a reviewed alternative.
        if proposed_target is not None or proposal_evidence is not None:
            return stop("P05","desulfation_review_required")
        independent=isinstance(context.independent_reason,str) and bool(context.independent_reason.strip())
        if exposure.mode=="CV" and not independent and not context.phase_complete and not context.assessment_complete:
            return observe("P10","desulfation_observe_existing_phase")
        if alternative is not None and independent and not context.phase_complete:
            if alternative.target is None:
                return finish("P11","desulfation_candidate_diagnostic_pause",DesulfationAction.PAUSE_OFF)
            return observe("P11","desulfation_candidate_alternative",alternative.target)
        if context.phase_complete or context.assessment_complete:
            return stop("P12","desulfation_review_required")
        return observe("P08","desulfation_observe_existing_phase")
    except (AttributeError,TypeError,ValueError,OverflowError):
        return stop("P02","desulfation_data_invalid")
