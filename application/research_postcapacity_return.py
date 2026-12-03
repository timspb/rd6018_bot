"""D11 original D18 post-CAPACITY return-to-service state, not an actuator.

After a controlled FULL capacity discharge the battery is no longer in the
pretest model-charged state. An early ANALYSIS/DISPOSITION route must NOT be
presented as return-to-service-ready. Only subsequent original completed
NORMAL model charge and original reviewed manufacturer FINISH (if bound)
can remove the *missing-charge* warning; neither proves usable SOC/function.
"""
from __future__ import annotations

from collections.abc import Mapping


def _original_physical_model_terminal(event,*,battery_id):
    if (not isinstance(event,Mapping)
            or event.get("outcome")!="COMPLETED"):
        return False
    observed=event.get("observed")
    terminal=observed.get("native_model_terminal") if isinstance(
        observed,Mapping) else None
    if not isinstance(terminal,Mapping):
        return False
    witness=terminal.get("off_witness")
    return (terminal.get("source")=="execution_port_native_r18_off"
            and terminal.get("battery_id")==battery_id
            and isinstance(terminal.get("session_id"),str)
            and bool(terminal["session_id"])
            and isinstance(witness,str)
            and witness.startswith("execution-port-off:")
            and event.get("verified_off_reference")==witness
            and terminal.get("model_full_charge_qualified") is False
            and terminal.get("postcharge_rest_qualified") is False)


def _original_manufacturer_finish(event,*,battery_id,native_id,finish_id,
                                  method_reference,native_terminal_witness):
    """Three distinct original OFF witnesses and original watchdog clear."""
    if (not isinstance(event,Mapping)
            or event.get("stage")!=finish_id
            or event.get("outcome")!="COMPLETED"):
        return False
    observed=event.get("observed")
    result=observed.get("model_finish") if isinstance(observed,Mapping) else None
    if not isinstance(result,Mapping):
        return False
    refs=tuple(result.get(key) for key in (
        "main_off_witness","endpoint_off_witness","terminal_off_witness"))
    return (result.get("battery_id")==battery_id
            and isinstance(result.get("session_id"),str)
            and bool(result["session_id"])
            and result.get("native_stage_id")==native_id
            and result.get("finish_stage_id")==finish_id
            and result.get("method_reference")==method_reference
            and result.get("terminal_off_witness")==native_terminal_witness
            and result.get("watchdog_clear_confirmed") is True
            and len(set(refs))==3
            and all(isinstance(ref,str)
                    and ref.startswith("execution-port-off:")
                    for ref in refs)
            and event.get("verified_off_reference")==refs[-1])


def original_postcapacity_charge_state(program,history):
    """Read the exact immutable original D18 route after the LAST FULL load.

    Return (state, last_capacity_stage, completed_recharge_stage), where
    state is either NOT_APPLICABLE, RECHARGE_REQUIRED, or
    MODEL_CHARGE_AFTER_CAPACITY_OBSERVED. All state is historical; this
    never certifies current OFF, full SOC, suitability or the next START.
    """
    if (not isinstance(program,Mapping)
            or not isinstance(program.get("stages"),list)
            or not isinstance(program.get("battery_id"),str)
            or not isinstance(history,(tuple,list))):
        raise ValueError("original D18 programme and history required")
    stages={stage["id"]:stage for stage in program["stages"]
            if isinstance(stage,Mapping) and "id" in stage}
    last=None
    for index,event in enumerate(history):
        if not isinstance(event,Mapping):
            raise ValueError("malformed original D18 history")
        method=stages.get(event.get("stage"))
        if method is None:
            raise ValueError("unknown original D18 stage")
        if method.get("operation")=="capacity" and event.get("outcome")=="COMPLETED":
            observed=event.get("observed")
            discharge=observed.get("discharge") if isinstance(observed,Mapping) else None
            if (not isinstance(discharge,Mapping)
                    or discharge.get("finalized_result")!="FULL_PROTOCOL_RESULT"
                    or discharge.get("off_proven") is not True):
                raise ValueError("FULL original D18 CAPACITY terminal missing")
            last=index
    if last is None:
        return ("NOT_APPLICABLE",None,None)
    load_id=history[last]["stage"]
    after=_completed_original_model_charge_after(
        program,history,last)
    return (("MODEL_CHARGE_AFTER_CAPACITY_OBSERVED",load_id,after)
            if after is not None else ("RECHARGE_REQUIRED",load_id,None))


def _completed_original_model_charge_after(program,history,last_index):
    """Existing original model terminal/FINISH physical proof after ANY load."""
    stages={stage["id"]:stage for stage in program["stages"]}
    battery=program["battery_id"]
    tail=history[last_index+1:]
    ordered=program["stages"]
    required={}
    for i,stage in enumerate(ordered):
        if stage["operation"]!="finish":
            continue
        if i<1 or ordered[i-1]["operation"]!="native":
            raise ValueError("original manufacturer FINISH unpaired")
        required[ordered[i-1]["id"]]=stage["id"]
    for index,event in enumerate(tail):
        method=stages.get(event.get("stage"))
        if method is None:
            raise ValueError("unknown original D18 method")
        if (method["operation"]!="native"
                or not _original_physical_model_terminal(event,battery_id=battery)):
            continue
        finish_id=required.get(event["stage"])
        if finish_id is not None and (
                index+1>=len(tail)
                or not _original_manufacturer_finish(
                    tail[index+1],battery_id=battery,
                    native_id=event["stage"],finish_id=finish_id,
                    method_reference=stages[finish_id]["method_reference"],
                    native_terminal_witness=event["observed"][
                        "native_model_terminal"]["off_witness"])):
            continue
        return event["stage"]
    return None


__all__=["original_postcapacity_charge_state",
         "_completed_original_model_charge_after"]
