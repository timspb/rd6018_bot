"""D34 reviewed MIX bridge to the EXISTING Native RECOVERY charge owner.

This module never selects MIX, sets voltage/current, turns Output ON/OFF or
determines a mixing endpoint. The original MAIN/MIX runtime decides and its
sole ExecutionPort independently confirms the final SAFE_WAIT physical OFF.
D34 records that source-only result as an immutable D18 stage observation.
"""
from __future__ import annotations

from dataclasses import asdict,dataclass
import json
from typing import Mapping

from pb_domain import ChargeIntent
from runtime.charge.evidence.service_assessment import MixObjective
from runtime.charge.programs.native_recipe_session import NativeRecipeSessionSelection


@dataclass(frozen=True)
class ResearchMixResult:
    session_id:str
    battery_id:str
    native_stage_id:str
    mix_stage_id:str
    method_reference:str
    native_recipe_name:str
    native_recipe_version:int
    native_epoch:str
    measured_voltage_v:float
    measured_current_a:float
    measured_temperature_c:float
    independent_mix_off_witness:str

    def to_document(self)->dict:
        return asdict(self)


def reviewed_mix_pair(program:Mapping)->tuple[dict,dict]|None:
    """One exact original recovery Native method with a later passive MIX review."""
    stages=program["stages"]
    visits=[(i,s) for i,s in enumerate(stages) if s["operation"]=="mix"]
    if not visits:
        return None
    if len(visits)!=1 or visits[0][0]<1:
        raise ValueError("one original MIX owner may be reviewed per composite")
    i,mix=visits[0]
    native=stages[i-1]
    from application.research_combined_recovery import reviewed_desulf_mix_program
    combined=reviewed_desulf_mix_program(program)
    if (native["operation"]!="native"
            or native["transitions"]!=[{"to":mix["id"]}]
            or native["max_visits"]!=1 or mix["max_visits"]!=1
            or native.get("completion") is not None
            or mix.get("completion") is not None
            or (any(stage["operation"] in
                   ("step","native","main","finish","mix","desulf")
                   for stage in stages if stage is not native and stage is not mix)
                and not (combined is not None
                         and combined[1] is native
                         and combined[2] is mix))):
        raise ValueError("MIX review must follow one unrepeated whole Native RECOVERY")
    method=mix.get("method_profile")
    bound=program["bindings"].get(mix["id"])
    parent=program["bindings"].get(native["id"])
    if (not isinstance(method,dict) or method.get("kind")!="native"
            or method.get("document")!=native["recipe"]
            or not isinstance(bound,dict) or bound.get("kind")!="native"
            or not isinstance(parent,dict) or parent.get("kind")!="native"
            or bound.get("name")!=parent.get("name")
            or bound.get("version")!=parent.get("version")
            or bound.get("reviewed_document")!=parent.get("document")
            or mix.get("method_reference")!=bound.get("source_recipe")):
        raise ValueError("MIX must use the exact pinned original Native recovery method")
    return native,mix


async def preflight_original_research_mix(*,program,pending,service_review):
    """Reuse current registry review and independent mixing purpose.

    This is only an additional read on the existing original START: the
    battery registry and its original Recovery review remain authoritative.
    """
    pair=reviewed_mix_pair(program)
    if pair is None:
        return
    from battery_registry import latest_service_review
    from application.recipe_policy import chemistry_for_profile
    if pending.intent not in (ChargeIntent.RECOVERY,ChargeIntent.CONDITIONING):
        raise ValueError("reviewed MIX requires the original RECOVERY/CONDITIONING owner")
    if not isinstance(getattr(service_review,"review_id",None),int):
        raise ValueError("MIX requires original current recovery service review")
    record=await latest_service_review(pending.battery_id)
    from application.research_combined_recovery import (
        reviewed_desulf_mix_program,combined_scope,
    )
    combined=reviewed_desulf_mix_program(program)
    expected=combined_scope(program)
    positive_combined=(
        combined is not None
        and record is not None
        and expected is not None
        and record.recipe_scope==expected
        and record.evidence.reviewed_budget is not None
        and record.evidence.desulfation_domain is not None
        and record.evidence.method_reference==combined[0]["method_reference"]
    )
    if (record is None or record.current is not True
            or record.review_id!=service_review.review_id
            or (record.recipe_scope!="default" and not positive_combined)
            or record.intent!=pending.intent
            or record.condition!=pending.condition
            or record.identity.battery_id!=pending.battery_id
            or record.identity.chemistry is not chemistry_for_profile(pending.profile)
            or abs(record.identity.nominal_capacity_ah-pending.capacity_ah)>1e-9
            or not isinstance(record.evidence.mix_objective,MixObjective)
            or not record.evidence.mix_objective.established_for(pending.profile)):
        raise ValueError("original current independent MIX purpose unestablished")
    from runtime.charge.strategy.mix import select_mix_target
    target=select_mix_target(
        profile=pending.profile,capacity_ah=float(pending.capacity_ah))
    mix=pair[1]
    for quantity,field in ((target.voltage_v,"voltage_v"),
                           (target.current_a,"current_a")):
        if field in mix["limits"] and quantity>mix["limits"][field]:
            raise ValueError("pinned research MIX limit under original chemical target")


def scoped_research_mix_objective(host,review,selected)->bool:
    """Exact scope-default D34 bridge, not blanket default-scope MIX access."""
    from application.research_combined_recovery import combined_scope_runtime
    if (not isinstance(selected,NativeRecipeSessionSelection)
            or (review.scope!="default"
                and not combined_scope_runtime(host,review,selected))
            or getattr(host,"_research_session_id",None)!=review.session_id
            or getattr(host,"_research_sequence_cursor",None) is None):
        return False
    try:
        pair=reviewed_mix_pair(json.loads(
            host._research_sequence_cursor.plan.research_document_json))
    except (ValueError,TypeError,KeyError,AttributeError):
        return False
    if pair is None:
        return False
    native,_=pair
    binding=getattr(host,"_research_native_stage_binding",None)
    return bool(
        binding is not None and
        binding.session_id==review.session_id and
        binding.stage_id==native["id"] and
        binding.visit==1 and
        selected.name==native["recipe"]["name"] and
        selected.version==native["recipe"]["version"] and
        selected.base_recipe_id==pair[1]["method_reference"]
    )


def research_native_scope_in_document(document,review,native)->bool:
    """One canonical D34 Native research selection, not a generic default waiver."""
    if not isinstance(native,Mapping) or not isinstance(document,Mapping):
        return False
    if review.scope!="default":
        from application.research_combined_recovery import combined_scope_in_document
        return combined_scope_in_document(document,review,native)
    snapshot=document.get("research_composite_session_v1")
    if (not isinstance(snapshot,Mapping)
            or snapshot.get("session_id")!=review.session_id
            or snapshot.get("battery_id")!=review.battery_id
            or snapshot.get("current_stage") is None
            or not isinstance(snapshot.get("program_snapshot"),Mapping)):
        return False
    try:
        pair=reviewed_mix_pair(snapshot["program_snapshot"])
    except (ValueError,TypeError,KeyError,AttributeError):
        return False
    if pair is None or pair[0]["id"]!=snapshot["current_stage"]:
        return False
    source=pair[0]["recipe"]
    bound=snapshot["program_snapshot"]["bindings"][pair[0]["id"]]
    return (native.get("name")==source["name"]
            and native.get("version")==source["version"]
            and native.get("base_recipe_id")==pair[1]["method_reference"]
            and bound.get("kind")=="native"
            and bound.get("name")==source["name"]
            and bound.get("version")==source["version"])


def original_mix_observed_live(host,*,native_stage,visit,qualified,output_is_on,
                               native_live):
    """Consume only previously qualified original Native R18+I/U/T epoch."""
    if (getattr(host,"current_stage",None)!=getattr(host,"STAGE_MIX",None)
            or output_is_on is not True
            or not isinstance(qualified,Mapping)
            or "exposure_reference" not in qualified
            or qualified.get("source")!="native_rd"
            or qualified.get("quality")!="qualified"):
        return
    from mix_active_authority import mix_authority_session_id
    owner=getattr(host,"_mix_active_authority",None)
    if owner is None:
        return
    try:
        owner_id=mix_authority_session_id(host)
        source=owner._require(owner_id)
        if owner_id is None or source.terminal_reason is not None or not source.active:
            return
    except Exception:
        return
    values=qualified["values"]
    if (values.get("output_on")!=1
            or values.get("protection_code") not in (0,1,2)
            or not all(type(values.get(k)) in (float,int)
                       for k in ("battery_voltage_v","current_a","temperature_c",
                                 "set_voltage_v","set_current_a"))):
        return
    # Stage transition decisions precede the original output SET batch.
    # A Native R18=ON sample with stale pre-MIX Vset is not evidence that
    # the original owner actually applied its physical MIX workpoint.
    target=getattr(host,"_v2_target_voltage_v",None)
    if (type(target) not in (int,float)
            or round(float(values["set_voltage_v"]),2)!=round(float(target),2)):
        return
    try:
        pair=reviewed_mix_pair(json.loads(
            host._research_sequence_cursor.plan.research_document_json))
    except (ValueError,TypeError,KeyError,AttributeError):
        return
    selection=getattr(host,"_native_recipe_session_selection",None)
    if (pair is None or pair[0]["id"]!=native_stage["id"]
            or not isinstance(selection,NativeRecipeSessionSelection)
            or native_stage["recipe"]["name"]!=selection.name
            or native_stage["recipe"]["version"]!=selection.version
            or selection.base_recipe_id!=pair[1]["method_reference"]):
        return
    for field,measurement in (
            ("voltage_v","battery_voltage_v"),
            ("current_a","current_a"),
            ("temperature_c","temperature_c")):
        ceiling=pair[1]["limits"].get(field)
        if ceiling is not None and values[measurement]>ceiling:
            return
    host._research_mix_live_proof={
        "session_id":host._v2_trace_session_id,
        "battery_id":host._v2_battery_id,
        "native_stage_id":native_stage["id"],"visit":visit,
        "native_epoch":qualified["source_epoch"],
        "voltage_v":float(values["battery_voltage_v"]),
        "current_a":float(values["current_a"]),
        "temperature_c":float(values["temperature_c"]),
    }


def record_original_mix_verified_off(host,*,physical_off_witness):
    """Called ONLY by original dispatcher after successful Native R18 OFF."""
    proof=getattr(host,"_research_mix_live_proof",None)
    if (not isinstance(proof,dict)
            or not isinstance(physical_off_witness,str)
            or not physical_off_witness.startswith("execution-port-off:")
            or getattr(host,"current_stage",None)!=getattr(host,"STAGE_SAFE_WAIT",None)
            or proof.get("session_id")!=getattr(host,"_v2_trace_session_id",None)
            or proof.get("battery_id")!=getattr(host,"_v2_battery_id",None)
            or getattr(host,"_research_mix_completed",None) is not None):
        return False
    try:
        pair=reviewed_mix_pair(json.loads(
            host._research_sequence_cursor.plan.research_document_json))
    except (ValueError,KeyError,TypeError,AttributeError):
        return False
    if pair is None or pair[0]["id"]!=proof["native_stage_id"]:
        return False
    native,mix=pair
    selected=getattr(host,"_native_recipe_session_selection",None)
    if (not isinstance(selected,NativeRecipeSessionSelection)
            or selected.name!=native["recipe"]["name"]
            or selected.version!=native["recipe"]["version"]
            or selected.base_recipe_id!=mix["method_reference"]):
        return False
    host._research_mix_completed=ResearchMixResult(
        session_id=proof["session_id"],battery_id=proof["battery_id"],
        native_stage_id=native["id"],mix_stage_id=mix["id"],
        method_reference=mix["method_reference"],
        native_recipe_name=native["recipe"]["name"],
        native_recipe_version=native["recipe"]["version"],
        native_epoch=proof["native_epoch"],
        measured_voltage_v=proof["voltage_v"],
        measured_current_a=proof["current_a"],
        measured_temperature_c=proof["temperature_c"],
        independent_mix_off_witness=physical_off_witness)
    return True


def original_mix_terminal_off(host,*,path,native_off:bool,now_s:float):
    """Verify the ORIGINAL MIX SAFE_WAIT OFF from canonical original session.

    The ordinary runtime would otherwise continue FINAL SAFE_WAIT and may
    request a *new* storage ON. A D34 recovery experiment must instead stop
    at its actual independently proven MIX OFF and proceed to a passive REST.
    No NORMAL full-charge terminal or postcharge-SOC claim is made here.
    """
    from pathlib import Path
    from runtime.charge.persistence import read_canonical_session
    proof=getattr(host,"_research_mix_completed",None)
    binding=getattr(host,"_research_native_stage_binding",None)
    if (not isinstance(proof,ResearchMixResult)
            or not native_off
            or getattr(host,"current_stage",None)!=getattr(host,"STAGE_SAFE_WAIT",None)
            or binding is None
            or binding.session_id!=proof.session_id
            or binding.stage_id!=proof.native_stage_id
            or binding.visit!=1
            or type(now_s) not in (int,float)
            or now_s<=0):
        return None
    try:
        recorded=read_canonical_session(Path(path))
        snapshot=recorded.get("research_composite_session_v1")
        if (recorded.get("v2_trace_session_id")!=proof.session_id
                or recorded.get("v2_battery_id")!=proof.battery_id
                or recorded.get("stage")!=host.STAGE_SAFE_WAIT
                or not isinstance(snapshot,dict)
                or snapshot.get("session_id")!=proof.session_id
                or snapshot.get("current_stage")!=proof.native_stage_id
                or snapshot.get("completed_mix_physical_off")!=proof.to_document()):
            return None
    except (OSError,ValueError,TypeError):
        return None
    return {
        "off_witness":proof.independent_mix_off_witness,
        "source":"original_mix_safe_wait_physical_off",
        "session_id":proof.session_id,
        "battery_id":proof.battery_id,
        "observed_at_s":float(now_s),
        "model_full_charge_qualified":False,
        "postcharge_rest_qualified":False,
        "authorizes_next_stage":False,
    }


def verified_prior_mix(host,*,program,stage,terminal):
    """D18 passively reviews original MIX actuation, observation and OFF."""
    pair=reviewed_mix_pair(program)
    if pair is None or stage["id"]!=pair[1]["id"]:
        return None
    witness=getattr(host,"_research_mix_completed",None)
    if (not isinstance(witness,ResearchMixResult)
            or witness.session_id!=host._v2_trace_session_id
            or witness.battery_id!=program["battery_id"]
            or witness.native_stage_id!=pair[0]["id"]
            or witness.mix_stage_id!=stage["id"]
            or witness.method_reference!=stage["method_reference"]
            or not isinstance(terminal,Mapping)
            or not isinstance(terminal.get("off_witness"),str)
            or terminal.get("source")!="original_mix_safe_wait_physical_off"
            or terminal["off_witness"]!=witness.independent_mix_off_witness
            or terminal.get("model_full_charge_qualified") is not False):
        return None
    return witness


__all__=["ResearchMixResult","reviewed_mix_pair",
         "preflight_original_research_mix","scoped_research_mix_objective",
         "research_native_scope_in_document","original_mix_observed_live",
         "record_original_mix_verified_off","original_mix_terminal_off",
         "verified_prior_mix"]
