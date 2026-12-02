"""D34 model FINISH: an admitted extension of the ORIGINAL NORMAL MAIN owner.

No FINISH algorithm, driver, command scheduler or persistence is implemented
here. Original D08 ModelFinishContinuation, original Step stage owner, original
Native R18 OFF and original edge watchdog retain exclusive authority.
D34 only validates the immutable research topology and consumes an actual
completed original FINISH report, never a generic current-tail predicate.
"""
from __future__ import annotations

from dataclasses import asdict,dataclass
import json
from typing import Mapping

from application.main_finish_continuation import (
    ModelFinishContinuation,prepare_start_main_finish,
)
from application.execution_intent.models import SafetyContext


@dataclass(frozen=True)
class ResearchFinishResult:
    session_id:str
    battery_id:str
    native_stage_id:str
    finish_stage_id:str
    method_reference:str
    method_revision:str
    main_off_witness:str
    endpoint_off_witness:str
    terminal_off_witness:str
    watchdog_clear_confirmed:bool

    def to_document(self)->dict:
        return asdict(self)


def reviewed_finish_pair(program:Mapping)->tuple[dict,dict]|None:
    """Only Native NORMAL -> its original reviewed FINISH, no second ON stage."""
    stages=program["stages"]
    found=[(i,s) for i,s in enumerate(stages) if s["operation"]=="finish"]
    if not found:
        return None
    if len(found)!=1:
        raise ValueError("one original model FINISH method per NORMAL session")
    index,finish=found[0]
    if index<1 or stages[index-1]["operation"]!="native":
        raise ValueError("model FINISH must extend preceding whole Native NORMAL")
    native=stages[index-1]
    if (native.get("transitions")!=[{"to":finish["id"]}]
            or native.get("max_visits")!=1 or finish.get("max_visits")!=1
            or finish.get("completion") is not None
            or any(s["operation"] in
                   ("step","native","main","finish","mix","desulf")
                   for s in stages if s is not native and s is not finish)):
        raise ValueError("model FINISH must be unique non-repeating Native successor")
    method=finish.get("method_profile")
    bound=program["bindings"].get(finish["id"])
    if (not isinstance(method,dict) or method.get("kind")!="finish"
            or not isinstance(bound,dict) or bound.get("kind")!="finish"
            or not isinstance(bound.get("document"),dict)):
        raise ValueError("model FINISH requires exact pinned manufacturer program")
    return native,finish


async def preflight_original_research_finish(
    *,program:dict,app,pending,candidate,port,started_at_s:float,
    voltage_ceiling_v:float,
)->ModelFinishContinuation|None:
    """Use ONLY original D08 MAIN->FINISH physical contract in original START.

    Nonenergizing: the original port reviews a real independent edge upper
    bound. Missing model/edge/watchdog is an admission refusal before START.
    """
    pair=reviewed_finish_pair(program)
    if pair is None:
        return None
    native,finish=pair
    from pb_domain import ChargeIntent
    if pending.intent is not ChargeIntent.NORMAL:
        raise ValueError("manufacturer FINISH requires original NORMAL intent")
    plan=await prepare_start_main_finish(
        port=port,app=app,pending=pending,
        started_at_s=started_at_s,
        trace_session_id=candidate._v2_trace_session_id,
        safety_context=SafetyContext(
            telemetry_state="FRESH",lease_state="V2_PHYSICAL_OWNER",
            verification_state="REQUIRED",limits_reference="recipe_envelope"),
        voltage_ceiling_v=voltage_ceiling_v,
        selected_recipe=None,selected_native=None,
    )
    if plan is None:
        raise ValueError(
            "original manufacturer model FINISH edge/watchdog/source not admitted")
    actual=plan.review.program
    binding=program["bindings"].get(finish["id"])
    if (plan.review.evidence_reference!=finish["method_reference"]
            or binding.get("document")!=asdict(actual)
            or not plan.review.for_battery(plan.battery)
            or actual.source_reference!=finish["method_reference"]):
        raise ValueError("pinned model FINISH is not the current reviewed manufacturer method")
    if (("voltage_v" in finish["limits"]
         and actual.voltage_upper_v>finish["limits"]["voltage_v"])
            or ("current_a" in finish["limits"]
                and actual.current_upper_a>finish["limits"]["current_a"])
            or ("temperature_c" in finish["limits"]
                and actual.battery_temp_upper_c>finish["limits"]["temperature_c"])
            or native["limits"]["max_s"]<
                   actual.max_wall_s+plan.physical_off_upper_s):
        raise ValueError("model FINISH exposure violates published NIR stage bounds")
    if not callable(getattr(port,"execute_model_finish_watchdog_action",None)):
        raise ValueError("original FINISH edge watchdog command unavailable")
    return plan


def scoped_research_model_finish(host,plan:ModelFinishContinuation)->bool:
    """Exception to standalone no-Native binding, only in this exact D34 run."""
    pair=reviewed_finish_pair(json.loads(
        host._research_sequence_cursor.plan.research_document_json))
    if pair is None or getattr(host,"_research_model_finish_plan",None) is not plan:
        return False
    native,finish=pair
    binding=getattr(host,"_research_native_stage_binding",None)
    current=getattr(host,"_native_recipe_session_selection",None)
    return bool(
        binding is not None and current is not None
        and binding.session_id==plan.trace_session_id
        and binding.stage_id==native["id"]
        and binding.visit==1
        and getattr(host,"_v2_trace_session_id",None)==plan.trace_session_id
        and plan.battery.battery_id==host._v2_battery_id
        and finish["method_reference"]==plan.review.evidence_reference
    )


def capture_original_finish_completion(host,binding,*,watchdog_cleared:bool):
    """Snapshot original owner's independently proven OFF+runner+watchdog result."""
    plan=getattr(host,"_research_model_finish_plan",None)
    owner=getattr(binding,"manufacturer_finish_owner",None)
    if (not isinstance(plan,ModelFinishContinuation)
            or plan is not getattr(host,"_model_finish_bound_plan",None)
            or binding.session.state.completed is not True
            or binding.session.state.pending is not None
            or getattr(owner,"endpoint_off_verified",False) is not True
            or watchdog_cleared is not True
            or getattr(host,"_model_finish_watchdog_armed",None) is not False):
        return False
    pair=reviewed_finish_pair(json.loads(
        host._research_sequence_cursor.plan.research_document_json))
    if pair is None:
        return False
    native,finish=pair
    main=getattr(host,"_model_finish_main_off_witness",None)
    first=getattr(owner,"endpoint_off_witness_reference",None)
    last=getattr(owner,"terminal_off_witness_reference",None)
    if (not all(isinstance(x,str) and x.startswith("execution-port-off:")
                for x in (main,first,last))
            or len({main,first,last})!=3
            or owner.review!=plan.review
            or owner.battery_id!=plan.battery.battery_id
            or owner.session_id!=plan.trace_session_id
            or binding.session.recipe.digest!=plan.recipe.digest):
        return False
    host._research_finish_completion=ResearchFinishResult(
        session_id=owner.session_id,
        battery_id=owner.battery_id,
        native_stage_id=native["id"],
        finish_stage_id=finish["id"],
        method_reference=plan.review.evidence_reference,
        method_revision=plan.review.method_revision,
        main_off_witness=main,
        endpoint_off_witness=first,
        terminal_off_witness=last,
        watchdog_clear_confirmed=True,
    )
    return True


def verified_prior_finish(host,*,program:dict,stage:dict,
                          terminal:Mapping|None)->ResearchFinishResult|None:
    pair=reviewed_finish_pair(program)
    if pair is None or stage["id"]!=pair[1]["id"]:
        return None
    result=getattr(host,"_research_finish_completion",None)
    if (not isinstance(result,ResearchFinishResult)
            or result.session_id!=host._v2_trace_session_id
            or result.battery_id!=program["battery_id"]
            or result.native_stage_id!=pair[0]["id"]
            or result.finish_stage_id!=stage["id"]
            or result.method_reference!=stage["method_reference"]
            or result.watchdog_clear_confirmed is not True
            or not isinstance(terminal,Mapping)
            or terminal.get("off_witness")!=result.terminal_off_witness):
        return None
    return result


__all__=[
    "ResearchFinishResult","reviewed_finish_pair",
    "preflight_original_research_finish",
    "scoped_research_model_finish","capture_original_finish_completion",
    "verified_prior_finish",
]
