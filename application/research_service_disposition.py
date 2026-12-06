"""D34/D11 source-backed final programme disposition, never an actuator.

The actual D18 cursor and independent D14 comparison are the only sources.
Completing a method is neither functional suitability nor chemical recovery.
UNKNOWN has its own value; no extra capacity cycles or START are authorized.
"""
from __future__ import annotations

from collections.abc import Mapping


def disposition_from_original_history(*,program,cursor,off_proven,
                                      independent_function=None):
    from runtime.discharge.sequence import SequenceCursor
    if (not isinstance(program,Mapping) or not isinstance(cursor,SequenceCursor)
            or cursor.halted or type(off_proven) is not bool
            or off_proven is not True):
        raise ValueError("final disposition requires original D18 and fresh R18 OFF")
    if cursor.position>=len(cursor.plan.steps):
        raise ValueError("disposition must be committed by original D18")
    stage=cursor.plan.steps[cursor.position].reference
    chosen=next((x for x in program.get("stages",())
                 if isinstance(x,Mapping) and x.get("id")==stage),None)
    if chosen is None or chosen.get("operation")!="disposition":
        raise ValueError("current D18 stage is not final disposition")
    history=cursor.research_stage_history
    if not isinstance(history,tuple):
        raise ValueError("original D18 visit history unavailable")

    loads=[]
    interventions=[]
    ordinary_step_visits=[]
    completed_charges=[]
    for event in history:
        if not isinstance(event,Mapping):
            raise ValueError("original D18 visit history malformed")
        method=next((x for x in program["stages"]
                     if x.get("id")==event.get("stage")),None)
        if method is None:
            raise ValueError("D18 event not in original pinned method")
        operation=method["operation"]
        observed=event.get("observed")
        if operation=="capacity" and event.get("outcome")=="COMPLETED":
            if (not isinstance(observed,Mapping)
                    or not isinstance(observed.get("discharge"),Mapping)
                    or observed["discharge"].get("finalized_result")!="FULL_PROTOCOL_RESULT"
                    or observed["discharge"].get("off_proven") is not True):
                raise ValueError("original capacity lacks full physical result")
            loads.append(event)
        if operation in ("native","finish") and event.get("outcome")=="COMPLETED":
            if (isinstance(observed,Mapping)
                    and isinstance(observed.get("full_charge_preparation"),Mapping)):
                completed_charges.append(event["stage"])
        if operation in ("desulf","mix","step"):
            off=event.get("verified_off_reference")
            if operation=="mix":
                off=(observed.get("model_mix") or {}).get(
                    "independent_mix_off_witness") if isinstance(observed,Mapping) else None
            if (event.get("outcome") in ("COMPLETED","GOAL_REACHED","PLANNED_DOSE")
                    and isinstance(off,str) and off.startswith("execution-port-off:")):
                if operation=="step" and method.get("recovery_method")=="R01":
                    source=(observed.get("model_r01")
                            if isinstance(observed,Mapping) else None)
                    if (not isinstance(source,Mapping)
                            or source.get("physical_off_witness")!=off
                            or not source.get("budget_retirement_reference")):
                        raise ValueError("R01 original retired budget/OFF missing")
                    interventions.append(("R01",event["stage"],off))
                elif operation=="step":
                    ordinary_step_visits.append((event["stage"],off))
                else:
                    interventions.append((operation,event["stage"],off))
            else:
                raise ValueError("incomplete original electrical visit cannot support disposition")
    latest=next(((event.get("observed") or {}).get("capacity_comparison")
                for event in reversed(history)
                if isinstance(event.get("observed"),Mapping)
                and isinstance(event["observed"].get("capacity_comparison"),Mapping)),
                None)
    if not isinstance(latest,Mapping):
        comparison="NOT_ASSESSED"
        significance="UNKNOWN"
        route="REVIEW"
        reason="no_independently_reviewed_capacity_effect"
    elif latest.get("status")!="COMPARABLE_REVIEWED":
        comparison="COMPARABILITY_NOT_ESTABLISHED"
        significance="UNKNOWN"
        route="REVIEW"
        reason="capacity_protocol_or_temperature_not_matched"
    else:
        comparison="COMPARABLE_REVIEWED"
        assessed=latest.get("observed_change_assessment")
        significance=(assessed.get("status") if isinstance(assessed,Mapping)
                      else "UNCERTAINTY_OR_CRITERIA_NOT_REVIEWED")
        if significance=="OBSERVED_LOSS_EXCEEDS_REVIEWED_BAND":
            route="STOP_METHOD_AND_REVIEW"
            reason="independent_relevant_measured_capacity_decline"
        elif significance=="OBSERVED_GAIN_EXCEEDS_REVIEWED_BAND":
            route="ASSESS_OPERATIONAL_FUNCTION"
            reason="measured_gain_not_independent_function_or_causality"
        elif significance=="OBSERVED_CHANGE_WITHIN_REVIEWED_EQUIVALENCE_BAND":
            route=("REVIEW_UNPRODUCTIVE_METHOD" if interventions
                   else "ASSESS_OPERATIONAL_FUNCTION")
            reason="reviewed_capacity_change_within_equivalence_band"
        else:
            route="REVIEW"
            reason="capacity_change_uncertainty_or_practical_relevance_unknown"

    from application.research_postload_obligation import (
        original_postload_obligation,
    )
    postload=original_postload_obligation(program,history)
    return_state=postload.status
    last_load_stage=postload.last_full_capacity_stage
    postload_charge=postload.subsequent_model_charge_stage
    function=(independent_function if isinstance(independent_function,Mapping)
              else {})
    from runtime.charge.evidence.service_assessment import FunctionalAssessment
    functional_state=function.get("status")
    if functional_state not in (
            "ADEQUATE","INSUFFICIENT","UNKNOWN","DANGEROUS_DEFECT"):
        functional_state="UNKNOWN"
    function_reference=function.get("function_reference")
    if (functional_state in ("ADEQUATE","INSUFFICIENT")
            and (not isinstance(function_reference,str)
                 or not function_reference.strip())):
        functional_state="UNKNOWN"
    can_return=(functional_state=="ADEQUATE"
                and function.get("independent_no_charge_need") is True
                and function.get("independent_defect_absence") is True
                and return_state not in (
                    "RECHARGE_REQUIRED","CHARGE_STATE_REVIEW_REQUIRED",
                    "DISCHARGE_STATE_UNCERTAIN"))
    if functional_state=="DANGEROUS_DEFECT":
        route="STOP_METHOD_AND_REVIEW"
        reason="current_independent_dangerous_defect"
    elif can_return and route not in ("STOP_METHOD_AND_REVIEW",):
        route="USE_FOR_REVIEWED_FUNCTION"
        reason="independent_function_adequate_and_charge_need_absent"
    elif (functional_state=="ADEQUATE"
          and route=="REVIEW_UNPRODUCTIVE_METHOD"):
        # A small capacity increment is not a reason to repeat recovery
        # after independent operational sufficiency has been established.
        # Without separately established charge need/defect status, this
        # remains a review, NOT a return-to-use or a new START permission.
        route="ASSESS_OPERATIONAL_FUNCTION"
        reason="independent_function_adequate_check_charge_and_safety_separately"
    return {
        "schema":1,
        "type":"D11_PROGRAM_SERVICE_DISPOSITION",
        "program_id":program["id"],
        "program_version":program["version"],
        "battery_id":program["battery_id"],
        "original_completed_capacity_visits":len(loads),
        "postcapacity_return_state":return_state,
        "postload_discharge_state":postload.to_document(),
        "last_full_capacity_stage":last_load_stage,
        "subsequent_model_charge_stage":postload_charge,
        "requires_model_recharge_before_return":return_state=="RECHARGE_REQUIRED",
        "requires_independent_postload_charge_review":(
            return_state=="CHARGE_STATE_REVIEW_REQUIRED"),
        "model_charge_after_last_capacity_observed":(
            return_state=="MODEL_CHARGE_AFTER_CAPACITY_OBSERVED"),
        "battery_return_to_service_proven":False,
        "original_completed_model_charge_visits":len(completed_charges),
        "original_verified_treatment_visits":len(interventions),
        "original_verified_generic_step_visits":len(ordinary_step_visits),
        "independent_capacity_comparability":comparison,
        "independent_capacity_change":significance,
        "recommended_next_action":route,
        "decision_reason":reason,
        "programme_method_finished":True,
        "fresh_output_off_seen_at_disposition":True,
        "current_physical_output_off_claimed":False,
        "independent_functional_suitability":(
            functional_state if functional_state in ("ADEQUATE","INSUFFICIENT")
            else "UNKNOWN"),
        "independent_functional_reference":(
            function_reference if functional_state in ("ADEQUATE","INSUFFICIENT")
            else ""),
        "independent_no_charge_need_verified":(
            function.get("independent_no_charge_need") is True),
        "independent_charge_need_reference":(
            function.get("charge_need_reference","")
            if function.get("independent_no_charge_need") is True else ""),
        "post_treatment_functional_pair_verified":(
            function.get("matched_post_treatment_function") is True),
        "operational_function_supported":can_return,
        "operational_return_advice_not_physical_grant":True,
        "chemical_restoration_proven":False,
        "treatment_causality_proven":False,
        "longitudinal_retention_proven":False,
        "may_start_next_charge":False,
        "may_start_next_discharge":False,
    }


__all__=["disposition_from_original_history"]
