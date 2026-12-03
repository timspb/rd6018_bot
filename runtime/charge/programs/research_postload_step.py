"""Original D18-qualified post-load Step visits before another model charge.

Only positive ORIGINAL Step completion and physical R18 OFF, not a timer,
scripted recovery success or a second equipment owner, can bridge a completed
D18 CAPACITY to a later independent full model charge. Method efficacy remains
a separate scientific assessment.
"""
from __future__ import annotations

from collections.abc import Mapping


def postload_step_ids(program, next_native_id):
    """Original D18 CAPACITY -> (Step|REST|ANALYSIS|MANUAL)* -> Native.

    Historical public name retained for existing D34.12 integrations.
    Passive original D18 visits are not artificial recovery treatments;
    the paired OFF and each original Step terminal have their OWN proofs.
    """
    stages=program.get("stages",())
    if not isinstance(stages,(list,tuple)):
        return None
    ids={s.get("id"):i for i,s in enumerate(stages)
         if isinstance(s,Mapping)}
    if next_native_id not in ids:
        return None
    index=ids[next_native_id]
    if stages[index].get("operation")!="native":
        return None
    allowed=("step","rest","analysis","manual")
    intervening=[]
    while index>0 and stages[index-1].get("operation") in allowed:
        candidate=stages[index-1]
        if (type(candidate.get("max_visits")) is not int
                or not 1<=candidate["max_visits"]<=20
                or (candidate["operation"]=="step"
                    and candidate.get("recipe") is None)):
            return None
        intervening.append(candidate)
        index-=1
    if index<1 or stages[index-1].get("operation")!="capacity":
        return None
    load=stages[index-1]
    if type(load.get("max_visits")) is not int or load["max_visits"]<1:
        return None
    chain=[load,*reversed(intervening),stages[ids[next_native_id]]]
    for before,after in zip(chain,chain[1:]):
        edges=before.get("transitions")
        if not isinstance(edges,list):
            return None
        # The original D18 stage evaluator decides *whether* to advance.
        # A reviewed ANALYSIS may route to DISPOSITION instead of another
        # charge, but never skip required intermediate Step/OFF or review.
        exits={edge.get("to") for edge in edges if isinstance(edge,Mapping)}
        allowed_exits={after["id"]}
        if (before["operation"] in allowed
                and before.get("max_visits",1)>1):
            allowed_exits.add(before["id"])
        if before["operation"]=="analysis":
            allowed_exits.update(s["id"] for s in stages
                                 if s.get("operation")=="disposition"
                                 or s.get("operation")=="native")
        if (after["id"] not in exits or not exits<=allowed_exits):
            return None
        incoming=[s for s in stages
                  if any(edge.get("to")==after["id"]
                         for edge in s["transitions"])]
        permitted={before["id"]}
        if after["operation"]=="native":
            # Other reviewed D18 ANALYSIS stages may jump to this final
            # model recharge on their explicit scientific fallback. Such
            # paths never bypass the run-time original FULL CAPACITY and
            # every actual intervening physically witnessed visit check.
            permitted.update(
                candidate["id"] for candidate in stages
                if candidate.get("operation")=="analysis"
                and any(edge.get("to")==after["id"]
                        for edge in candidate.get("transitions",())))
        if (after["operation"] in allowed
                and after.get("max_visits",1)>1):
            permitted.add(after["id"])
        incoming_ids={s["id"] for s in incoming}
        if before["id"] not in incoming_ids or not incoming_ids<=permitted:
            return None
    return tuple(s["id"] for s in reversed(intervening))


def _linear_original_capacity_step_boundary(program,history,sessions,next_native_id,
                                            *,session_id=None):
    """Return original COMPLETE FULL D18 result for the actual D18 route.

    Original Step visits require their exact independent terminal R18 OFF.
    Between discharged CAPACITY and the next Native, REST/ANALYSIS/MANUAL
    must have completed with the original D18 decision and fresh qualified
    Native R18 OFF. NO_EFFECT or a missing intervening visit never authorises
    a fresh higher Iset.
    """
    intervening=postload_step_ids(program,next_native_id)
    if intervening is None or not isinstance(history,(tuple,list)):
        return None
    if not history or not isinstance(sessions,(tuple,list)):
        return None
    pos=len(history)-1
    while (pos>=0 and intervening and isinstance(history[pos],Mapping)
           and history[pos].get("stage") in intervening):
        pos-=1
    if pos<0:
        return None
    first=history[pos]
    tail=history[pos+1:]
    if not isinstance(first,Mapping):
        return None
    stages=program["stages"]
    load_id=next((x["id"] for x in stages if x["operation"]=="capacity"
                  and x["transitions"]==[{"to":intervening[0] if intervening
                                              else next_native_id}]),None)
    if (load_id is None or first.get("stage")!=load_id
            or first.get("outcome")!="COMPLETED"
            or first.get("discharge_session") is None
            or first["discharge_session"] not in sessions
            or first.get("next_stage")!=(intervening[0] if intervening
                                         else next_native_id)
            or (not intervening and tail)
            or (intervening and not tail)):
        return None
    discharge=(first.get("observed") or {}).get("discharge")
    if (not isinstance(discharge,Mapping)
            or discharge.get("session_id")!=first["discharge_session"]
            or discharge.get("finalized_result")!="FULL_PROTOCOL_RESULT"
            or discharge.get("off_proven") is not True
            or any(not isinstance(discharge.get(k),str) or not discharge[k]
                   for k in ("rd_off_reference","bw_off_reference",
                             "physical_load_off_reference",
                             "through_off_exposure_reference"))):
        return None
    current=0
    visit_counts={}
    for index,event in enumerate(tail):
        if not isinstance(event,Mapping):
            return None
        stage_id=event.get("stage")
        if (current+1<len(intervening)
                and stage_id==intervening[current+1]):
            current+=1
        if stage_id!=intervening[current]:
            return None
        next_id=(tail[index+1].get("stage") if index+1<len(tail)
                 and isinstance(tail[index+1],Mapping) else next_native_id)
        stage=next((s for s in stages if s["id"]==stage_id),None)
        preceding_visit=visit_counts.get(stage_id,0)
        current_visit=event.get("visit")
        visit_counts[stage_id]=current_visit
        if (stage is None
                or event.get("outcome") not in (
                    "COMPLETED","GOAL_REACHED","PLANNED_DOSE")
                or event.get("next_stage")!=next_id
                or type(event.get("visit")) is not int
                or event["visit"]!=preceding_visit+1
                or event["visit"]>stage["max_visits"]
                or not isinstance(event.get("observed"),Mapping)):
            return None
        if stage["operation"]=="step":
            if (not isinstance(event.get("verified_off_reference"),str)
                    or not event["verified_off_reference"].startswith(
                        "execution-port-off:")):
                return None
        else:
            # Passive stages must have a qualified original Native R18 OFF
            # for their own exact visit, never inherited from prior Step.
            from runtime.charge.programs.research_postload_passive import (
                original_postload_passive_visit,
            )
            if not original_postload_passive_visit(
                    event,stage=stage,visit=event["visit"],
                    session_id=session_id,battery_id=program["battery_id"]):
                return None
    if intervening and current!=len(intervening)-1:
        return None
    return first


def original_capacity_step_boundary(program,history,sessions,next_native_id,
                                    *,session_id=None):
    """Original D18 full-load/physical-OFF evidence for either reviewed route.

    The original straight route is unchanged. For explicit ANALYSIS
    alternative to the FINAL model recharge, accept only the independently
    checked actual original D18 branch and same physical evidence.
    """
    full=_linear_original_capacity_step_boundary(
        program,history,sessions,next_native_id,session_id=session_id)
    if full is not None:
        return full
    from runtime.charge.programs.research_optional_final_recharge import (
        original_optional_final_charge_path,
    )
    return original_optional_final_charge_path(
        program,history,sessions,next_native_id,session_id=session_id)


__all__=["postload_step_ids","original_capacity_step_boundary"]
