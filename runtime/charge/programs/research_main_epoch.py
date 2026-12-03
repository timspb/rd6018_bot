"""D34 exact independent MAIN segment after an actual reviewed D18 load terminal.

Pure durable-history validator: a new segment requires one completed D18
CAPACITY with a verified dual OFF, never a new analytical window alone.
"""
from __future__ import annotations
from collections.abc import Mapping

def independent_main_epoch_evidence(document,old,successor):
    from runtime.charge.strategy.main_current_guard import MainCurrentGuard
    if (not isinstance(document,Mapping)
            or not isinstance(old,MainCurrentGuard)
            or not isinstance(successor,MainCurrentGuard)
            or document.get("stage")!="Подготовка"
            or document.get("v2_intent")!="normal"
            or old.fault is not None or old.pending is not None
            or successor.fault is not None or successor.pending is not None
            or old.last_output_on is True or successor.last_output_on is not False
            or successor.last_stage_main is not False
            or successor.accrued_output_on_s!=0.
            or successor.segment_id==old.segment_id
            or successor.session_id!=old.session_id
            or successor.battery_id!=old.battery_id
            or successor.capacity_ah!=old.capacity_ah
            or successor.recipe_initial_current_a!=old.recipe_initial_current_a
            or successor.initial_limit_a!=old.initial_limit_a
            or successor.hardware_limit_a>successor.initial_limit_a
            or successor.proposal_sequence!=old.proposal_sequence):
        return False
    snap=document.get("research_composite_session_v1")
    if (not isinstance(snap,Mapping)
            or snap.get("schema")!=1
            or snap.get("session_id")!=old.session_id
            or snap.get("battery_id")!=old.battery_id
            or snap.get("halted") is not False
            or snap.get("finished") is not False
            or snap.get("resumed_automatically") is not False
            or snap.get("pending_off_command") is not None):
        return False
    history=snap.get("stage_results")
    sessions=snap.get("completed_discharge_sessions")
    program=snap.get("program_snapshot")
    stage=snap.get("current_stage")
    if (not isinstance(history,list) or not history
            or not isinstance(sessions,list)
            or not isinstance(program,Mapping)
            or not isinstance(program.get("stages"),list)):
        return False
    latest=history[-1]
    if not isinstance(latest,Mapping) or latest.get("next_stage")!=stage:
        return False
    old_stage=next((x for x in program["stages"]
                    if isinstance(x,Mapping) and x.get("id")==latest.get("stage")),None)
    current_stage=next((x for x in program["stages"]
                        if isinstance(x,Mapping) and x.get("id")==stage),None)
    if (old_stage is None or old_stage.get("operation")!="capacity"
            or current_stage is None or current_stage.get("operation")!="native"
            or latest.get("outcome")!="COMPLETED"
            or latest.get("discharge_session") not in sessions
            or latest.get("discharge_session") is None):
        return False
    observed=latest.get("observed")
    load=observed.get("discharge") if isinstance(observed,Mapping) else None
    if (not isinstance(load,Mapping)
            or load.get("session_id")!=latest["discharge_session"]
            or load.get("finalized_result")!="FULL_PROTOCOL_RESULT"
            or load.get("off_proven") is not True
            or not all(isinstance(load.get(field),str) and load[field]
                       for field in ("rd_off_reference","bw_off_reference",
                                     "physical_load_off_reference",
                                     "through_off_exposure_reference"))):
        return False
    visits=snap.get("stage_visits")
    if not isinstance(visits,Mapping):
        return False
    count=visits.get(stage,0)
    if type(count) is not int:
        return False
    expected=f"{old.session_id}:MAIN:{stage}:{count+1}"
    return successor.segment_id==expected

__all__=["independent_main_epoch_evidence"]
