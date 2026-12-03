"""D34 original D18 optional FINAL NORMAL charge after the last FULL load.

A bounded manufacturer NORMAL charge is required after controlled CAPACITY
even when the intermediate treatment/extra CAPACITY was rejected by ANALYSIS.
Only the EXISTING original D18 route/positive physical receipts justify that
alternate path. This module is read-only and has no controller or timer.
"""
from __future__ import annotations

from collections.abc import Mapping


def original_optional_final_charge_path(program,history,sessions,next_native_id,
                                        *,session_id=None):
    """Return original FULL load iff D18 chose an explicit analytic final charge.

    The target is already an independently pinned original manufacturer
    Native+FINISH. Its immediately preceding ORIGINAL D18 charge/rest/load
    block remains statically reviewed, but this visit uses an alternate
    scientifically reviewed route that safely omits those optional repeats.
    """
    if (not isinstance(program,Mapping)
            or not isinstance(program.get("stages"),list)
            or not isinstance(history,(tuple,list)) or not history
            or not isinstance(sessions,(tuple,list))
            or type(next_native_id) is not str):
        return None
    stages=program["stages"]
    by_id={s.get("id"):s for s in stages if isinstance(s,Mapping)}
    target=by_id.get(next_native_id)
    if not isinstance(target,Mapping) or target.get("operation")!="native":
        return None
    if not any(s.get("id")==next_native_id and i>0
               and stages[i-1].get("operation")=="capacity"
               for i,s in enumerate(stages)):
        return None
    # The FINAL method must not be followed by another physical CAPACITY:
    # this positive branch is explicitly a post-diagnostic recharge.
    k=stages.index(target)
    if any(s.get("operation") in ("capacity","bw_discharge")
           for s in stages[k+1:]):
        return None
    cap=None
    for i in range(len(history)-1,-1,-1):
        event=history[i]
        if not isinstance(event,Mapping):
            return None
        stage=by_id.get(event.get("stage"))
        if stage is None:
            return None
        if stage.get("operation")=="capacity":
            cap=i
            break
    if cap is None or cap+1>=len(history):
        return None
    first=history[cap]
    if (first.get("outcome")!="COMPLETED"
            or first.get("discharge_session") not in sessions
            or not isinstance(first.get("observed"),Mapping)):
        return None
    load=first["observed"].get("discharge")
    if (not isinstance(load,Mapping)
            or load.get("session_id")!=first["discharge_session"]
            or load.get("finalized_result")!="FULL_PROTOCOL_RESULT"
            or load.get("off_proven") is not True
            or any(not isinstance(load.get(field),str) or not load[field]
                   for field in ("rd_off_reference","bw_off_reference",
                                  "physical_load_off_reference",
                                  "through_off_exposure_reference"))):
        return None
    tail=history[cap+1:]
    visits={}
    previous=first
    found_review=False
    for index,event in enumerate(tail):
        stage=by_id.get(event.get("stage"))
        if stage is None or stage.get("operation") not in (
                "step","rest","analysis","manual"):
            return None
        stage_id=stage["id"]
        visit=event.get("visit")
        previous_visit=visits.get(stage_id,0)
        nxt=(tail[index+1].get("stage") if index+1<len(tail)
             else next_native_id)
        preceding_method=by_id.get(previous.get("stage"))
        if (not isinstance(preceding_method,Mapping)
                or not any(isinstance(edge,Mapping)
                           and edge.get("to")==stage_id
                           for edge in preceding_method.get("transitions",()))):
            return None
        if (type(visit) is not int or visit!=previous_visit+1
                or visit>stage.get("max_visits",0)
                or event.get("outcome") not in (
                    "COMPLETED","GOAL_REACHED","PLANNED_DOSE")
                or previous.get("next_stage")!=stage_id
                or event.get("next_stage")!=nxt
                or not any(isinstance(edge,Mapping)
                           and edge.get("to")==nxt
                           for edge in stage.get("transitions",()))
                or not isinstance(event.get("observed"),Mapping)):
            return None
        if stage["operation"]=="step":
            receipt=event.get("verified_off_reference")
            if (not isinstance(receipt,str)
                    or not receipt.startswith("execution-port-off:")):
                return None
        else:
            from runtime.charge.programs.research_postload_passive import (
                original_postload_passive_visit,
            )
            if not original_postload_passive_visit(
                    event,stage=stage,visit=visit,
                    session_id=session_id,battery_id=program["battery_id"]):
                return None
        if stage["operation"]=="analysis" and nxt==next_native_id:
            # Original D18 evaluator must actually have run its explicit
            # branch decision; a bare route field does NOT authorize this.
            checks=event.get("condition_evaluations")
            if (not isinstance(checks,(list,tuple)) or not checks
                    or any(not isinstance(x,Mapping) for x in checks)
                    or not any(x.get("status") in ("MATCH","NO_MATCH")
                               for x in checks)):
                return None
            found_review=True
        visits[stage_id]=visit
        previous=event
    return first if found_review else None


__all__=["original_optional_final_charge_path"]
