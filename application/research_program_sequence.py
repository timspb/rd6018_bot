"""Bind an immutable D34 composition to the ORIGINAL D18 SequencePlan.

This does not create another executor or start RD/BW/XH. D18 retains its
reviewed progress cursor and D18 discharge terminal/dual-OFF rules; the
existing charge method/ExecutionPort supply stage completion.
"""
from __future__ import annotations

import json
from typing import Mapping

from runtime.charge.programs.research_program_schema import (
    validate_research_program,
)
from runtime.discharge.program import ReviewedProgram,DischargeProgram
from runtime.discharge.sequence import (
    SequencePlan,SequenceStep,SequenceStepKind,
)


def bind_research_sequence(document:dict, *,
                           reviewed_discharge_profiles:Mapping[str,ReviewedProgram]):
    canonical=validate_research_program({
        k:v for k,v in document.items() if k!="bindings"})
    if set(document)!={"id","version","battery_id","purpose","limits","stages","bindings"}:
        raise ValueError("published immutable research program required")
    if type(document["bindings"]) is not dict:
        raise ValueError("pinned recipe references required")
    K=SequenceStepKind
    mapping={
        "diagnostics":K.INITIAL_DIAGNOSTICS,
        "native":K.CHARGE_REVIEW,"step":K.CHARGE_REVIEW,
        "main":K.CHARGE_REVIEW,"finish":K.CHARGE_REVIEW,
        "mix":K.TREATMENT_EXECUTION,"desulf":K.TREATMENT_EXECUTION,
        "rest":K.REST_REVIEW,"manual":K.MANUAL_MEASUREMENT,
        "analysis":K.ANALYSIS_REVIEW,"disposition":K.SERVICE_DISPOSITION,
        "bw_discharge":K.DISCHARGE,"capacity":K.DISCHARGE,
    }
    steps=[]
    attempts=0
    for stage in canonical["stages"]:
        operation=stage["operation"]
        reviewed=None
        if operation in ("step","native"):
            binding=document["bindings"].get(stage["id"])
            if (not isinstance(binding,dict)
                    or binding.get("kind")!=operation
                    or binding.get("version")!=stage["recipe"]["version"]):
                raise ValueError("exact recipe revision binding missing")
        if "method_profile" in stage:
            exact=document["bindings"].get(stage["id"])
            if not isinstance(exact,dict) or exact.get("kind")!=stage["method_profile"]["kind"]:
                raise ValueError("exact reviewed method parameters not bound")
        if operation in ("bw_discharge","capacity"):
            if stage.get("method_profile") is not None:
                from runtime.charge.programs.research_method_bindings import (
                    deserialize_reviewed_d18,
                )
                if exact["kind"]!="d18":
                    raise ValueError("D18 requires pinned reviewed method")
                reviewed=deserialize_reviewed_d18(exact["document"])
            else:
                if not isinstance(reviewed_discharge_profiles,Mapping):
                    raise ValueError("independently reviewed discharge methods required")
                reviewed=reviewed_discharge_profiles.get(stage["method_reference"])
            if (not isinstance(reviewed,ReviewedProgram)
                    or reviewed.battery_id!=canonical["battery_id"]
                    or reviewed.method_reference!=stage["method_reference"]):
                raise ValueError("no exact battery/model reviewed D18 load")
            if operation=="capacity" and reviewed.mode is not DischargeProgram.CAPACITY:
                raise ValueError("CAPACITY requires real reviewed C20/CC program")
            if operation=="bw_discharge" and reviewed.mode is DischargeProgram.CAPACITY:
                raise ValueError("capacity cannot bypass preparation using bw_discharge")
            attempts+=stage["max_visits"]
        steps.append(SequenceStep(mapping[operation],stage["id"],reviewed))
    return SequencePlan(
        battery_id=canonical["battery_id"],
        review_reference=f"{canonical['id']}:v{canonical['version']}",
        steps=tuple(steps),
        max_discharge_attempts=max(1,attempts),
        research_document_json=json.dumps(
            document,ensure_ascii=False,allow_nan=False,sort_keys=True),
    )


__all__=["bind_research_sequence"]
