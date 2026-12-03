"""Retire the ORIGINAL completed model FINISH Step selection at D18 boundary.

A charge-session identity is preserved while each independent full model
charge has its own Native and original D08 FINISH phase. A previous Step
selection must not suppress a subsequent Native, but may be dropped only after
the original D18 CAPACITY FULL, positively verified paired OFF and recorded
model FINISH watchdog clearance. This has no actuator or restart authority.
"""
from __future__ import annotations

from collections.abc import Mapping


def original_model_finish_step_retired(document,previous):
    if (not isinstance(document,Mapping) or not isinstance(previous,Mapping)
            or document.get("stage")!="Подготовка"
            or document.get("v2_intent")!="normal"
            or document.get("v2_trace_session_id")!=previous.get("v2_trace_session_id")
            or document.get("v2_battery_id")!=previous.get("v2_battery_id")
            or "native_recipe_selection_v1" in document):
        return False
    sid=document.get("v2_trace_session_id")
    original=previous.get("step_recipe_selection_v1")
    if (not isinstance(sid,str) or not sid
            or not isinstance(original,Mapping)
            or original.get("session_id")!=sid
            or original.get("battery_id")!=document["v2_battery_id"]
            or original.get("recipe_id")!="finish_"+sid[:32]
            or original.get("version")!=1):
        return False
    snap=document.get("research_composite_session_v1")
    prior_snap=previous.get("research_composite_session_v1")
    if (not isinstance(snap,Mapping) or not isinstance(prior_snap,Mapping)
            or snap.get("session_id")!=sid or snap.get("battery_id")!=document["v2_battery_id"]
            or snap.get("halted") is not False
            or snap.get("finished") is not False
            or snap.get("resumed_automatically") is not False
            or snap.get("pending_off_command") is not None
            or snap.get("pending_native_enable_command") is not None
            or snap.get("program_snapshot")!=prior_snap.get("program_snapshot")
            or not (
                snap.get("stage_results")==prior_snap.get("stage_results")
                or (isinstance(snap.get("stage_results"),list)
                    and isinstance(prior_snap.get("stage_results"),list)
                    and len(snap["stage_results"])==len(prior_snap["stage_results"])+1
                    and snap["stage_results"][:-1]==prior_snap["stage_results"]))):
        return False
    program=snap.get("program_snapshot")
    history=snap.get("stage_results")
    sessions=snap.get("completed_discharge_sessions")
    if (not isinstance(program,Mapping) or not isinstance(program.get("stages"),list)
            or not isinstance(history,list) or not history
            or not isinstance(sessions,list)
            or snap.get("current_stage") is None):
        return False
    current_id=snap["current_stage"]
    stages=program["stages"]
    current=next((x for x in stages if isinstance(x,Mapping) and
                  x.get("id")==current_id),None)
    from runtime.charge.programs.research_postload_step import original_capacity_step_boundary
    if not isinstance(current,Mapping):
        return False
    if current.get("operation")=="rest":
        from runtime.charge.programs.research_postload_function_recharge import (
            postload_function_recharge_stages,
        )
        match=next((
            route for target in stages
            if target.get("operation")=="native"
            for route in [postload_function_recharge_stages(
                program,target["id"])]
            if route is not None
            and route.initial_finish is not None
            and route.rest["id"]==current_id
        ),None)
        if (match is None or history[-1].get("stage")!=
                match.initial_finish["id"]
                or history[-1].get("next_stage")!=current_id):
            return False
    elif current.get("operation")=="desulf":
        prior=history[-1]
        previous_stage=next((x for x in stages
                             if x.get("id")==prior.get("stage")),None)
        if (previous_stage is None
                or previous_stage.get("operation")!="finish"
                or prior.get("next_stage")!=current_id
                or not any(edge.get("to")==current_id
                           for edge in previous_stage.get("transitions",()))):
            return False
    elif current.get("operation")=="native":
        from runtime.charge.programs.research_postdesulf_main import (
            original_desulf_main_boundary,
        )
        if (original_capacity_step_boundary(
                program,history,sessions,current_id,session_id=sid)
                is None and original_desulf_main_boundary(
                    program,history,current_id,session_id=sid,
                    method_reviews=snap.get("method_reviews_v1")) is None):
            from runtime.charge.programs.research_normal_mix_boundary import (
                original_normal_mix_boundary,
            )
            if original_normal_mix_boundary(
                    program,history,current_id,
                    reviews=snap.get("method_reviews_v1")) is None:
                from runtime.charge.programs.research_postload_function_recharge import (
                    original_postload_function_recharge_boundary,
                )
                if original_postload_function_recharge_boundary(
                        program,history,sessions,current_id,
                        session_id=sid,
                        method_reviews=snap.get("method_reviews_v1")) is None:
                    return False
    else:
        return False
    # Most recent original manufacturer FINISH must have actually completed,
    # cleared its own edge-watchdog, and produced three distinct native OFFs.
    finish_event=next((x for x in reversed(history)
                       if isinstance(x,Mapping)
                       and any(isinstance(stage,Mapping)
                               and stage.get("id")==x.get("stage")
                               and stage.get("operation")=="finish"
                               for stage in stages)),None)
    if finish_event is None or finish_event.get("outcome")!="COMPLETED":
        return False
    observed=finish_event.get("observed")
    result=observed.get("model_finish") if isinstance(observed,Mapping) else None
    if (not isinstance(result,Mapping)
            or result.get("session_id")!=sid
            or result.get("battery_id")!=document["v2_battery_id"]
            or result.get("finish_stage_id")!=finish_event.get("stage")
            or result.get("watchdog_clear_confirmed") is not True):
        return False
    witnesses=[result.get(k) for k in (
        "main_off_witness","endpoint_off_witness","terminal_off_witness")]
    return (len(set(witnesses))==3
            and all(isinstance(w,str) and w.startswith("execution-port-off:")
                    for w in witnesses)
            and finish_event.get("verified_off_reference")==witnesses[-1])


__all__=["original_model_finish_step_retired"]
