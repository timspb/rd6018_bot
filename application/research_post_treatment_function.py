"""D34.40 — independently reviewed D11 outcome inside the ORIGINAL D18 graph.

No new estimator, data source, event store, actuator, approval service or
START. The pre-existing reviewed matched-function comparison is consumed
only after a real original R01/R02/MIX treatment, original R18 OFF and a
qualified D18 REST. An UNKNOWN result never becomes "no effect".
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite

from runtime.discharge.sequence import SequenceCursor


@dataclass(frozen=True)
class PostTreatmentDecision:
    outcome: str
    reason: str
    review_id: int | None
    treatment_stage: str
    treatment_reference: str
    next_action: str = ""
    functional_status: str = "UNKNOWN"
    effect: str = "unknown"

    def to_document(self):
        return {
            "outcome":self.outcome,"reason":self.reason,
            "review_id":self.review_id,
            "treatment_stage":self.treatment_stage,
            "treatment_reference":self.treatment_reference,
            "next_action":self.next_action,
            "functional_status":self.functional_status,
            "effect":self.effect,
            "source":"original_post_treatment_D11",
            "actuator_grant":False,
            "chemical_restoration_proven":False,
            "treatment_causality_proven":False,
        }


def _verified_original_treatment(program,history,*,stage_id,session_id):
    """Only original D18 physically retired treatment, never timer completion."""
    if not isinstance(history,tuple) or len(history)<2:
        return None
    stages={item["id"]:item for item in program["stages"]}
    stage=stages.get(stage_id)
    event=history[-2]
    if (stage is None or event.get("stage")!=stage_id
            or event.get("visit")!=1
            or event.get("outcome") not in (
                "COMPLETED","GOAL_REACHED","PLANNED_DOSE")):
        return None
    operation=stage["operation"]
    observed=event.get("observed")
    if not isinstance(observed,Mapping):
        return None
    if (operation=="desulf" or operation=="step"
            and stage.get("recovery_method")=="R01"):
        kind=("model_r01" if stage.get("recovery_method")=="R01"
              else "model_desulf")
        result=observed.get(kind)
        binding=program.get("bindings",{}).get(stage_id)
        if (not isinstance(result,Mapping)
                or not isinstance(binding,Mapping)
                or result.get("session_id")!=session_id
                or result.get("battery_id")!=program["battery_id"]
                or result.get("stage_id")!=stage_id
                or result.get("method_reference")!=stage.get("method_reference")
                or result.get("recipe_digest")!=binding.get("digest")
                or not isinstance(result.get("review_id"),int)
                or result.get("physical_off_witness")!=
                   event.get("verified_off_reference")
                or not isinstance(event.get("verified_off_reference"),str)
                or not event["verified_off_reference"].startswith(
                    "execution-port-off:")
                or not isinstance(result.get("budget_retirement_reference"),str)
                or not result["budget_retirement_reference"]
                or not isinstance(result.get("completed_phases"),list)
                or not result["completed_phases"]
                or result.get("chemical_effect_qualified") is not False):
            return None
        return result["budget_retirement_reference"]
    if operation=="mix":
        result=observed.get("model_mix")
        if (not isinstance(result,Mapping)
                or result.get("session_id")!=session_id
                or result.get("battery_id")!=program["battery_id"]
                or result.get("mix_stage_id")!=stage_id
                or result.get("method_reference")!=stage["method_reference"]
                or not isinstance(result.get("independent_mix_off_witness"),str)
                or not result["independent_mix_off_witness"].startswith(
                    "execution-port-off:")):
            return None
        return result["independent_mix_off_witness"]
    return None


async def assess_original_post_treatment_function(*,program,cursor,
                                                  analysis_stage,session_id,
                                                  now_wall_s):
    from pb_domain import ChargeIntent
    from battery_registry import latest_service_review
    from application.research_service_functional_outcome import (
        independent_d11_function,
    )
    from runtime.charge.evidence.functional_comparison import (
        assess_functional_comparison,
    )
    from runtime.charge.evidence.post_service_recommendation import (
        recommend_after_service,ServiceNextAction,
    )
    from runtime.charge.evidence.service_assessment import FunctionalAssessment
    from runtime.charge.programs.research_postload_passive import (
        original_postload_passive_visit,
    )

    config=analysis_stage["method_profile"]["document"]
    stage_id=config["treatment_stage_id"]
    scope=config["review_scope"]
    if (not isinstance(cursor,SequenceCursor)
            or cursor.halted
            or cursor.plan.battery_id!=program["battery_id"]
            or cursor.position>=len(cursor.plan.steps)
            or cursor.plan.steps[cursor.position].reference!=analysis_stage["id"]
            or type(now_wall_s) not in (int,float) or not isfinite(now_wall_s)
            or now_wall_s<=0
            or not isinstance(session_id,str) or not session_id
            or not isinstance(scope,str) or not scope):
        raise ValueError("unbound original post-treatment D11 cursor")
    history=cursor.research_stage_history
    treatment=_verified_original_treatment(
        program,history,stage_id=stage_id,session_id=session_id)
    rest=history[-1] if history else None
    rested=next((x for x in program["stages"]
                 if x["id"]==rest.get("stage")),None) if isinstance(rest,Mapping) else None
    if (treatment is None or rested is None or rested["operation"]!="rest"
            or history[-2].get("next_stage")!=rested["id"]
            or rest.get("next_stage")!=analysis_stage["id"]
            or not original_postload_passive_visit(
                rest,stage=rested,visit=1,session_id=session_id,
                battery_id=program["battery_id"])):
        raise ValueError("original intervention terminal/REST not qualified")
    unknown=lambda reason,review_id=None:PostTreatmentDecision(
        "COMPLETED",reason,review_id,stage_id,treatment)
    try:
        review=await latest_service_review(
            program["battery_id"],intent=ChargeIntent.DIAGNOSTIC,
            recipe_scope=scope)
    except (ValueError,TypeError,KeyError,OSError):
        review=None
    if (review is None or review.current is not True
            or review.identity.battery_id!=program["battery_id"]
            or review.intent is not ChargeIntent.DIAGNOSTIC
            or review.recipe_scope!=scope
            or type(review.reviewed_at) not in (int,float)
            or not isfinite(review.reviewed_at)
            or review.reviewed_at>now_wall_s):
        return unknown("no_current_independent_post_treatment_review")
    ev=review.evidence
    if ev.dangerous_defect is True:
        return PostTreatmentDecision(
            "SAFETY_STOP","independent_dangerous_defect_after_treatment",
            review.review_id,stage_id,treatment)
    if ev.dangerous_defect is not False:
        return unknown("independent_defect_status_unknown",review.review_id)
    pair=ev.functional_comparison
    rest_observed=rest.get("observed")
    rest_at=(rest_observed.get("rest_completed_at_wall_s")
             if isinstance(rest_observed,Mapping) else None)
    if (type(rest_at) not in (int,float) or not isfinite(rest_at)
            or rest_at<=0):
        return unknown("original_rest_completion_time_missing",review.review_id)
    if (pair is None or pair.treatment_reference!=treatment
            or pair.after.measured_at_s<rest_at
            or review.reviewed_at<pair.after.measured_at_s):
        return unknown("matched_post_treatment_measurement_absent",
                       review.review_id)
    checked=independent_d11_function(program,cursor,review)
    if (not checked.get("matched_post_treatment_function")
            or checked.get("status")=="UNKNOWN"):
        return unknown("original_D11_function_not_qualified",review.review_id)
    assessment=assess_functional_comparison(pair)
    recommendation=recommend_after_service(assessment)
    metadata=recommendation.metadata()
    common=dict(review_id=review.review_id,treatment_stage=stage_id,
                treatment_reference=treatment,
                next_action=recommendation.next_action.value,
                functional_status=metadata["functional_status"],
                effect=metadata["effect"])
    if recommendation.next_action is ServiceNextAction.STOP_METHOD_AND_REVIEW:
        return PostTreatmentDecision(
            "METHOD_STOP","independently_reviewed_worsening_stop_method",**common)
    if (checked["status"]==FunctionalAssessment.ADEQUATE.value
            and checked["independent_no_charge_need"]
            and checked["independent_defect_absence"]):
        return PostTreatmentDecision(
            "GOAL_REACHED","independent_adequate_function_after_treatment",**common)
    if (checked["status"]==FunctionalAssessment.INSUFFICIENT.value
            and recommendation.next_action in (
                ServiceNextAction.REVIEW_OTHER_METHOD,
                ServiceNextAction.REVIEW_UNPRODUCTIVE_METHOD)
            and checked["independent_no_charge_need"]):
        # NO_EFFECT is an analytically qualified still-insufficient need,
        # not proof of zero chemical recovery and never an actuator grant.
        return PostTreatmentDecision(
            "NO_EFFECT","independent_insufficiency_review_alternative",**common)
    return PostTreatmentDecision(
        "COMPLETED","function_or_effect_not_sufficient_for_routing",**common)


__all__=["PostTreatmentDecision","assess_original_post_treatment_function"]
