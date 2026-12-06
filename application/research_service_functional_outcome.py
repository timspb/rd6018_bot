from __future__ import annotations

"""D11 original independent function source, no new estimator or START owner.

The original append-only service review may prove application-specific battery
function only with a real independent reference, current battery identity,
reviewed charge need and no known dangerous defect. Any intervention in this
original D18 programme invalidates a prior positive conclusion unless an
independently reviewed matched pair references the exact original terminal
intervention evidence. Capacity gain, input Ah, SG and finish are not function.
"""

from collections.abc import Mapping
from typing import Any

from runtime.charge.evidence.service_assessment import FunctionalAssessment


def independent_d11_function(program: Mapping,cursor,record: Any) -> dict:
    result={
        "status":"UNKNOWN",
        "function_reference":"",
        "charge_need_reference":"",
        "independent_no_charge_need":False,
        "independent_defect_absence":False,
        "matched_post_treatment_function":False,
        "chemical_restoration_proven":False,
        "longitudinal_retention_proven":False,
    }
    if (record is None or record.current is not True
            or record.identity.battery_id!=program["battery_id"]
            or not hasattr(record,"evidence")):
        return result
    evidence=record.evidence
    result["independent_defect_absence"]=evidence.dangerous_defect is False
    result["independent_no_charge_need"]=(
        evidence.ordinary_charge_needed is False
        and isinstance(evidence.charge_need_reference,str)
        and bool(evidence.charge_need_reference))
    result["charge_need_reference"]=(
        evidence.charge_need_reference
        if result["independent_no_charge_need"] else "")
    if evidence.dangerous_defect is True:
        result["status"]="DANGEROUS_DEFECT"
        return result
    history=cursor.research_stage_history
    if not isinstance(history,tuple):
        return result
    stages={stage["id"]:stage for stage in program.get("stages",())
            if isinstance(stage,Mapping) and "id" in stage}
    interventions=[]
    for event in history:
        if not isinstance(event,Mapping):
            return result
        method=stages.get(event.get("stage"))
        if method is None:
            return result
        if method["operation"] not in ("desulf","mix","step"):
            continue
        if event.get("outcome") not in (
                "COMPLETED","GOAL_REACHED","PLANNED_DOSE"):
            return result
        observed=event.get("observed")
        if not isinstance(observed,Mapping):
            return result
        if method["operation"]=="desulf":
            source=observed.get("model_desulf")
            witness=source.get("budget_retirement_reference") if isinstance(
                source,Mapping) else None
        elif method["operation"]=="mix":
            source=observed.get("model_mix")
            witness=source.get("independent_mix_off_witness") if isinstance(
                source,Mapping) else None
        elif method.get("recovery_method")=="R01":
            source=observed.get("model_r01")
            witness=(source.get("budget_retirement_reference")
                     if isinstance(source,Mapping) else None)
            if (not isinstance(source,Mapping)
                    or source.get("physical_off_witness")!=
                       event.get("verified_off_reference")):
                return result
        else:
            witness=event.get("verified_off_reference")
        if not isinstance(witness,str) or not witness:
            return result
        interventions.append(witness)
    if interventions:
        pair=getattr(evidence,"functional_comparison",None)
        reviewed_at=getattr(record,"reviewed_at",None)
        if (pair is None or pair.treatment_reference!=interventions[-1]
                or type(reviewed_at) not in (int,float)
                or reviewed_at<pair.after.measured_at_s):
            return result
        from runtime.charge.evidence.functional_comparison import (
            assess_functional_comparison,
        )
        assessed=assess_functional_comparison(pair)
        if not assessed.comparable or assessed.effect_is_causal_proof:
            return result
        result["matched_post_treatment_function"]=True
        result["status"]=assessed.functional.function.value
        result["function_reference"]=assessed.functional.function_reference
        return result
    if (evidence.function in (
            FunctionalAssessment.ADEQUATE,FunctionalAssessment.INSUFFICIENT)
            and isinstance(evidence.function_reference,str)
            and evidence.function_reference):
        result["status"]=evidence.function.value
        result["function_reference"]=evidence.function_reference
    return result


__all__=["independent_d11_function"]
