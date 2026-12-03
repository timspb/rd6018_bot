"""D34.31: source-qualified short LOAD_TEST -> model recharge, one D18 START.

A passed/uncertain finite functional load goes to the same full NORMAL method
without redundant recovery. Independently insufficient function may traverse
the ORIGINAL physically retired DESULF before that same model recharge.

This is a pure verifier of immutable D18 routes and existing owner receipts:
not a new scheduler, charge driver, review registry, or ON permission.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class PostloadFunctionReturn:
    native: Mapping
    initial_finish: Mapping | None
    rest: Mapping
    load: Mapping
    gate: Mapping
    specialty: Mapping
    post_rest: tuple[Mapping, ...]
    target: Mapping
    final_finish: Mapping | None


def postload_function_recharge_stages(program, target_id):
    """Recognize only a published paired-branch D34.30 return-to-model route."""
    if (not isinstance(program, Mapping)
            or not isinstance(program.get("stages"), list)):
        return None
    stages=program["stages"]
    by_id={s.get("id"):s for s in stages if isinstance(s,Mapping)}
    target=by_id.get(target_id)
    if (not isinstance(target,Mapping)
            or target.get("operation")!="native"):
        return None
    target_idx=stages.index(target)
    # This route must end its discharging methods with a final model charge.
    if any(s.get("operation") in ("bw_discharge","capacity")
           for s in stages[target_idx+1:]):
        return None
    gate=next((s for s in stages[:target_idx]
               if s.get("operation")=="analysis"
               and isinstance(s.get("method_profile"),Mapping)
               and s["method_profile"].get("kind")=="function"
               and "load_test" in s["method_profile"].get("document",{})),None)
    if gate is None:
        return None
    method=gate["method_profile"]["document"]
    first=by_id.get(method.get("charge_stage_id"))
    load=by_id.get(method["load_test"].get("stage_id"))
    if (not isinstance(first,Mapping) or first.get("operation")!="native"
            or not isinstance(load,Mapping)
            or load.get("operation")!="bw_discharge"
            or load.get("method_profile",{}).get("kind")!="d18"
            or load["method_profile"]["document"].get("mode")!="LOAD_TEST"
            or first.get("recipe")!=target.get("recipe")
            or first.get("max_visits")!=1 or target.get("max_visits")!=1
            or first.get("completion") is not None
            or target.get("completion") is not None):
        return None
    first_at,load_at,gate_at=(
        stages.index(first),stages.index(load),stages.index(gate))
    initial_finish=(
        stages[first_at+1]
        if first_at+1<len(stages)
        and stages[first_at+1].get("operation")=="finish" else None)
    rest_at=first_at+2 if initial_finish is not None else first_at+1
    rest=stages[rest_at] if rest_at<len(stages) else None
    final_finish=(
        stages[target_idx+1]
        if target_idx+1<len(stages)
        and stages[target_idx+1].get("operation")=="finish" else None)
    # A model that mandates manufacturer FINISH must execute that same
    # independently reviewed original D08 method on *both* model charges.
    if (not first_at<load_at<gate_at<target_idx
            or load_at!=rest_at+1 or gate_at!=load_at+1
            or rest is None or rest.get("operation")!="rest"
            or (initial_finish is None)!=(final_finish is None)):
        return None
    if initial_finish is not None:
        if (initial_finish.get("method_profile",{}).get("kind")!="finish"
                or final_finish.get("method_profile",{}).get("kind")!="finish"
                or initial_finish.get("method_reference")!=final_finish.get(
                    "method_reference")
                or initial_finish["method_profile"]!=final_finish["method_profile"]
                or first.get("transitions")!=[{"to":initial_finish["id"]}]
                or initial_finish.get("transitions")!=[{"to":rest["id"]}]
                or target.get("transitions")!=[{"to":final_finish["id"]}]):
            return None
    between=stages[gate_at+1:target_idx]
    if (not between or between[0].get("operation")!="desulf"
            or len([s for s in stages if s.get("operation")=="desulf"])!=1
            or any(s.get("operation") not in ("rest","analysis","manual")
                   for s in between[1:])):
        return None
    specialty=between[0]
    # The standard route is a *fallback* directly to model charge.
    # An additional reviewed treatment is taken only on actual NO_EFFECT.
    if gate.get("transitions")!=[
            {"to":specialty["id"],
             "when":{"stage":gate["id"],"status":"NO_EFFECT"}},
            {"to":target_id}]:
        return None
    early=[rest,load,gate]
    for before,after in zip([initial_finish or first,*early[:-1]],early):
        if before.get("transitions")!=[{"to":after["id"]}]:
            return None
    late=[specialty,*between[1:],target]
    for before,after in zip(late,late[1:]):
        if before.get("transitions")!=[{"to":after["id"]}]:
            return None
    return PostloadFunctionReturn(
        first,initial_finish,rest,load,gate,specialty,
        tuple(between[1:]),target,final_finish)


def original_postload_function_recharge_boundary(
        program,history,sessions,target_id,*,session_id,method_reviews=None):
    """Return original completed D18 LOAD_TEST on either exact reviewed path.

    The statement 'function adequate' cannot stand in for source-qualified
    physical RD/BW/XH OFF. The final model charge is always an *independent*
    reviewed Native method with the same original electrical owner.
    """
    chain=postload_function_recharge_stages(program,target_id)
    if (chain is None or not isinstance(history,(tuple,list)) or not history
            or not isinstance(sessions,(tuple,list))
            or not isinstance(session_id,str) or not session_id):
        return None
    native=chain.native
    rest=chain.rest
    load=chain.load
    gate=chain.gate
    specialty=chain.specialty
    tail=(*chain.post_rest,chain.target)
    if len(history)<5:
        return None
    by_id={s["id"]:s for s in program["stages"]}
    # One physical NORMAL and one REST prior to a finite load are source
    # qualified by the established D34.28 D18 Native physical-OFF verifier.
    from application.research_post_normal_function import _normal_terminal
    analysis_idx=next((i for i in range(len(history)-1,-1,-1)
                       if isinstance(history[i],Mapping)
                       and history[i].get("stage")==gate["id"]),None)
    if analysis_idx is None:
        return None
    prefix=history[:analysis_idx]
    receipt=_normal_terminal(
        program,prefix,analysis_stage=gate,session_id=session_id)
    if receipt is None:
        return None
    # The original manufacturer FINISH, if required, is a distinct
    # physically completed original D08 visit before REST/LOAD.
    expected=[native["id"]]
    if chain.initial_finish is not None:
        expected.append(chain.initial_finish["id"])
    expected.extend((rest["id"],load["id"]))
    stages_seen=[e.get("stage") for e in prefix]
    if stages_seen!=expected and stages_seen!=["diagnose",*expected]:
        return None
    first=prefix[-1]
    discharge=first.get("observed",{}).get("discharge")
    if (not isinstance(discharge,Mapping)
            or first.get("discharge_session") not in sessions
            or first.get("discharge_session")!=(
                f"{session_id}:{load['id']}:1")
            or discharge.get("session_id")!=first["discharge_session"]
            or discharge.get("finalized_result")!="PARTIAL"
            or discharge.get("reason")!="PROFILE_COMPLETE"
            or discharge.get("off_proven") is not True
            or discharge.get("qualified_coverage") is not True
            or any(not isinstance(discharge.get(k),str) or not discharge[k]
                   for k in ("rd_off_reference","bw_off_reference",
                             "physical_load_off_reference",
                             "through_off_exposure_reference"))):
        return None
    from runtime.charge.analytics.research_load_test_function import (
        review_original_d18_load_function,
    )
    from application.research_post_normal_function import (
        PostNormalFunctionDecision,
    )
    result=review_original_d18_load_function(
        program,prefix,session_id=session_id,
        config=gate["method_profile"]["document"])
    analysis=history[analysis_idx]
    expected=PostNormalFunctionDecision(
        result.outcome,result.reason,
        review_reference=result.tested_use_reference,
        charge_off_witness=receipt["off_witness"],
        charge_off_at_s=float(receipt["observed_at_s"]),
        load_test_evidence=result.to_document()).to_document()
    qualified=(result.reason!="original_load_test_not_qualified")
    if (not qualified or analysis.get("visit")!=1
            or analysis.get("outcome")!=result.outcome
            or not isinstance(analysis.get("observed"),Mapping)
            or analysis["observed"].get("post_normal_function")!=expected
            or not isinstance(analysis.get("condition_evaluations"),list)
            or len(analysis["condition_evaluations"])!=1
            or analysis["condition_evaluations"][0].get("target")!=specialty["id"]):
        return None
    if result.outcome=="NO_EFFECT":
        if (analysis.get("next_stage")!=specialty["id"]
                or analysis["condition_evaluations"][0].get("status")!="MATCH"):
            return None
        suffix=history[analysis_idx+1:]
        if len(suffix)!=len(tail):
            return None
        from runtime.charge.programs.research_postdesulf_main import (
            original_desulf_terminal_verified,
        )
        recovery_review=next((m for m in method_reviews or ()
                              if isinstance(m,Mapping)
                              and m.get("stage_id")==specialty["id"]
                              and m.get("intent") in ("recovery","conditioning")),None)
        if (recovery_review is None
                or not original_desulf_terminal_verified(
                    program,suffix[0],specialty,
                    source=recovery_review,session_id=session_id)):
            return None
        previous=suffix[0]
        if len(suffix)!=len(tail):
            return None
        from runtime.charge.programs.research_postload_passive import (
            original_postload_passive_visit,
        )
        for stage,event in zip(tail[:-1],suffix[1:]):
            if (previous.get("next_stage")!=stage["id"]
                    or not original_postload_passive_visit(
                        event,stage=stage,visit=1,session_id=session_id,
                        battery_id=program["battery_id"])):
                return None
            previous=event
        if previous.get("next_stage")!=target_id:
            return None
    else:
        if (analysis.get("next_stage")!=target_id
                or analysis["condition_evaluations"][0].get("status")!="NO_MATCH"
                or len(history)!=analysis_idx+1):
            return None
    return first


__all__=[
    "postload_function_recharge_stages",
    "original_postload_function_recharge_boundary",
]
