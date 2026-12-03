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
    if (d<1 or (n,m)!=(d+1,d+2)
            or stages[0].get("operation")!="diagnostics"
            or any(s.get("operation") in (
                "step","main","finish","capacity","bw_discharge")
                for s in stages)
            or any(s.get("max_visits")!=1 or s.get("completion") is not None
                   for s in (desulf,native,mix))
            or desulf.get("transitions")!=[{"to":native["id"]}]
            or native.get("transitions")!=[{"to":mix["id"]}]):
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
    trio=reviewed_desulf_mix_program(program)
    if (trio is None or current_stage!=trio[1]["id"]
            or not isinstance(history,(tuple,list)) or not history):
        return False
    last=history[-1]
    if (not isinstance(last,Mapping)
            or last.get("stage")!=trio[0]["id"]
            or last.get("next_stage")!=trio[1]["id"]
            or last.get("visit")!=1
            or last.get("outcome")!="COMPLETED"
            or not isinstance(last.get("verified_off_reference"),str)
            or not last["verified_off_reference"].startswith(
                "execution-port-off:")):
        return False
    observed=last.get("observed")
    result=observed.get("model_desulf") if isinstance(observed,Mapping) else None
    return (isinstance(result,Mapping)
            and isinstance(result.get("budget_retirement_reference"),str)
            and bool(result["budget_retirement_reference"])
            and isinstance(result.get("completed_phases"),list)
            and bool(result["completed_phases"])
            and result.get("chemical_effect_qualified") is False)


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
