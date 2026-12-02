"""D34 active-stage scientific exit evaluation, invoked by the ORIGINAL owner.

This function cannot issue RD/BW/XH operations and cannot mark an electrical
method completed. The owner must execute and positively verify OFF before
calling D18's reviewed routing. A goal can end a planned exposure without
claiming manufacturer MAIN/FINISH completed.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any, Mapping

from .research_conditions import evaluate_condition
from .research_stage_limits import inspect_stage_measurement_limits

_ENERGIZED=frozenset({"step","native","main","finish","mix","desulf",
                      "bw_discharge","capacity"})
_METER={"charge_ah":"native_rd","charge_wh":"native_rd",
        "discharge_ah":"bw600","discharge_wh":"bw600"}


@dataclass(frozen=True)
class ActiveStageDecision:
    status: str
    reason: str
    request_existing_owner_off: bool
    conditions: tuple[dict, ...] = ()
    # This never represents permission to send a new hardware command.
    may_actuate: bool = False


def inspect_active_stage(stage: Mapping[str,Any], *,
                         program_max_s:float,
                         samples, now_s:float, stage_elapsed_s:float,
                         program_elapsed_s:float,
                         stage_results:Mapping[str,str],
                         scope:Mapping[str,Any]|None=None) -> ActiveStageDecision:
    """Evaluate every active tick; stop proposals return to the SAME owner."""
    if not isinstance(stage,Mapping) or not isinstance(stage.get("limits"),Mapping):
        raise ValueError("reviewed canonical stage required")
    if any(type(x) not in (int,float) or not isfinite(x) or x<0 for x in
           (now_s,stage_elapsed_s,program_elapsed_s,program_max_s)):
        raise ValueError("finite nonnegative clocks and global limit required")
    is_power=stage.get("operation") in _ENERGIZED
    if (stage_elapsed_s >= stage["limits"]["max_s"]
            or program_elapsed_s>=program_max_s):
        return ActiveStageDecision("LIMIT","declared_active_time_budget",is_power)
    limits=inspect_stage_measurement_limits(stage,samples,now_s=now_s,
                                           scope=scope)
    if limits.status=="LIMIT_STOP":
        return ActiveStageDecision("LIMIT",limits.reason,is_power,limits.values)
    if limits.status=="UNKNOWN":
        return ActiveStageDecision(
            "DATA_INVALID" if is_power else "AWAIT_DATA",
            limits.reason,is_power,limits.values)
    completion=stage.get("completion")
    if completion is None:
        return ActiveStageDecision("DEFER_TO_METHOD_OWNER",
                                   "original_method_endpoint_only",False)
    evidence=[]
    goal=None
    if "goal" in completion:
        goal=evaluate_condition(
            completion["goal"],samples=samples,now_s=now_s,
            stage_results=stage_results,scope=scope)
        evidence.append({"kind":"goal","status":goal.status,
                         "reason":goal.reason,"observed":goal.observed})
        if goal.matched is True:
            return ActiveStageDecision("GOAL_REACHED",
                                       "qualified_analytical_goal",is_power,
                                       tuple(evidence))
    if "dose" in completion:
        dose=completion["dose"]
        gap=stage["limits"].get("max_sample_gap_s")
        if gap is None:
            raise ValueError("planned dose requires method sample gap")
        assessed=evaluate_condition({
            "field":dose["field"],"source":_METER[dose["field"]],
            "op":"gte","value":dose["gte"],"max_gap_s":gap,
        },samples=samples,now_s=now_s,stage_results=stage_results,
          scope=scope)
        evidence.append({"kind":"dose","status":assessed.status,
                         "reason":assessed.reason,"observed":assessed.observed})
        if assessed.matched is True:
            return ActiveStageDecision("PLANNED_DOSE",
                                       "verified_exposure_dose",is_power,
                                       tuple(evidence))
        if assessed.matched is None:
            return ActiveStageDecision(
                "DATA_INVALID" if is_power else "AWAIT_DATA",
                "actual_dose_unqualified",is_power,tuple(evidence))
    if goal is not None and goal.matched is None:
        return ActiveStageDecision(
            "DATA_INVALID" if is_power else "AWAIT_DATA",
            "required_analytical_data_unqualified",is_power,tuple(evidence))
    if ("no_effect_after_s" in completion
            and stage_elapsed_s>=completion["no_effect_after_s"]
            and goal is not None and goal.matched is False):
        return ActiveStageDecision("NO_EFFECT",
                                   "analytical_goal_not_reached_by_deadline",
                                   is_power,tuple(evidence))
    return ActiveStageDecision("RUNNING","method_continues",False,
                               tuple(evidence))


__all__=["ActiveStageDecision","inspect_active_stage"]
