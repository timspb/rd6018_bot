"""Original charge-session D34 D18 cursor projection; ONE atomic writer.

The existing session_atomic.complete_session_document invokes this pure
projection BEFORE its canonical write. No second DB or actuator. A restored
snapshot can be READ, never physically resumed or used as fresh R18 proof.
"""
from __future__ import annotations

from collections import Counter
import json
from math import isfinite
from typing import Any,Mapping

from runtime.discharge.sequence import SequenceCursor

SESSION_KEY="research_composite_session_v1"


def _observed_totals(stage_results):
    """Sum only existing owner-integrated observed intervals, by direction."""
    fields=("charge_ah","charge_wh","discharge_ah","discharge_wh")
    total={key:0. for key in fields}
    qualified_counts={"charge":0,"discharge":0}
    for item in stage_results:
        observed=item.get("observed")
        if not isinstance(observed,Mapping):
            continue
        charged=observed.get("charge_exposure")
        if isinstance(charged,Mapping):
            for target,source in (("charge_ah","estimated_ah"),
                                  ("charge_wh","estimated_wh")):
                value=charged.get(source)
                if type(value) not in (int,float) or not isfinite(value) or value<0:
                    raise ValueError("unqualified owner RD observed dose")
                total[target]+=float(value)
            qualified_counts["charge"]+=int(charged.get("accepted_intervals",0))
        discharged=observed.get("discharge")
        if isinstance(discharged,Mapping):
            for target,source in (("discharge_ah","observed_ah"),
                                  ("discharge_wh","observed_wh")):
                value=discharged.get(source)
                if type(value) not in (int,float) or not isfinite(value) or value<0:
                    raise ValueError("unqualified owner D18 observed dose")
                total[target]+=float(value)
            qualified_counts["discharge"]+=1
    return {"observed_"+key:total[key] for key in fields} | {
        "rd_accepted_intervals":qualified_counts["charge"],
        "d18_qualified_visits":qualified_counts["discharge"],
        "full_exposure_coverage_proven":False,
        "capacity_from_unknown_soc":False,
    }


def project_research_cursor(host:Any)->dict|None:
    cursor=getattr(host,"_research_sequence_cursor",None)
    if cursor is None:
        return None
    if not isinstance(cursor,SequenceCursor) or cursor.plan.research_document_json is None:
        raise ValueError("unrecognized research cursor attached to charge owner")
    owner_sid=getattr(host,"_v2_trace_session_id",None)
    owner_bid=getattr(host,"_v2_battery_id",None)
    if (type(owner_sid) is not str or not owner_sid
            or owner_bid!=cursor.plan.battery_id):
        raise ValueError("research cursor differs from original charge session identity")
    document=json.loads(cursor.plan.research_document_json)
    if document.get("battery_id")!=owner_bid:
        raise ValueError("research snapshot battery changed")
    current=cursor.plan.steps[cursor.position] if (
        cursor.position<len(cursor.plan.steps)) else None
    pending=getattr(host,"_research_off_pending",None)
    native_pending=getattr(host,"_research_native_enable_pending",None)
    if native_pending is not None and (
            type(native_pending) is not dict or
            set(native_pending)!={"session_id","stage_id","visit","command"}):
        raise ValueError("invalid original Native ON pending evidence")
    if pending is not None and (
            type(pending) is not dict
            or set(pending)!={"action_id","stage","visit","reason"}):
        raise ValueError("invalid original OFF pending evidence")
    from application.research_mix_existing_owner import ResearchMixResult
    mix_receipt=getattr(host,"_research_mix_completed",None)
    if mix_receipt is not None and (
            not isinstance(mix_receipt,ResearchMixResult)
            or mix_receipt.session_id!=owner_sid
            or mix_receipt.battery_id!=owner_bid):
        raise ValueError("unbound original MIX physical OFF receipt")
    from application.research_method_reviews import MethodReviewBinding
    methods=getattr(host,"_research_method_reviews",None)
    if methods is not None and (
            not isinstance(methods,tuple)
            or any(not isinstance(m,MethodReviewBinding)
                   or m.battery_id!=owner_bid
                   or m.stage_id not in {x["id"] for x in document["stages"]}
                   for m in methods)):
        raise ValueError("unbound original immutable method review inventory")
    start_intent=getattr(host,"_research_original_start_intent",None)
    if start_intent is not None and (
            start_intent!="normal" or not methods):
        raise ValueError("invalid original research START intent")
    return {
        "schema":1,"session_id":owner_sid,"battery_id":owner_bid,
        "program_id":document["id"],"program_version":document["version"],
        "program_snapshot":document,   # complete frozen method/revision bindings
        **({"method_reviews_v1":[m.to_document() for m in methods]}
           if methods is not None else {}),
        **({"outer_start_intent":start_intent}
           if start_intent is not None else {}),
        "cursor_position":cursor.position,
        "current_stage":current.reference if current else None,
        "completed":list(cursor.completed),
        "stage_results":list(cursor.research_stage_history),
        "stage_visits":dict(Counter(cursor.completed)),
        "completed_discharge_sessions":list(cursor.completed_discharge_sessions),
        "observed_program_dose":_observed_totals(cursor.research_stage_history),
        "pending_off_command":dict(pending) if pending is not None else None,
        "pending_native_enable_command":(
            dict(native_pending) if native_pending is not None else None),
        "completed_mix_physical_off":(
            mix_receipt.to_document() if mix_receipt is not None else None),
        "halted":cursor.halted,
        "finished":current is None and not cursor.halted,
        "resumed_automatically":False,
        "physical_output_state_verified_now":False,
        "allow_hardware_activation":False,
    }


def inspect_research_checkpoint(original_document:Mapping[str,Any],
                                *,session_id:str,
                                expected_program:Mapping[str,Any]|None=None)->dict:
    if type(original_document) is not dict:
        raise ValueError("canonical original charge session document required")
    frozen=original_document.get(SESSION_KEY)
    if type(frozen) is not dict:
        return {"session":session_id,"status":"NOT_FOUND","events":[]}
    original={"schema","session_id","battery_id","program_id","program_version",
              "program_snapshot","cursor_position","current_stage","completed",
              "stage_results","stage_visits","completed_discharge_sessions",
              "halted","finished","resumed_automatically",
              "physical_output_state_verified_now","allow_hardware_activation"}
    extended={"observed_program_dose","pending_off_command"}
    native_extended=extended|{"pending_native_enable_command"}
    mix_extended=native_extended|{"completed_mix_physical_off"}
    allowed_shapes=(original,original|extended,original|native_extended,
                    original|mix_extended)
    allowed_with_method=tuple(
        shape|{"method_reviews_v1"} for shape in allowed_shapes)
    if (set(frozen) not in (
            *allowed_shapes,*allowed_with_method,
            *(shape|{"outer_start_intent"} for shape in allowed_with_method))
            or frozen["schema"]!=1
            or frozen["session_id"]!=session_id
            or original_document.get("v2_trace_session_id")!=session_id
            or original_document.get("v2_battery_id")!=frozen["battery_id"]):
        raise ValueError("session-bound composite snapshot identity mismatch")
    program=frozen["program_snapshot"]
    if (type(program) is not dict
            or program.get("id")!=frozen["program_id"]
            or program.get("version")!=frozen["program_version"]
            or program.get("battery_id")!=frozen["battery_id"]
            or (expected_program is not None and program!=expected_program)):
        raise ValueError("composite immutable program snapshot changed")
    from runtime.charge.programs.research_program_schema import (
        validate_research_program,
    )
    canonical=validate_research_program({
        k:v for k,v in program.items() if k!="bindings"})
    if canonical!={k:v for k,v in program.items() if k!="bindings"}:
        raise ValueError("noncanonical saved composition")
    if "outer_start_intent" in frozen and (
            frozen["outer_start_intent"]!="normal"
            or "method_reviews_v1" not in frozen):
        raise ValueError("original outer START intent changed")
    if "method_reviews_v1" in frozen:
        from application.research_method_reviews import MethodReviewBinding
        raw=frozen["method_reviews_v1"]
        if not isinstance(raw,list) or len(raw)>len(program["stages"]):
            raise ValueError("invalid pinned stage reviews")
        reviews=tuple(MethodReviewBinding(**item) for item in raw)
        if (len({item.stage_id for item in reviews})!=len(reviews)
                or any(item.battery_id!=frozen["battery_id"] for item in reviews)
                or [item.stage_id for item in reviews]!=[
                    stage["id"] for stage in program["stages"]
                    if stage["id"] in {m.stage_id for m in reviews}]):
            raise ValueError("original method review inventory mismatch")
    if type(frozen["completed"]) is not list or type(frozen["stage_results"]) is not list:
        raise ValueError("composite history malformed")
    if len(frozen["completed"])!=len(frozen["stage_results"]):
        raise ValueError("composite stage results detached from visits")
    for index,item in enumerate(frozen["stage_results"]):
        if (type(item) is not dict or item.get("stage")!=frozen["completed"][index]
                or type(item.get("visit")) is not int or item["visit"]<1):
            raise ValueError("composite stage history mismatch")
    if (frozen["resumed_automatically"] is not False
            or frozen["allow_hardware_activation"] is not False
            or frozen["physical_output_state_verified_now"] is not False):
        raise ValueError("stale research snapshot cannot authorize actuation")
    computed=_observed_totals(frozen["stage_results"])
    if ("observed_program_dose" in frozen and
            frozen["observed_program_dose"]!=computed):
        raise ValueError("composite observed totals mismatch")
    pending=frozen.get("pending_off_command")
    native_pending=frozen.get("pending_native_enable_command")
    mix_off=frozen.get("completed_mix_physical_off")
    if mix_off is not None:
        from application.research_mix_existing_owner import (
            ResearchMixResult,reviewed_mix_pair,
        )
        pair=reviewed_mix_pair(program)
        if (pair is None or not isinstance(mix_off,dict)
                or set(mix_off)!=set(ResearchMixResult.__dataclass_fields__)
                or mix_off.get("session_id")!=session_id
                or mix_off.get("battery_id")!=frozen["battery_id"]
                or mix_off.get("native_stage_id")!=pair[0]["id"]
                or mix_off.get("mix_stage_id")!=pair[1]["id"]
                or mix_off.get("method_reference")!=pair[1]["method_reference"]
                or not isinstance(mix_off.get("independent_mix_off_witness"),str)
                or not mix_off["independent_mix_off_witness"].startswith(
                    "execution-port-off:")):
            raise ValueError("unbound original MIX physical OFF checkpoint")
    if native_pending is not None and (
            type(native_pending) is not dict or
            set(native_pending)!={"session_id","stage_id","visit","command"}):
        raise ValueError("persisted physical Native ON pending malformed")
    if pending is not None and (
            type(pending) is not dict
            or set(pending)!={"action_id","stage","visit","reason"}):
        raise ValueError("persisted physical OFF pending malformed")
    return {
        "session":session_id,
        "status":("RECONCILE_UNCERTAIN_ON" if native_pending is not None
                  else "RECONCILE_UNCERTAIN_OFF" if pending is not None
                  else "RECIPE_SEQUENCE_FINISHED" if frozen["finished"] is True
                  else "STOP_AND_REVIEW" if frozen["halted"] is True
                  else "RESTORED_INACTIVE_OR_RUNNING_UNVERIFIED"),
        "program_id":frozen["program_id"],
        "version":frozen["program_version"],
        "battery_id":frozen["battery_id"],
        "current_stage":frozen["current_stage"],
        "stage_visits":frozen["stage_visits"],
        "events":frozen["stage_results"],
        "event_count":len(frozen["stage_results"]),
        "observed_program_dose":computed,
        "pending_off_command":pending,
        "pending_native_enable_command":native_pending,
        "completed_mix_physical_off":mix_off,
        "exact_recipe_bindings":program["bindings"],
        "method_reviews_v1":frozen.get("method_reviews_v1",[]),
        "outer_start_intent":frozen.get("outer_start_intent"),
        "physical_output_off_confirmed_now":False,
        "physical_start_authorized":False,
        "chemical_goal_qualified":False,
    }


__all__=["SESSION_KEY","project_research_cursor",
         "inspect_research_checkpoint"]
