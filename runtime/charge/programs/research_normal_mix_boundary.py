"""Original one-START Normal charge to independently reviewed Native MIX.

Read only the ORIGINAL published D18 graph, immutable method review inventory
and actually observed physical R18 OFF. No new method or hardware grant.
"""
from __future__ import annotations

from collections.abc import Mapping


def original_normal_mix_boundary(program,history,target_id,*,reviews):
    if (not isinstance(program,Mapping)
            or not isinstance(history,(tuple,list)) or not history
            or not isinstance(reviews,(tuple,list))):
        return None
    from application.research_mix_existing_owner import reviewed_mix_pair
    from application.research_postcapacity_return import (
        _original_physical_model_terminal,
    )
    pair=reviewed_mix_pair(program)
    if pair is None or pair[0]["id"]!=target_id:
        return None
    sources={x.get("stage_id"):x for x in reviews if isinstance(x,Mapping)}
    mix=sources.get(target_id)
    if (not isinstance(mix,Mapping)
            or mix.get("intent") not in ("recovery","conditioning")
            or mix.get("battery_id")!=program.get("battery_id")):
        return None
    graph={x["id"]:x for x in program["stages"]}
    last=history[-1]
    if not isinstance(last,Mapping) or last.get("next_stage")!=target_id:
        return None
    final=graph.get(last.get("stage"))
    if (not isinstance(final,Mapping)
            or not any(edge.get("to")==target_id
                       for edge in final.get("transitions",()))):
        return None
    physical=None
    for i in range(len(history)-1,-1,-1):
        event=history[i]
        stage=graph.get(event.get("stage")) if isinstance(event,Mapping) else None
        if stage is None:
            return None
        if stage.get("operation") in ("native","finish"):
            physical=i
            break
        if stage.get("operation") not in ("rest","analysis","manual"):
            return None
    if physical is None:
        return None
    first=history[physical]
    stage=graph.get(first["stage"])
    if stage["operation"]=="finish":
        # Manufacturer FINISH is the tail of the preceding NORMAL, not
        # a separately selected Recovery method. It must have completed
        # through the original D08 runner, watchdog and physical R18 OFF
        # before the next independently reviewed MIX can enter.
        from application.research_finish_existing_owner import reviewed_finish_pair
        pair_finish=reviewed_finish_pair(program,finish_id=stage["id"])
        if pair_finish is None or physical<1:
            return None
        complete=first
        observed=complete.get("observed")
        report=observed.get("model_finish") if isinstance(observed,Mapping) else None
        preceding=history[physical-1]
        if (not isinstance(preceding,Mapping)
                or preceding.get("stage")!=pair_finish[0]["id"]
                or preceding.get("next_stage")!=stage["id"]
                or complete.get("visit")!=1
                or complete.get("outcome")!="COMPLETED"
                or not isinstance(report,Mapping)
                or report.get("session_id") is None
                or report.get("native_stage_id")!=preceding["stage"]
                or report.get("finish_stage_id")!=stage["id"]
                or report.get("battery_id")!=program["battery_id"]
                or report.get("method_reference")!=stage["method_reference"]
                or report.get("watchdog_clear_confirmed") is not True):
            return None
        witnesses=[report.get(name) for name in (
            "main_off_witness","endpoint_off_witness","terminal_off_witness")]
        native_observed=preceding.get("observed")
        native_terminal=native_observed.get("native_model_terminal") if (
            isinstance(native_observed,Mapping)) else None
        if (not all(isinstance(w,str) and w.startswith("execution-port-off:")
                    for w in witnesses)
                or len(set(witnesses))!=3
                or complete.get("verified_off_reference")!=witnesses[-1]
                or not isinstance(native_terminal,Mapping)
                or native_terminal.get("session_id")!=report["session_id"]
                or native_terminal.get("off_witness")!=witnesses[-1]):
            return None
        first=preceding
        stage=pair_finish[0]
    before=sources.get(stage["id"])
    if (not isinstance(before,Mapping)
            or before.get("intent")!="normal"
            or before.get("battery_id")!=program.get("battery_id")
            or not _original_physical_model_terminal(
                first,battery_id=program["battery_id"])):
        return None
    terminal=first["observed"]["native_model_terminal"]
    session_id=terminal.get("session_id")
    if not isinstance(session_id,str) or not session_id:
        return None
    # Every optional passive D18 decision between the original NORMAL
    # terminal OFF and the new Recovery/MIX method must actually be
    # visited, have its independent original Native R18 OFF witness and
    # follow the published graph with bounded original D18 visits.
    from runtime.charge.programs.research_postload_passive import (
        original_postload_passive_visit,
    )
    prior=history[physical]
    visited={}
    for event in history[physical+1:]:
        method=graph.get(event.get("stage"))
        if (not isinstance(method,Mapping)
                or method["operation"] not in ("rest","analysis","manual")
                or prior.get("next_stage")!=method["id"]
                or event.get("outcome") not in (
                    "COMPLETED","GOAL_REACHED","PLANNED_DOSE")):
            return None
        count=visited.get(method["id"],0)+1
        if (event.get("visit")!=count
                or count>method.get("max_visits",0)
                or not original_postload_passive_visit(
                    event,stage=method,visit=count,session_id=session_id,
                    battery_id=program["battery_id"])):
            return None
        if method["operation"]=="analysis" and event.get("next_stage")==target_id:
            evaluations=event.get("condition_evaluations")
            if (not isinstance(evaluations,(tuple,list))
                    or not any(isinstance(c,Mapping) and
                               c.get("status") in ("MATCH","NO_MATCH")
                               for c in evaluations)):
                return None
        prior=event
        visited[method["id"]]=count
    return first


def independent_normal_mix_main_epoch(document,old,successor):
    from runtime.charge.strategy.main_current_guard import MainCurrentGuard
    if (not isinstance(document,Mapping)
            or not isinstance(old,MainCurrentGuard)
            or not isinstance(successor,MainCurrentGuard)
            or document.get("stage")!="Подготовка"
            or document.get("v2_intent") not in ("recovery","conditioning")
            or old.fault is not None or old.pending is not None
            or old.last_output_on is True
            or successor.fault is not None or successor.pending is not None
            or successor.last_output_on is not False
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
            or snap.get("outer_start_intent")!="normal"
            or snap.get("session_id")!=old.session_id
            or snap.get("battery_id")!=old.battery_id
            or snap.get("halted") is not False
            or snap.get("finished") is not False
            or snap.get("resumed_automatically") is not False
            or snap.get("pending_off_command") is not None
            or snap.get("pending_native_enable_command") is not None):
        return False
    stage=snap.get("current_stage")
    evidence=original_normal_mix_boundary(
        snap.get("program_snapshot"),snap.get("stage_results"),
        stage,reviews=snap.get("method_reviews_v1"))
    if evidence is None:
        return False
    visits=snap.get("stage_visits")
    if not isinstance(visits,Mapping):
        return False
    count=visits.get(stage,0)
    if type(count) is not int:
        return False
    return (successor.segment_id==
            f"{old.session_id}:MAIN:{stage}:{count+1}")


__all__=["original_normal_mix_boundary","independent_normal_mix_main_epoch"]
