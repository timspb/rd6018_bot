"""Original D18-qualified post-load Step visits before another model charge.

Only positive ORIGINAL Step completion and physical R18 OFF, not a timer,
scripted recovery success or a second equipment owner, can bridge a completed
D18 CAPACITY to a later independent full model charge. Method efficacy remains
a separate scientific assessment.
"""
from __future__ import annotations

from collections.abc import Mapping


def postload_step_ids(program, next_native_id):
    """Statically resolve bounded CAPACITY -> Step* -> independent Native.

    The original D18 max_visits/max_transitions enforce finite repetition.
    Step may end early on its pinned analytic goal when the original
    ExecutionPort has positively proved physical OFF.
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
    steps=[]
    while index>0 and stages[index-1].get("operation")=="step":
        candidate=stages[index-1]
        if (type(candidate.get("max_visits")) is not int
                or not 1<=candidate["max_visits"]<=20
                or candidate.get("recipe") is None):
            return None
        steps.append(candidate)
        index-=1
    if index<1 or stages[index-1].get("operation")!="capacity":
        return None
    load=stages[index-1]
    if type(load.get("max_visits")) is not int or load["max_visits"]<1:
        return None
    chain=[load,*reversed(steps),stages[ids[next_native_id]]]
    for before,after in zip(chain,chain[1:]):
        edges=before.get("transitions")
        if not isinstance(edges,list):
            return None
        if before["operation"]=="step":
            # The original D18 routing owner may repeat the same Step
            # when its independent condition says so, but every branch
            # must remain within that Step or its exact next stage.
            if (not any(edge=={"to":after["id"]} for edge in edges)
                    or any(edge.get("to") not in (before["id"],after["id"])
                           for edge in edges)):
                return None
        elif edges!=[{"to":after["id"]}]:
            return None
        incoming=[s for s in stages
                  if any(edge.get("to")==after["id"] for edge in s["transitions"])]
        allowed={before["id"]}
        if after["operation"]=="step":
            allowed.add(after["id"])  # bounded original Step self-repeat
        incoming_ids={s["id"] for s in incoming}
        if before["id"] not in incoming_ids or not incoming_ids<=allowed:
            return None
    return tuple(s["id"] for s in reversed(steps))


def original_capacity_step_boundary(program,history,sessions,next_native_id):
    """Return original COMPLETE FULL D18 result for the actual D18 route.

    Every original Step visit following discharge must have a positive
    D18 outcome and exact independent physical R18 OFF. NO_EFFECT or an
    unfinished Step never silently authorises a fresh higher Iset.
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
                or not 1<=event["visit"]<=stage["max_visits"]
                or event["visit"]<=preceding_visit
                or not isinstance(event.get("verified_off_reference"),str)
                or not event["verified_off_reference"].startswith(
                    "execution-port-off:")
                or not isinstance(event.get("observed"),Mapping)):
            return None
    if intervening and current!=len(intervening)-1:
        return None
    return first


__all__=["postload_step_ids","original_capacity_step_boundary"]
