"""D34 read-only original D18 research programme progress and outcomes.

Never opens a hardware port, infers current OFF from the historical session
snapshot, grants START, or turns a capacity delta into proof of recovery.
Only the existing validated canonical D18 checkpoint is authoritative.
"""
from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Mapping


@dataclass(frozen=True)
class ResearchProgramStatus:
    session_id:str
    battery_id:str
    program_id:str
    version:int
    status:str
    current_stage:str|None
    current_operation:str|None
    total_completed:int
    total_plan_stages:int
    original_visits:tuple
    last_events:tuple
    capacity_pair:dict|None
    completed_physical_treatments:tuple
    observed_charge_ah:float
    observed_discharge_ah:float
    physically_verified_now:bool=False
    actuators_enabled_by_report:bool=False
    service_disposition:dict|None=None
    interrupted_load_warning:str|None=None
    post_normal_function:dict|None=None


def _evidence(event,program):
    if not isinstance(event,Mapping):
        return None
    stages=program.get("stages",())
    stage=next((x for x in stages if x.get("id")==event.get("stage")),None)
    if stage is None:
        return None
    operation=stage.get("operation")
    observed=event.get("observed")
    if not isinstance(observed,Mapping):
        return None
    if operation=="desulf":
        original=observed.get("model_desulf")
        if (isinstance(original,dict)
                and original.get("budget_retirement_reference")
                and original.get("physical_off_witness")):
            return ("DESULF",event.get("stage"),original["physical_off_witness"])
    if operation=="mix":
        original=observed.get("model_mix")
        if (isinstance(original,dict)
                and original.get("independent_mix_off_witness")):
            return ("MIX",event.get("stage"),original["independent_mix_off_witness"])
    if operation=="step" and stage.get("recovery_method")=="R01":
        original=observed.get("model_r01")
        off=event.get("verified_off_reference")
        if (isinstance(original,dict)
                and isinstance(off,str) and off.startswith("execution-port-off:")
                and original.get("physical_off_witness")==off
                and original.get("budget_retirement_reference")
                and original.get("completed_phases")):
            return ("R01",event.get("stage"),off)
        return None
    if operation=="step":
        off=event.get("verified_off_reference")
        if (isinstance(off,str) and off.startswith("execution-port-off:")
                and event.get("outcome") in (
                    "COMPLETED","GOAL_REACHED","PLANNED_DOSE")):
            return ("STEP",event.get("stage"),off)
    return None


def original_research_status(document,*,session_id:str,battery_id:str|None=None):
    """Build read-only operator projection only from validated original session."""
    from application.research_program_checkpoint import inspect_research_checkpoint
    if (type(session_id) is not str or not session_id
            or not isinstance(document,dict)
            or document.get("v2_trace_session_id")!=session_id):
        return None
    review=inspect_research_checkpoint(document,session_id=session_id)
    if review.get("status")=="NOT_FOUND":
        return None
    if battery_id is not None and review.get("battery_id")!=battery_id:
        return None
    snapshot=document["research_composite_session_v1"]
    program=snapshot["program_snapshot"]
    events=review["events"]
    current=review["current_stage"]
    lookup={x["id"]:x["operation"] for x in program["stages"]}
    observed=review.get("observed_program_dose") or {}
    capacity=next((e["observed"]["capacity_comparison"]
                   for e in reversed(events)
                   if isinstance(e.get("observed"),dict)
                   and isinstance(e["observed"].get("capacity_comparison"),dict)),None)
    treatments=tuple(evidence for event in events
                     if (evidence:=_evidence(event,program)) is not None)
    return ResearchProgramStatus(
        session_id=session_id,
        battery_id=review["battery_id"],
        program_id=review["program_id"],
        version=review["version"],
        status=review["status"],
        current_stage=current,
        current_operation=lookup.get(current),
        total_completed=len(events),
        total_plan_stages=len(program["stages"]),
        original_visits=tuple(sorted(review["stage_visits"].items())),
        last_events=tuple((e["stage"],e["outcome"]) for e in events[-3:]),
        capacity_pair=dict(capacity) if capacity is not None else None,
        interrupted_load_warning=(
            "D18_LOAD_INTERRUPTED_OFF_AND_SOC_UNVERIFIED"
            if (review["status"] in (
                    "STOP_AND_REVIEW","RECONCILE_UNCERTAIN_OFF",
                    "RECONCILE_UNCERTAIN_ON")
                and lookup.get(current) in ("capacity","bw_discharge"))
            else None),
        completed_physical_treatments=treatments,
        post_normal_function=next((
            dict(e["observed"]["post_normal_function"])
            for e in reversed(events)
            if isinstance(e.get("observed"),Mapping)
            and isinstance(e["observed"].get("post_normal_function"),Mapping)
            and e["observed"]["post_normal_function"].get("outcome") in (
                "COMPLETED","GOAL_REACHED","NO_EFFECT")
        ),None),
        observed_charge_ah=float(observed.get("observed_charge_ah") or 0.),
        observed_discharge_ah=float(observed.get("observed_discharge_ah") or 0.),
        service_disposition=next((
            dict(e["observed"]["service_disposition"])
            for e in reversed(events)
            if isinstance(e.get("observed"),Mapping)
            and isinstance(e["observed"].get("service_disposition"),Mapping)
        ),None),
    )


__all__=["ResearchProgramStatus","original_research_status"]
