"""Read-only proof for retaining (never recreating) the original MAIN guard.

A D34 NORMAL program uses PREP as its passive substrate between visits.
Standalone PREP is not a valid guard authority. Only the exact existing
D34 history with a retired Native terminal allows the old journal to remain.
"""
from collections.abc import Mapping


def composite_normal_passive_guard(document):
    if document.get("stage")!="Подготовка" or document.get("v2_intent")!="normal":
        return False
    snap=document.get("research_composite_session_v1")
    if (not isinstance(snap,Mapping)
            or snap.get("session_id")!=document.get("v2_trace_session_id")
            or snap.get("battery_id")!=document.get("v2_battery_id")
            or snap.get("resumed_automatically") is not False):
        return False
    program=snap.get("program_snapshot")
    history=snap.get("stage_results")
    if not isinstance(program,Mapping) or not isinstance(history,list):
        return False
    native_ids={s["id"] for s in program.get("stages",[])
                if isinstance(s,Mapping) and s.get("operation")=="native" and "id" in s}
    for event in reversed(history):
        if not isinstance(event,Mapping) or event.get("stage") not in native_ids:
            continue
        observed=event.get("observed")
        if not isinstance(observed,Mapping):
            return False
        receipt=observed.get("native_model_terminal")
        if not isinstance(receipt,Mapping):
            return False
        off=receipt.get("off_witness")
        return (event.get("outcome")=="COMPLETED"
                and receipt.get("session_id")==snap["session_id"]
                and receipt.get("battery_id")==snap["battery_id"]
                and receipt.get("source")=="execution_port_native_r18_off"
                and isinstance(off,str) and off.startswith("execution-port-off:")
                and event.get("verified_off_reference")==off)
    return False
