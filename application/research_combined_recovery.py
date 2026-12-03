"""D34 source-only combination of two ORIGINAL reviewed RECOVERY owners.

The Step/DESULF budget owner and the Native MAIN/MIX owner retain their own
electrical decisions, original physical receipts, exposure limits and
rollback. One existing battery registry ServiceReviewEvidence must have
independently reviewed BOTH exact methods. This module has NO actuator,
recorder, model chemistry thresholds, service review writer or second START.
"""
from __future__ import annotations

from collections.abc import Mapping


def reviewed_desulf_mix_program(program):
    """Exact linear DESULF (Step budget) -> original Native/MIX programme.

    The first positive specialized combined route is deliberately limited to
    this owner-compatible pair. Generic D18 schema remains unchanged; future
    methods need independently checked original-owner handoff, not a bypass.
    """
    if not isinstance(program,Mapping) or program.get("purpose") not in (
            "research","recovery"):
        return None
    stages=program.get("stages")
    bindings=program.get("bindings")
    if not isinstance(stages,list) or not isinstance(bindings,Mapping):
        return None
    desulfs=[(i,s) for i,s in enumerate(stages)
             if s.get("operation")=="desulf"]
    natives=[(i,s) for i,s in enumerate(stages)
             if s.get("operation")=="native"]
    mixes=[(i,s) for i,s in enumerate(stages)
           if s.get("operation")=="mix"]
    if len(desulfs)!=1 or len(natives)!=1 or len(mixes)!=1:
        return None
    (d,desulf),(n,native),(m,mix)=desulfs[0],natives[0],mixes[0]
    # D18's own graph may place bounded passive REST/ANALYSIS/MANUAL
    # visits between the two ORIGINAL electrical owners. A stage's name
    # or adjacency alone is never permission to re-energize: the actual
    # completed D18 visit chain and every physical R18 OFF must be checked.
    passive=stages[d+1:n] if d<n else ()
    if (d<1 or n<=d or m!=n+1
            or stages[0].get("operation")!="diagnostics"
            or any(s.get("operation") in (
                "step","main","finish","capacity","bw_discharge")
                for s in stages)
            or any(s.get("operation") not in ("rest","analysis","manual")
                   for s in passive)
            or any(s.get("max_visits")!=1 or s.get("completion") is not None
                   for s in (desulf,native,mix))
            or native.get("transitions")!=[{"to":mix["id"]}]):
        return None
    chain=stages[d:n+1]
    if any(not isinstance(before.get("transitions"),list)
           or not any(edge.get("to")==after["id"]
                      for edge in before["transitions"])
           for before,after in zip(chain,chain[1:])):
        return None
    desulf_method=desulf.get("method_profile")
    mix_method=mix.get("method_profile")
    desulf_binding=bindings.get(desulf["id"])
    native_binding=bindings.get(native["id"])
    mix_binding=bindings.get(mix["id"])
    if (not isinstance(desulf_method,Mapping)
            or desulf_method.get("kind")!="step"
            or not isinstance(desulf_method.get("document"),Mapping)
            or not isinstance(mix_method,Mapping)
            or mix_method.get("kind")!="native"
            or mix_method.get("document")!=native.get("recipe")
            or not isinstance(desulf_binding,Mapping)
            or desulf_binding.get("kind")!="step"
            or desulf_binding.get("id")!=desulf_method["document"].get("name")
            or desulf_binding.get("version")!=desulf_method["document"].get("version")
            or desulf_binding.get("method_reference")!=desulf.get("method_reference")
            or not isinstance(native_binding,Mapping)
            or native_binding.get("kind")!="native"
            or not isinstance(mix_binding,Mapping)
            or mix_binding.get("kind")!="native"
            or mix_binding.get("name")!=native_binding.get("name")
            or mix_binding.get("version")!=native_binding.get("version")
            or mix_binding.get("reviewed_document")!=native_binding.get("document")
            or mix.get("method_reference")!=mix_binding.get("source_recipe")):
        return None
    return (desulf,native,mix)


def combined_scope(program):
    trio=reviewed_desulf_mix_program(program)
    if trio is None:
        return None
    binding=program["bindings"][trio[0]["id"]]
    return f"step:{binding['id']}:{binding['version']}"


def positive_desulf_before_native(program,history,*,current_stage):
    """The actual D18 path, not a stage name, proves this energy handoff.

    The previously reviewed DESULF must physically settle/retire. Every
    intermediate stage is passive and must itself be completed through
    the ORIGINAL D18 cursor under a qualified local observation; repeating
    or conditionally routed visits remain bounded by original D18 max_visits.
    """
    trio=reviewed_desulf_mix_program(program)
    if (trio is None or current_stage!=trio[1]["id"]
            or not isinstance(history,(tuple,list)) or not history):
        return False
    events=list(history)
    start=next((i for i in range(len(events)-1,-1,-1)
                if isinstance(events[i],Mapping)
                and events[i].get("stage")==trio[0]["id"]),None)
    if start is None:
        return False
    first=events[start]
    if (first.get("visit")!=1
            or first.get("outcome")!="COMPLETED"
            or not isinstance(first.get("verified_off_reference"),str)
            or not first["verified_off_reference"].startswith(
                "execution-port-off:")):
        return False
    observed=first.get("observed")
    result=observed.get("model_desulf") if isinstance(observed,Mapping) else None
    if (not isinstance(result,Mapping)
            or not isinstance(result.get("budget_retirement_reference"),str)
            or not result["budget_retirement_reference"]
            or not isinstance(result.get("completed_phases"),list)
            or not result["completed_phases"]
            or result.get("chemical_effect_qualified") is not False):
        return False

    stages=program["stages"]
    d=next(i for i,s in enumerate(stages) if s["id"]==trio[0]["id"])
    n=next(i for i,s in enumerate(stages) if s["id"]==trio[1]["id"])
    passive=stages[d+1:n]
    tail=events[start+1:]
    if bool(tail)!=bool(passive):
        return False
    previous=first
    position=0
    visits={}
    for event in tail:
        if not isinstance(event,Mapping):
            return False
        stage_id=event.get("stage")
        if (position+1<len(passive)
                and stage_id==passive[position+1]["id"]):
            position+=1
        if stage_id!=passive[position]["id"]:
            return False
        method=passive[position]
        previous_visit=visits.get(stage_id,0)
        visit=event.get("visit")
        source=(event.get("observed") or {}).get("last_qualified_measurement")
        if (previous.get("next_stage")!=stage_id
                or event.get("outcome") not in (
                    "COMPLETED","GOAL_REACHED","PLANNED_DOSE")
                or type(visit) is not int
                or visit!=previous_visit+1
                or visit>method["max_visits"]
                or not isinstance(source,Mapping)
                or source.get("quality")!="qualified"
                or source.get("stage")!=stage_id
                or source.get("visit")!=visit
                or source.get("source") not in ("native_rd","operator")):
            return False
        visits[stage_id]=visit
        previous=event
    return (previous.get("next_stage")==trio[1]["id"]
            and (not passive or position==len(passive)-1))


def combined_scope_runtime(host,review,selected=None):
    if (getattr(host,"_research_sequence_cursor",None) is None
            or getattr(host,"_research_session_id",None)!=review.session_id
            or getattr(host,"_v2_battery_id",None)!=review.battery_id):
        return False
    cursor=host._research_sequence_cursor
    try:
        import json
        program=json.loads(cursor.plan.research_document_json)
        trio=reviewed_desulf_mix_program(program)
        if (trio is None or combined_scope(program)!=review.scope
                or cursor.plan.steps[cursor.position].reference!=trio[1]["id"]
                or not positive_desulf_before_native(
                    program,cursor.research_stage_history,
                    current_stage=trio[1]["id"])):
            return False
        if selected is not None and (
                selected.name!=trio[1]["recipe"]["name"]
                or selected.version!=trio[1]["recipe"]["version"]
                or selected.base_recipe_id!=trio[2]["method_reference"]):
            return False
        return True
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):
        return False


def combined_scope_in_document(document,review,native):
    if not isinstance(document,Mapping) or not isinstance(native,Mapping):
        return False
    snap=document.get("research_composite_session_v1")
    if (not isinstance(snap,Mapping)
            or snap.get("session_id")!=review.session_id
            or snap.get("battery_id")!=review.battery_id
            or snap.get("halted") is not False
            or snap.get("finished") is not False
            or not isinstance(snap.get("program_snapshot"),Mapping)
            or not isinstance(snap.get("stage_results"),list)):
        return False
    program=snap["program_snapshot"]
    trio=reviewed_desulf_mix_program(program)
    if (trio is None or combined_scope(program)!=review.scope
            or not positive_desulf_before_native(
                program,snap["stage_results"],
                current_stage=snap.get("current_stage"))):
        return False
    source=trio[1]["recipe"]
    bound=program["bindings"][trio[1]["id"]]
    return (native.get("name")==source["name"]
            and native.get("version")==source["version"]
            and native.get("base_recipe_id")==trio[2]["method_reference"]
            and bound.get("kind")=="native"
            and bound.get("name")==source["name"]
            and bound.get("version")==source["version"])


__all__=[
    "reviewed_desulf_mix_program","combined_scope",
    "positive_desulf_before_native","combined_scope_runtime",
    "combined_scope_in_document",
]
