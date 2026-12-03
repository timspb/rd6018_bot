"""D34.21 — actual FULL and PARTIAL D18 load exposure before D11.

An actually discharged battery is not silently declared charged merely
because its load was partial, shortened, or not a valid C20 result.
This is ONLY an original D18 historical read model. No actuator, admission,
generic dose threshold, new event journal, or automatic post-safety charging.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass,asdict
from math import isfinite

from application.research_postcapacity_return import (
    _completed_original_model_charge_after,
)


@dataclass(frozen=True)
class PostloadObligation:
    status:str
    last_discharge_stage:str|None
    last_discharge_mode:str|None
    observed_ah:float
    observed_wh:float
    terminal_off_proven:bool
    subsequent_model_charge_stage:str|None
    last_full_capacity_stage:str|None

    def to_document(self):
        return asdict(self)


def original_postload_obligation(program,history):
    """Read the last ORIGINAL D18 qualified load; not estimated battery SOC."""
    if (not isinstance(program,Mapping)
            or not isinstance(program.get("stages"),list)
            or not isinstance(history,(tuple,list))):
        raise ValueError("original D18 method/history required")
    stages={s["id"]:s for s in program["stages"]}
    last=None
    last_full=None
    for index,event in enumerate(history):
        if not isinstance(event,Mapping):
            raise ValueError("malformed original D18 event")
        method=stages.get(event.get("stage"))
        if method is None:
            raise ValueError("unknown original D18 stage")
        if method.get("operation") not in ("capacity","bw_discharge"):
            continue
        observed=event.get("observed")
        discharge=observed.get("discharge") if isinstance(observed,Mapping) else None
        if event.get("outcome")!="COMPLETED":
            # An interrupted stage is handled by the original D18 STOP
            # and status UI, never by falsely invoking the normal D11 route.
            continue
        if not isinstance(discharge,Mapping):
            raise ValueError("completed D18 load missing physical terminal")
        result=discharge.get("finalized_result")
        full=(method["operation"]=="capacity"
              and result=="FULL_PROTOCOL_RESULT")
        off=(discharge.get("off_proven") is True
             and (full or all(isinstance(discharge.get(k),str)
                              and discharge[k] for k in (
                "rd_off_reference","bw_off_reference",
                "physical_load_off_reference","through_off_exposure_reference"))))
        # Historical accepted FULL C20 events did not always retain
        # numerical dose in their D18 event (canonical reducer had it).
        # Preserve their ORIGINAL full-protocol classification without
        # fabricating a numeric Ah/Wh. PARTIAL must prove measured dose.
        ah=discharge.get("observed_ah",0. if full else None)
        wh=discharge.get("observed_wh",0. if full else None)
        if any(type(x) not in (int,float) or not isfinite(x) or x<0
               for x in (ah,wh)):
            raise ValueError("unqualified original load dose")
        if not off:
            raise ValueError("original load physical OFF not established")
        if result not in ("FULL_PROTOCOL_RESULT","PARTIAL"):
            raise ValueError("completed original D18 load outcome not reviewed")
        if method["operation"]=="capacity" and result=="FULL_PROTOCOL_RESULT":
            last_full=method["id"]
        if ah>0 and wh>0 or method["operation"]=="capacity" and result=="FULL_PROTOCOL_RESULT":
            mode=("CAPACITY" if method["operation"]=="capacity"
                  else method["method_profile"]["document"]["mode"])
            last=(index,event["stage"],mode,float(ah),float(wh),off)
    if last is None:
        return PostloadObligation(
            "NOT_APPLICABLE",None,None,0.,0.,False,None,last_full)
    index,stage_id,mode,ah,wh,off=last
    after=_completed_original_model_charge_after(program,history,index)
    if after is not None:
        state=("MODEL_CHARGE_AFTER_CAPACITY_OBSERVED"
               if mode=="CAPACITY"
               else "MODEL_CHARGE_AFTER_DISCHARGE_OBSERVED")
    elif mode=="LOAD_TEST":
        # A short source-qualified load alone cannot establish recharge
        # necessity; neither can it establish that postload SOC is adequate.
        state="CHARGE_STATE_REVIEW_REQUIRED"
    else:
        state="RECHARGE_REQUIRED"
    return PostloadObligation(
        state,stage_id,mode,ah,wh,off,after,last_full)


__all__=["PostloadObligation","original_postload_obligation"]
