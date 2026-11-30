"""D12.10 DESULF: actionable post-observation method decision.

Selects among existing reviewed operations and diagnostic needs. This is
not a second stage owner, command dispatcher, timer, or new voltage/current
optimizer. The actual stage/ExecutionPort remain authoritative.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from collections.abc import Mapping


class DesulfNextAction(str, Enum):
    STOP_AND_REVIEW = "STOP_AND_REVIEW"
    CHECK_FUNCTION = "CHECK_FUNCTION"
    COMPARE_RESPONSE = "COMPARE_RESPONSE"
    OBSERVE_REVIEWED_PHASE = "OBSERVE_REVIEWED_PHASE"
    REVIEW_CURRENT_REDUCTION = "REVIEW_CURRENT_REDUCTION"
    DIAGNOSTIC_OFF = "DIAGNOSTIC_OFF"
    OBSERVE_RELAXATION = "OBSERVE_RELAXATION"


@dataclass(frozen=True)
class DesulfNextStep:
    next_action: DesulfNextAction
    scientific_proof: str
    reason: str

    def metadata(self):
        return {
            "next_action": self.next_action.value,
            "scientific_proof": self.scientific_proof,
            "reason": self.reason,
            "actuator_authority": False,
        }


def assess_desulf_next_step(actions: Mapping, *, transitioned_to_safe_wait: bool) -> DesulfNextStep:
    """Evidence precedence P01/P02/P03/P04/P06/P07/P08/P09/P10/P11/P12.

    Return only operator/service advice; no new target and no permission to
    repeat an experimental attempt. Higher-priority physical STOP cannot be
    eclipsed by a favorable signal or pending P09 lower-current proposal.
    """
    if not isinstance(actions,Mapping):
        raise ValueError("DESULF action envelope required")
    response=actions.get("desulf_response")
    response=response if isinstance(response,Mapping) else {}
    work=actions.get("desulf_workpoint")
    work=work if isinstance(work,Mapping) else {}
    if actions.get("p11_diagnostic_pause") is not None:
        return DesulfNextStep(DesulfNextAction.DIAGNOSTIC_OFF,"UNKNOWN",
                              "reviewed_p11_terminal_off_then_separate_rest_assessment")
    if actions.get("emergency_stop") or actions.get("turn_off") and not transitioned_to_safe_wait:
        return DesulfNextStep(DesulfNextAction.STOP_AND_REVIEW,"UNKNOWN",
                              "existing_stop_requires_review_no_auto_restart")
    status=response.get("status")
    if status in {"thermal_stop","data_invalid","contradiction_stop",
                  "insufficient_effect"}:
        return DesulfNextStep(DesulfNextAction.STOP_AND_REVIEW,"UNKNOWN",
                              "p01_p02_p07_adverse_or_unreliable_evidence")
    if status == "function_sufficient":
        return DesulfNextStep(DesulfNextAction.CHECK_FUNCTION,"INDEPENDENT_REFERENCE",
                              "p04_function_sufficient_end_method_without_new_exposure")
    if transitioned_to_safe_wait:
        return DesulfNextStep(DesulfNextAction.OBSERVE_RELAXATION,"UNKNOWN",
                              "p06_phase_complete_rest_and_compare_function")
    if work.get("action") == "LOWER_CURRENT":
        return DesulfNextStep(DesulfNextAction.REVIEW_CURRENT_REDUCTION,"UNKNOWN",
                              "p09_pinned_cc_lower_i_requires_existing_port_receipt")
    if status == "phase_signal_only":
        return DesulfNextStep(DesulfNextAction.COMPARE_RESPONSE,"UNKNOWN",
                              "p10_cv_tail_not_proof_of_function")
    if status == "observe" and response.get("reason") == "signal_owner_evidence_unavailable":
        return DesulfNextStep(DesulfNextAction.COMPARE_RESPONSE,"UNKNOWN",
                              "p08_signal_quality_unestablished")
    return DesulfNextStep(DesulfNextAction.OBSERVE_REVIEWED_PHASE,"UNKNOWN",
                          "p08_p10_observe_existing_finite_reviewed_phase")


__all__=["DesulfNextAction","DesulfNextStep","assess_desulf_next_step"]
