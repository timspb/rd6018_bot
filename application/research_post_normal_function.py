"""D34.28 read-only post-NORMAL functional decision from the ORIGINAL registry.

No new diagnostic estimator, review writer, threshold, energy command or START.
The source is a *new* independent functional review AFTER the original
model's physical terminal R18 OFF, not the pre-START recovery-method review.
UNKNOWN never authorizes recovery; a dangerous defect stops the programme.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class PostNormalFunctionDecision:
    outcome: str
    reason: str
    review_id: int | None = None
    review_reference: str = ""
    charge_off_witness: str = ""
    charge_off_at_s: float | None = None
    load_test_evidence: dict | None = None

    def to_document(self):
        return {
            "outcome": self.outcome,
            "reason": self.reason,
            "review_id": self.review_id,
            "review_reference": self.review_reference,
            "charge_off_witness": self.charge_off_witness,
            "charge_off_at_s": self.charge_off_at_s,
            "load_test_evidence": self.load_test_evidence,
            "actuator_grant": False,
            "chemical_restoration_proven": False,
        }


def _normal_terminal(program, history, *, analysis_stage, session_id):
    """Exact completed original full-model charge before this analysis.

    A manufacturer FINISH between NORMAL and assessment must be the real
    previously accepted D08 Step/edge/watchdog result. Passive REST is also
    allowed but never stands in for Native OFF.
    """
    if (not isinstance(program, Mapping)
            or not isinstance(history, (tuple, list))
            or not isinstance(session_id, str) or not session_id
            or not isinstance(analysis_stage, Mapping)):
        return None
    profile = analysis_stage.get("method_profile")
    config = profile.get("document") if isinstance(profile, Mapping) else None
    if (not isinstance(config, Mapping)
            or profile.get("kind") != "function"
            or not isinstance(config.get("charge_stage_id"), str)):
        return None
    graph = {stage["id"]: stage for stage in program.get("stages", ())
             if isinstance(stage, Mapping) and "id" in stage}
    native = graph.get(config["charge_stage_id"])
    if not isinstance(native, Mapping) or native.get("operation") != "native":
        return None
    index = next((i for i in range(len(history) - 1, -1, -1)
                  if isinstance(history[i], Mapping)
                  and history[i].get("stage") == native["id"]), None)
    if index is None:
        return None
    charged = history[index]
    from application.research_postcapacity_return import (
        _original_physical_model_terminal, _original_manufacturer_finish,
    )
    if not _original_physical_model_terminal(
            charged, battery_id=program["battery_id"]):
        return None
    receipt = charged["observed"]["native_model_terminal"]
    if (receipt.get("session_id") != session_id
            or type(receipt.get("observed_at_s")) not in (int, float)
            or not isfinite(receipt["observed_at_s"])
            or receipt["observed_at_s"] <= 0):
        return None
    previous = charged
    seen_load=False
    seen_rest_before_load=False
    for event in history[index + 1:]:
        if not isinstance(event, Mapping):
            return None
        stage = graph.get(event.get("stage"))
        if (not isinstance(stage, Mapping)
                or previous.get("next_stage") != stage["id"]
                or event.get("visit") != 1):
            return None
        if stage["operation"] == "finish":
            if (previous is not charged
                    or not _original_manufacturer_finish(
                        event, battery_id=program["battery_id"],
                        native_id=native["id"], finish_id=stage["id"],
                        method_reference=stage["method_reference"],
                        native_terminal_witness=receipt["off_witness"])
                    or event["observed"]["model_finish"].get("session_id")
                       !=session_id):
                return None
        elif (stage["operation"]=="bw_discharge"
              and isinstance(config.get("load_test"),Mapping)
              and stage["id"]==config["load_test"]["stage_id"]):
            observed=event.get("observed")
            discharged=observed.get("discharge") if isinstance(observed,Mapping) else None
            if (seen_load or not seen_rest_before_load
                    or event.get("outcome")!="COMPLETED"
                    or not isinstance(discharged,Mapping)
                    or discharged.get("off_proven") is not True
                    or discharged.get("finalized_result")!="PARTIAL"):
                return None
            seen_load=True
        elif stage["operation"] in ("rest", "analysis", "manual"):
            from runtime.charge.programs.research_postload_passive import (
                original_postload_passive_visit,
            )
            if not original_postload_passive_visit(
                    event, stage=stage, visit=1, session_id=session_id,
                    battery_id=program["battery_id"]):
                return None
            if stage["operation"]=="rest" and not seen_load:
                seen_rest_before_load=True
        else:
            return None
        previous = event
    if (("load_test" in config and not seen_load)
            or previous.get("next_stage") != analysis_stage.get("id")
            or not any(edge.get("to") == analysis_stage.get("id")
                       for edge in graph[previous["stage"]].get("transitions", ()))):
        return None
    return receipt


async def assess_original_post_normal_function(
        *, program, history, analysis_stage, session_id, now_wall_s):
    """Current independent postcharge FUNCTION, not current/SG guesses."""
    from pb_domain import ChargeIntent
    from battery_registry import latest_service_review
    from runtime.charge.evidence.service_assessment import FunctionalAssessment

    receipt = _normal_terminal(
        program, history, analysis_stage=analysis_stage,
        session_id=session_id)
    if receipt is None:
        raise ValueError("original model terminal/FINISH physical D18 source missing")
    if type(now_wall_s) not in (int, float) or not isfinite(now_wall_s):
        raise ValueError("post-normal review clock invalid")
    configuration=analysis_stage["method_profile"]["document"]
    scope = configuration["review_scope"]
    base = {
        "charge_off_witness": receipt["off_witness"],
        "charge_off_at_s": float(receipt["observed_at_s"]),
    }
    if "load_test" in configuration:
        from runtime.charge.analytics.research_load_test_function import (
            review_original_d18_load_function,
        )
        result=review_original_d18_load_function(
            program,history,session_id=session_id,config=configuration)
        return PostNormalFunctionDecision(
            result.outcome,result.reason,
            review_reference=result.tested_use_reference,
            load_test_evidence=result.to_document(),**base)
    try:
        record = await latest_service_review(
            program["battery_id"], intent=ChargeIntent.DIAGNOSTIC,
            recipe_scope=scope)
    except (ValueError, KeyError, TypeError, OSError):
        record = None
    if (record is None or record.current is not True
            or record.identity.battery_id != program["battery_id"]
            or record.intent is not ChargeIntent.DIAGNOSTIC
            or record.recipe_scope != scope
            or type(record.reviewed_at) not in (int, float)
            or not receipt["observed_at_s"] <= record.reviewed_at <= now_wall_s):
        return PostNormalFunctionDecision(
            "COMPLETED", "no_current_post_normal_function_review", **base)
    evidence = record.evidence
    if evidence.dangerous_defect is True:
        return PostNormalFunctionDecision(
            "SAFETY_STOP", "independent_dangerous_defect_after_normal",
            review_id=record.review_id,
            review_reference=evidence.defect_reference, **base)
    if (evidence.dangerous_defect is not False
            or not evidence.function_reference.strip()):
        return PostNormalFunctionDecision(
            "COMPLETED", "post_normal_function_not_qualified",
            review_id=record.review_id, **base)
    if evidence.function is FunctionalAssessment.INSUFFICIENT:
        return PostNormalFunctionDecision(
            "NO_EFFECT", "function_still_insufficient_after_model_normal",
            review_id=record.review_id,
            review_reference=evidence.function_reference, **base)
    if (evidence.function is FunctionalAssessment.ADEQUATE
            and evidence.ordinary_charge_needed is False
            and evidence.charge_need_reference.strip()):
        return PostNormalFunctionDecision(
            "GOAL_REACHED", "reviewed_function_adequate_after_model_normal",
            review_id=record.review_id,
            review_reference=evidence.function_reference, **base)
    return PostNormalFunctionDecision(
        "COMPLETED", "post_normal_function_or_charge_need_unknown",
        review_id=record.review_id,
        review_reference=evidence.function_reference, **base)


__all__ = [
    "PostNormalFunctionDecision", "assess_original_post_normal_function",
]
