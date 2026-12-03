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


def reviewed_finish_pairs(program:Mapping)->tuple[tuple[dict,dict],...]:
    """Typed per-visit Native -> original model FINISH handoffs.

    One immutable reviewed manufacturer's method may be applied to multiple
    independently prepared model charges, each having its OWN original Step
    journal, edge watchdog, observed MAIN endpoint and terminal OFF.
    """
    stages=program["stages"]
    pairs=[]
    for index,finish in enumerate(stages):
        if finish["operation"]!="finish":
            continue
        if index<1 or stages[index-1]["operation"]!="native":
            raise ValueError("model FINISH must extend preceding whole Native NORMAL")
        native=stages[index-1]
        if (native.get("transitions")!=[{"to":finish["id"]}]
                or native.get("max_visits")!=1 or finish.get("max_visits")!=1
                or finish.get("completion") is not None
                or native.get("completion") is not None):
            raise ValueError("model FINISH needs unique non-repeating Native successor")
        method=finish.get("method_profile")
        bound=program["bindings"].get(finish["id"])
        if (not isinstance(method,dict) or method.get("kind")!="finish"
                or not isinstance(bound,dict) or bound.get("kind")!="finish"
                or not isinstance(bound.get("document"),dict)):
            raise ValueError("model FINISH requires exact pinned manufacturer program")
        pairs.append((native,finish))
    if pairs:
        method=pairs[0][1]
        if any(finish["method_reference"]!=method["method_reference"]
               or program["bindings"][finish["id"]]["document"]!=
                    program["bindings"][method["id"]]["document"]
               for _,finish in pairs[1:]):
            raise ValueError("independent model FINISH method mismatch")
    return tuple(pairs)


def reviewed_finish_pair(program:Mapping,*,native_id=None,finish_id=None):
    """Select a specific original visit, or the first pair for old callers."""
    pairs=reviewed_finish_pairs(program)
    if not pairs:
        return None
    if native_id is not None:
        return next((pair for pair in pairs if pair[0]["id"]==native_id),None)
    if finish_id is not None:
        return next((pair for pair in pairs if pair[1]["id"]==finish_id),None)
    return pairs[0]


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
    methods=getattr(candidate,"_research_method_reviews",None)
    owner_method=next((m for m in methods if m.stage_id==native["id"]),
                      None) if methods is not None else None
    if methods is not None and owner_method is None:
        raise ValueError("manufacturer NORMAL method independent review missing")
    plan=await prepare_start_main_finish(
        port=port,app=app,pending=pending,
        started_at_s=started_at_s,
        trace_session_id=candidate._v2_trace_session_id,
        safety_context=SafetyContext(
            telemetry_state="FRESH",lease_state="V2_PHYSICAL_OWNER",
            verification_state="REQUIRED",limits_reference="recipe_envelope"),
        voltage_ceiling_v=voltage_ceiling_v,
        selected_recipe=None,selected_native=None,
        method_review_id=owner_method.review_id if owner_method else None,
    )
    if plan is None:
        raise ValueError(
            "original manufacturer model FINISH edge/watchdog/source not admitted")
    actual=plan.review.program
    for later_native,later_finish in reviewed_finish_pairs(program)[1:]:
        if (later_finish["method_reference"]!=plan.review.evidence_reference
                or program["bindings"][later_finish["id"]]["document"]!=asdict(actual)
                or ("voltage_v" in later_finish["limits"]
                    and actual.voltage_upper_v>later_finish["limits"]["voltage_v"])
                or ("current_a" in later_finish["limits"]
                    and actual.current_upper_a>later_finish["limits"]["current_a"])
                or ("temperature_c" in later_finish["limits"]
                    and actual.battery_temp_upper_c>later_finish["limits"]["temperature_c"])
                or later_native["limits"]["max_s"]<
                    actual.max_wall_s+plan.physical_off_upper_s):
            raise ValueError("repeated model FINISH differs from pinned manufacturer method")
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
    binding=getattr(host,"_research_native_stage_binding",None)
    pair=reviewed_finish_pair(json.loads(
        host._research_sequence_cursor.plan.research_document_json),
        native_id=getattr(binding,"stage_id",None))
    if pair is None or getattr(host,"_research_model_finish_plan",None) is not plan:
        return False
    native,finish=pair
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
    active=getattr(host,"_research_native_stage_binding",None)
    pair=reviewed_finish_pair(json.loads(
        host._research_sequence_cursor.plan.research_document_json),
        native_id=getattr(active,"stage_id",None))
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
    pair=reviewed_finish_pair(program,finish_id=stage["id"])
    if pair is None:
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
    "ResearchFinishResult","reviewed_finish_pair","reviewed_finish_pairs",
    "preflight_original_research_finish",
    "scoped_research_model_finish","capture_original_finish_completion",
    "verified_prior_finish",
]
