"""D34 full Native charge as ONE original model-stage owner, not a new charger.

The original START transaction has already locked the canonical ExecutionPort
and preflighted the battery. This adapter postpones its one physical enable
until the original D18 research cursor reaches the pinned Native stage.
Afterwards the UNCHANGED production charge-session stage body owns PREP,
MAIN, safety, and normal terminal. D34 cannot declare that owner's endpoint.

Whole Native NORMAL charge is supported here; the existing manufacturer
FINISH is paired by the original D08 Step/watchdog owner per reviewed charge.
Recovery DESULF/MIX need their own positive physical method contracts.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any

from application.start_transaction_service import (
    _select_initial_auto_target,
    build_start_execution_intent,
    execution_identity_for_start,
)
from application.recipe_policy import chemistry_for_profile
from pb_domain import BatteryIdentity,ChargeContext,ChargeIntent
from recipe_engine import select_recipe_envelope
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from runtime.charge.programs.native_recipe_session import select_native_recipe_version
from runtime.safety.output_policy import snapshot_from_live
from application.main_post_off_rest_receipt import RECEIPT_KEY


@dataclass(frozen=True)
class OriginalNativeStage:
    session_id: str
    stage_id: str
    visit: int
    program_id: str
    revision: int
    started_wall_s: float
    enabled: bool = True
    initial_observation: Any = None


def resolve_original_native_stage(stage,program,*,library,profile,intent):
    if (stage.get("operation")!="native"
            or stage.get("completion") is not None
            or stage.get("max_visits")!=1):
        raise ValueError("whole Native model charge requires one unmodified owner endpoint")
    doc=stage["recipe"]
    bound=program["bindings"].get(stage["id"])
    if (not isinstance(bound,dict) or bound.get("kind")!="native"
            or bound.get("version")!=doc["version"]):
        raise ValueError("immutable Native method reference not bound")
    selected=select_native_recipe_version(
        library,doc["name"],doc["version"],profile=profile,intent=intent)
    draft=library.load(doc["name"],doc["version"])
    requested_intent=getattr(intent,"value",intent)
    if bound.get("document")!=draft.as_document():
        raise ValueError("original Native method identity/protocol mismatch")
    if requested_intent!=ChargeIntent.NORMAL.value:
        # Recovery/Conditioning is admitted ONLY as the same original full
        # Native model with a pinned, independently reviewed MIX endpoint.
        from application.research_mix_existing_owner import reviewed_mix_pair
        pair=reviewed_mix_pair(program)
        if (requested_intent not in (
                ChargeIntent.RECOVERY.value,ChargeIntent.CONDITIONING.value)
                or pair is None or pair[0]["id"]!=stage["id"]):
            raise ValueError("original recovery Native stage needs reviewed MIX owner")
    return selected


async def begin_original_native_stage(
    host:Any,*,stage,program,port,native_live,
    voltage:float,current:float,temp_ext:float|None,ah:float,
    now_s:float,
):
    """The original ExecutionPort.enable for an already-approved D18 visit.

    Write the command intent to the SAME canonical session BEFORE physical
    dispatch. Never replay a command after uncertainty or via auto-restore.
    """
    if (getattr(host,"_research_native_stage_binding",None) is not None
            or getattr(host,"_research_native_enable_pending",None) is not None
            or not isinstance(temp_ext,(int,float))
            or not isfinite(temp_ext)
            or not isinstance(now_s,(int,float)) or not isfinite(now_s)
            or host.current_stage==host.STAGE_DONE):
        raise ValueError("original Native stage owner not idle/qualified")
    library=getattr(host,"_research_native_library",None)
    if not isinstance(library,NativeRecipeDraftLibrary):
        raise ValueError("original Native draft library not bound")
    selected=resolve_original_native_stage(
        stage,program,library=library,profile=host.battery_type,
        intent=host._v2_intent)
    if port is not getattr(host,"_research_execution_port",None):
        raise ValueError("original stage ExecutionPort changed")
    port.authorize_managed_start()
    await port.verify_managed_start_output_contract()
    actual=await port.read_live()
    snapshot=snapshot_from_live(actual)
    if (snapshot is None or snapshot.output_on or
            voltage<0 or current<0):
        raise ValueError("original Native first SET needs fresh physically OFF source")
    battery=BatteryIdentity(
        battery_id=host._v2_battery_id,
        chemistry=chemistry_for_profile(host.battery_type),
        nominal_capacity_ah=float(host.ah_capacity))
    envelope=select_recipe_envelope(
        ChargeContext(identity=battery,intent=host._v2_intent,
                      condition=host._v2_condition_before),
        expert_high_voltage=False)
    from application.research_native_reentry import initialize_original_recharge
    initialize_original_recharge(host,stage,program,now_s=now_s,ah=ah)
    # Bind the actual immutable recipe BEFORE choosing its original targets.
    host._native_recipe_session_selection=selected
    requested_v,requested_i,_=_select_initial_auto_target(
        None,battery_v=snapshot.battery_voltage_v,
        temp_ext=snapshot.temp_ext_c,ah_now=ah,
        controller=host,now_s=now_s)
    guard=getattr(host,"_main_current_guard",None)
    if (requested_v>envelope.main_voltage_ceiling_v
            or requested_i<=0
            or (guard is not None and host.current_stage==host.STAGE_MAIN
                and requested_i>guard.hardware_limit_a)
            or abs(host._research_cap_current(requested_i)-requested_i)>1e-6
            or ("current_a" in stage["limits"]
                and requested_i>stage["limits"]["current_a"])
            or ("voltage_v" in stage["limits"]
                and requested_v>stage["limits"]["voltage_v"])):
        raise ValueError("Native original target outside qualified research/recipe limits")
    from application.research_native_initial_observation import capture_original_native_initial
    initial=capture_original_native_initial(
        session_id=host._v2_trace_session_id,battery_id=host._v2_battery_id,
        stage_id=stage["id"],visit=host._research_stage_key[2],
        observed_at_s=now_s,snapshot=snapshot,
        requested_voltage_v=requested_v,requested_current_a=requested_i)
    identity=execution_identity_for_start(
        controller_context=host.recovery_trace_context,
        event_context=None,pending_battery_id=host._v2_battery_id,
        mode="RESEARCH_NATIVE")
    if identity.session_id!=host._v2_trace_session_id:
        raise ValueError("original Native START session mismatch")
    identity.trace_id=f"{identity.trace_id}:{stage['id']}:{host._research_stage_key[2]}"
    command=build_start_execution_intent(
        voltage_v=requested_v,current_a=requested_i,
        mode="RESEARCH_NATIVE",identity=identity,
        limits_reference="recipe_envelope")
    key=f"{host._v2_trace_session_id}:{stage['id']}:{host._research_stage_key[2]}"
    host._native_recipe_session_selection=selected
    host._research_native_enable_pending={
        "session_id":host._v2_trace_session_id,
        "stage_id":stage["id"],"visit":host._research_stage_key[2],
        "command":key}
    host._save_session(voltage,current,ah)
    from runtime.charge.persistence import read_canonical_session,SESSION_FILE
    from application.research_program_checkpoint import SESSION_KEY
    recorded=read_canonical_session(SESSION_FILE) or {}
    if (recorded.get(SESSION_KEY,{}).get("pending_native_enable_command")
            !=host._research_native_enable_pending):
        raise RuntimeError("original Native ON intent not durably recorded")
    # This is the SAME verified single ExecutionPort.enable used by
    # ordinary START, but under a previously accepted D18 composite START.
    verified=await port.enable(
        command,identity=identity,
        recipe_voltage_ceiling_v=float(envelope.main_voltage_ceiling_v))
    if (not getattr(verified,"verified",False)
            or getattr(verified,"accepted",True) is False):
        raise RuntimeError("original Native physical START outcome uncertain")
    host._research_native_stage_binding=OriginalNativeStage(
        session_id=host._v2_trace_session_id,
        stage_id=stage["id"],visit=host._research_stage_key[2],
        program_id=program["id"],revision=program["version"],
        started_wall_s=now_s,initial_observation=initial)
    pending=host._research_native_enable_pending
    host._research_native_enable_pending=None
    try:
        host._save_session(voltage,current,ah)
        recorded=read_canonical_session(SESSION_FILE) or {}
        checkpoint=recorded.get(SESSION_KEY,{})
        if (checkpoint.get("session_id")!=identity.session_id
                or checkpoint.get("current_stage")!=stage["id"]
                or checkpoint.get("pending_native_enable_command","missing") is not None
                or recorded.get("native_recipe_selection_v1")!=selected.to_document()):
            raise RuntimeError("original Native ON ACK not durably recorded")
    except BaseException:
        host._research_native_enable_pending=pending
        raise
    return host._research_native_stage_binding


def original_native_terminal_off(host,*,path,native_off:bool,now_s:float):
    """Read the real original NORMAL terminal + physical OFF CAS, not an ACK."""
    binding=getattr(host,"_research_native_stage_binding",None)
    if (not isinstance(binding,OriginalNativeStage)
            or host.current_stage!=host.STAGE_DONE or not native_off):
        return None
    from runtime.charge.persistence import read_canonical_session
    recorded=read_canonical_session(Path(path))
    if recorded is None:
        return None
    receipt=recorded.get(RECEIPT_KEY)
    if (recorded.get("v2_trace_session_id")!=binding.session_id
            or recorded.get("v2_battery_id")!=host._v2_battery_id
            or recorded.get("completion_kind")!="terminal"
            or recorded.get("output_intent")!="off"
            or not isinstance(receipt,dict)
            or receipt.get("session_id")!=binding.session_id
            or receipt.get("battery_id")!=host._v2_battery_id
            or receipt.get("source")!="execution_port_native_r18_off"
            or receipt.get("model_full_charge_qualified") is not False
            or receipt.get("postcharge_rest_qualified") is not False
            or type(receipt.get("observed_at_s")) not in (int,float)
            or not binding.started_wall_s<=receipt["observed_at_s"]<=now_s
            or not isinstance(receipt.get("off_witness"),str)
            or not receipt["off_witness"].startswith("execution-port-off:")):
        return None
    return dict(receipt)


def original_main_guard_owns_current_stage(host:Any)->bool:
    """The existing MAIN guard runs only for its actual delegated MAIN stage."""
    cursor=getattr(host,"_research_sequence_cursor",None)
    if cursor is None:
        return True  # unchanged original non-research profile
    binding=getattr(host,"_research_native_stage_binding",None)
    if (not isinstance(binding,OriginalNativeStage)
            or cursor.halted
            or cursor.position>=len(cursor.plan.steps)
            or cursor.plan.steps[cursor.position].reference!=binding.stage_id
            or cursor.plan.battery_id!=getattr(host,"_v2_battery_id",None)
            or getattr(host,"_v2_trace_session_id",None)!=binding.session_id):
        return False
    return (
        host.current_stage==host.STAGE_MAIN
        and getattr(host,"_model_finish_off_pending",False) is not True
        and getattr(host,"_model_finish_continuation_active",False) is not True
        and getattr(host,"_existing_recipe_execution_binding",None) is None
    )


__all__=[
    "OriginalNativeStage","resolve_original_native_stage",
    "begin_original_native_stage","original_native_terminal_off",
    "original_main_guard_owns_current_stage",
]
