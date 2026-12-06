"""D34 side-effect-free stage transition policy for existing D18 sequence owner.

Not a second timer, scheduler, action dispatcher, data source, or runner.
The D18 cursor/physical stage owner remains authoritative for actual progress.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from runtime.charge.analytics.research_conditions import (
    evaluate_condition, RESULTS,
)


@dataclass(frozen=True)
class RouteDecision:
    status: str
    next_stage: str | None
    reason: str
    conditions: tuple[dict,...]
    may_actuate: bool = False


def route_reviewed_stage(program: Mapping[str,Any], *,
                         current_stage: str, outcome: str,
                         visits: Mapping[str,int],
                         stage_results: Mapping[str,str],
                         samples, now_s:float,
                         stage_elapsed_s:float,
                         program_elapsed_s:float) -> RouteDecision:
    """Return one reviewed next-stage *reference*, never hardware permission."""
    from .research_program_schema import validate_research_program
    canonical=validate_research_program({k:v for k,v in program.items()
                                          if k!="bindings"})
    stages={stage["id"]:stage for stage in canonical["stages"]}
    if current_stage not in stages or outcome not in RESULTS:
        raise ValueError("unrecognized stage identity or outcome")
    if type(visits) is not dict or type(stage_results) is not dict:
        raise ValueError("stage visits/results must come from original owner")
    for identity,count in visits.items():
        if identity not in stages or type(count) is not int or count<0:
            raise ValueError("invalid original stage visits")
    from runtime.charge.analytics.research_conditions import _num
    if (_num(stage_elapsed_s,"stage elapsed")<0 or
            _num(program_elapsed_s,"program elapsed")<0):
        raise ValueError("negative elapsed clock")
    current=stages[current_stage]
    if (stage_elapsed_s>current["limits"]["max_s"] or
            program_elapsed_s>canonical["limits"]["max_total_s"]):
        return RouteDecision("LIMIT_STOP",None,"declared_time_budget_exhausted",())
    from runtime.charge.analytics.research_stage_limits import (
        inspect_stage_measurement_limits,
    )
    measured=inspect_stage_measurement_limits(
        current,samples,now_s=now_s)
    if measured.status=="LIMIT_STOP":
        return RouteDecision("LIMIT_STOP",None,measured.reason,
                             measured.values)
    if measured.status=="UNKNOWN":
        return RouteDecision("WAIT_DATA",None,measured.reason,
                             measured.values)
    if outcome not in ("COMPLETED","GOAL_REACHED","PLANNED_DOSE",
                       "NO_EFFECT","REPEATS_EXHAUSTED"):
        return RouteDecision("STOP_AND_REVIEW",None,outcome,())
    if visits.get(current_stage,0)<1:
        return RouteDecision("REVIEW_REQUIRED",None,"stage_not_in_original_cursor",())
    records=[]
    fallback=None
    unknown=False
    for edge in current["transitions"]:
        if "when" not in edge:
            fallback=edge["to"]
            continue
        result=evaluate_condition(edge["when"],samples=samples,now_s=now_s,
                                  stage_results=stage_results)
        records.append({"target":edge["to"],"status":result.status,
                        "reason":result.reason,"value":result.observed})
        if result.matched is True:
            if unknown:
                return RouteDecision(
                    "WAIT_DATA",None,"earlier_priority_condition_unknown",
                    tuple(records))
            target=edge["to"]
            break
        if result.matched is None:
            unknown=True
    else:
        if unknown:
            return RouteDecision("WAIT_DATA",None,"transition_data_unknown",
                                 tuple(records))
        target=fallback
    if target is None:
        if any(s["operation"] in ("capacity","bw_discharge") and
               visits.get(s["id"],0) for s in canonical["stages"]):
            if current["operation"] not in ("main","native","disposition"):
                return RouteDecision("STOP_AND_REVIEW",None,
                                     "discharge_without_final_disposition",
                                     tuple(records))
        return RouteDecision("FINISHED",None,"all_reviewed_stages_complete",
                             tuple(records))
    # A post-model independent function result is authoritative INSIDE
    # the original D18 programme, not only in the Telegram read model.
    # An unreviewed/UNKNOWN result (COMPLETED) or adequate function
    # (GOAL_REACHED) cannot silently fall through a generic edge into
    # a specialist treatment. A confirmed insufficiency (NO_EFFECT)
    # still requires the original independently reviewed method admission.
    if current.get("method_profile",{}).get("kind")=="function":
        candidate=stages[target]
        recovery=(candidate["operation"] in ("desulf","mix")
                  or (candidate["operation"]=="step"
                      and candidate.get("recovery_method")=="R01")
                  or (candidate["operation"]=="native" and
                      any(stages[edge["to"]]["operation"]=="mix"
                          for edge in candidate["transitions"])))
        if recovery and outcome!="NO_EFFECT":
            return RouteDecision(
                "STOP_AND_REVIEW",None,
                "post_normal_function_does_not_authorize_recovery"
                if outcome=="COMPLETED"
                else "adequate_function_no_further_recovery",
                tuple(records))
    if sum(visits.values())>=canonical["limits"]["max_transitions"]:
        return RouteDecision("LIMIT_STOP",None,"program_transition_budget_exhausted",
                             tuple(records))
    if visits.get(target,0)>=stages[target]["max_visits"]:
        alternate=current.get("on_repeat_exhausted")
        if (alternate is not None
                and alternate in {edge["to"] for edge in current["transitions"]}
                and visits.get(alternate,0)<stages[alternate]["max_visits"]):
            return RouteDecision("NEXT_REVIEWED_STAGE",alternate,
                                 "planned_repetitions_finished",
                                 tuple(records))
        return RouteDecision("LIMIT_STOP",None,"bounded_repeat_exhausted",
                             tuple(records))
    return RouteDecision("NEXT_REVIEWED_STAGE",target,"reviewed_route_selected",
                         tuple(records))


__all__=["RouteDecision","route_reviewed_stage"]
