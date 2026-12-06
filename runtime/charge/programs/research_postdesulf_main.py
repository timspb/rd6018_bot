"""Original D18-qualified DESULF -> independent NORMAL MAIN boundary.

The original Step/budget physically retired every exposure; D18 journal and
its pinned per-method review own the transition. No new budget/ON/grant.
"""
from __future__ import annotations

from collections.abc import Mapping


def postdesulf_main_stages(program,target_id):
    stages=program.get("stages",())
    if not isinstance(stages,list):
        return None
    ids={s.get("id"):i for i,s in enumerate(stages)
         if isinstance(s,Mapping)}
    i=ids.get(target_id)
    if i is None or stages[i].get("operation")!="native":
        return None
    prior=[]
    j=i-1
    while j>=0 and stages[j].get("operation") in (
            "rest","analysis","manual"):
        prior.append(stages[j])
        j-=1
    if j<1 or not (stages[j].get("operation")=="desulf"
                   or stages[j].get("operation")=="step"
                   and stages[j].get("recovery_method")=="R01"):
        return None
    desulf=stages[j]
    chain=[desulf,*reversed(prior),stages[i]]
    for before,after in zip(chain,chain[1:]):
        if not any(edge.get("to")==after["id"]
                   for edge in before.get("transitions",())):
            return None
    # Diagnosis and current original D18 observations may be placed
    # BETWEEN the completed manufacturer charge and DESULF. They are
    # nonenergizing reviewed decisions, not a new charger or review scope.
    before=[]
    k=j-1
    while k>=0 and stages[k].get("operation") in (
            "rest","analysis","manual"):
        before.append(stages[k])
        k-=1
    if k<1:
        return None
    preceding=stages[k]
    if preceding.get("operation")=="finish":
        if k<1 or stages[k-1].get("operation")!="native":
            return None
    elif preceding.get("operation")!="native":
        return None
    entry=[preceding,*reversed(before),desulf]
    for prior,nxt in zip(entry,entry[1:]):
        if not any(edge.get("to")==nxt["id"]
                   for edge in prior.get("transitions",())):
            return None
    return tuple(chain[:-1])


def original_desulf_terminal_verified(program,event,stage,*,source,session_id):
    """The ORIGINAL Step budget retirement and physical OFF receipt.

    This same source-qualified method is used for direct DESULF->NORMAL
    and for the post-load conditional recovery branch. It never writes.
    """
    if (not isinstance(program,Mapping) or not isinstance(event,Mapping)
            or not isinstance(stage,Mapping) or not isinstance(source,Mapping)
            or source.get("stage_id")!=stage.get("id")
            or source.get("battery_id")!=program.get("battery_id")
            or source.get("intent") not in ("recovery","conditioning")):
        return False
    observed=event.get("observed")
    r01=(stage.get("operation")=="step"
         and stage.get("recovery_method")=="R01")
    result=(observed.get("model_r01" if r01 else "model_desulf")
            if isinstance(observed,Mapping) else None)
    witness=event.get("verified_off_reference")
    return (event.get("stage")==stage["id"]
            and event.get("outcome") in (
                ("COMPLETED","GOAL_REACHED") if r01 else ("COMPLETED",))
            and event.get("visit")==1
            and isinstance(witness,str) and witness.startswith(
                "execution-port-off:")
            and isinstance(result,Mapping)
            and result.get("session_id")==session_id
            and result.get("battery_id")==program["battery_id"]
            and result.get("stage_id")==stage["id"]
            and result.get("method_reference")==stage["method_reference"]
            and result.get("review_id")==source.get("review_id")
            and result.get("recipe_digest")==source.get("method_digest")
            and result.get("physical_off_witness")==witness
            and result.get("chemical_effect_qualified") is False
            and isinstance(result.get("budget_retirement_reference"),str)
            and bool(result["budget_retirement_reference"])
            and isinstance(result.get("completed_phases"),list)
            and bool(result["completed_phases"]))


def original_desulf_main_boundary(program,history,target_id,*,session_id,
                                  method_reviews=None):
    """Return original COMPLETE DESULF receipt if exact D18 path is proven."""
    stages=postdesulf_main_stages(program,target_id)
    if not stages or not isinstance(history,(tuple,list)) or not history:
        return None
    methods=method_reviews
    if methods is None:
        return None
    source=next((x for x in methods if isinstance(x,Mapping)
                 and x.get("stage_id")==stages[0]["id"]
                 and x.get("intent") in ("recovery","conditioning")),None)
    if source is None or source.get("battery_id")!=program.get("battery_id"):
        return None
    ids=[s["id"] for s in stages]
    first_index=next((i for i in range(len(history)-1,-1,-1)
                      if isinstance(history[i],Mapping)
                      and history[i].get("stage")==ids[0]),None)
    if first_index is None:
        return None
    trace=history[first_index:]
    if len(trace)<len(stages):
        return None
    first=trace[0]
    if not original_desulf_terminal_verified(
            program,first,stages[0],source=source,session_id=session_id):
        return None
    from runtime.charge.programs.research_postload_passive import (
        original_postload_passive_visit,
    )
    prior=first
    visited={}
    pos=0
    for event in trace[1:]:
        if not isinstance(event,Mapping):
            return None
        stage_id=event.get("stage")
        if pos+1<len(stages) and stage_id==stages[pos+1]["id"]:
            pos+=1
        if pos<1 or stage_id!=stages[pos]["id"]:
            return None
        method=stages[pos]
        visit=event.get("visit")
        previous=visited.get(stage_id,0)
        if (type(visit) is not int or visit!=previous+1
                or visit>method["max_visits"]
                or event.get("outcome") not in (
                    "COMPLETED","GOAL_REACHED","PLANNED_DOSE")
                or prior.get("next_stage")!=stage_id
                or not original_postload_passive_visit(
                    event,stage=method,visit=visit,
                    session_id=session_id,battery_id=program["battery_id"])):
            return None
        visited[stage_id]=visit
        prior=event
    return first if (
        pos==len(stages)-1 and prior.get("next_stage")==target_id) else None


__all__=["postdesulf_main_stages","original_desulf_main_boundary"]
