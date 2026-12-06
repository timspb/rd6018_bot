"""D08 outcome ? meaningful post-service action for the existing HMI.

Uses an independent completed before/after functional comparison; unlike
charge Ah, voltage and CV tail it can support a qualified functional change.
Advice only: no new charge profile, threshold or START permission.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from runtime.charge.evidence.functional_comparison import FunctionalComparisonAssessment
from runtime.charge.evidence.service_assessment import FunctionalAssessment, UsefulEffect


class ServiceNextAction(str, Enum):
    REPEAT_MATCHED_MEASUREMENT = "REPEAT_MATCHED_MEASUREMENT"
    STOP_METHOD_AND_REVIEW = "STOP_METHOD_AND_REVIEW"
    REVIEW_UNPRODUCTIVE_METHOD = "REVIEW_UNPRODUCTIVE_METHOD"
    ASSESS_OPERATIONAL_FITNESS = "ASSESS_OPERATIONAL_FITNESS"
    REVIEW_OTHER_METHOD = "REVIEW_OTHER_METHOD"
    CONFIRM_USEFUL_FUNCTION = "CONFIRM_USEFUL_FUNCTION"
    COLLECT_COMPARABLE_EVIDENCE = "COLLECT_COMPARABLE_EVIDENCE"


@dataclass(frozen=True)
class PostServiceRecommendation:
    next_action: ServiceNextAction
    reason: str
    functional_status: str
    effect: str
    effect_causality_established: bool = False

    def metadata(self):
        return {
            "next_action": self.next_action.value,
            "reason": self.reason,
            "functional_status": self.functional_status,
            "effect": self.effect,
            "effect_causality_established": False,
            "may_start_charge": False,
        }


def recommend_after_service(result: FunctionalComparisonAssessment) -> PostServiceRecommendation:
    """Explicit next diagnostic task; not a new battery state/authority."""
    if not isinstance(result,FunctionalComparisonAssessment):
        raise ValueError("functional_comparison_assessment_required")
    functional=result.functional
    if not result.comparable:
        return PostServiceRecommendation(
            ServiceNextAction.REPEAT_MATCHED_MEASUREMENT,
            result.reason,FunctionalAssessment.UNKNOWN.value,UsefulEffect.UNKNOWN.value)
    function=functional.function
    effect=functional.effect
    if effect is UsefulEffect.WORSENED:
        action=ServiceNextAction.STOP_METHOD_AND_REVIEW
        reason="matched_function_worsened_stop_this_treatment"
    elif function is FunctionalAssessment.ADEQUATE:
        # Operational sufficiency is the service objective. A marginal
        # incremental gain must not trigger another recovery treatment when
        # an independent matched protocol already proves adequate function.
        # Ordinary charge need and dangerous defects remain separate owners.
        action=ServiceNextAction.ASSESS_OPERATIONAL_FITNESS
        reason="independent_function_adequate_confirm_safety_and_application"
    elif effect is UsefulEffect.INSUFFICIENT:
        action=ServiceNextAction.REVIEW_UNPRODUCTIVE_METHOD
        reason="gain_below_reviewed_meaningful_threshold"
    elif function is FunctionalAssessment.INSUFFICIENT:
        action=ServiceNextAction.REVIEW_OTHER_METHOD
        reason="functional_target_not_reached_no_auto_escalation"
    elif effect is UsefulEffect.SUPPORTED:
        action=ServiceNextAction.CONFIRM_USEFUL_FUNCTION
        reason="gain_supported_but_operational_function_unknown"
    else:
        action=ServiceNextAction.COLLECT_COMPARABLE_EVIDENCE
        reason="change_or_operational_result_not_established"
    return PostServiceRecommendation(action,reason,function.value,effect.value)


__all__=["ServiceNextAction","PostServiceRecommendation","recommend_after_service"]
