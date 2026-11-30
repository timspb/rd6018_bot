"""D08 MAIN/FINISH: actionable *advice* from actual endpoint evidence.

Not a new stage owner or recipe. Manufacturer-specific FINISH must be
separately reviewed, never fabricated from battery chemistry or a CV tail.
The independent functional outcome is UNKNOWN until paired measurement.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from runtime.charge.evidence.main_endpoint_assessment import MainEndpointStatus


class MainFollowUp(str, Enum):
    CONTINUE_MAIN = "CONTINUE_MAIN"
    RECHECK_TELEMETRY = "RECHECK_TELEMETRY"
    REVIEW_CURRENT_LIMIT = "REVIEW_CURRENT_LIMIT"
    REVIEW_SAFETY = "REVIEW_SAFETY"
    REVIEW_LIMIT_STOP = "REVIEW_LIMIT_STOP"
    REVIEW_UNESTABLISHED_TARGET = "REVIEW_UNESTABLISHED_TARGET"
    REVIEW_STAGE_TRANSITION = "REVIEW_STAGE_TRANSITION"
    VERIFY_FUNCTION = "VERIFY_FUNCTION"


@dataclass(frozen=True)
class MainFinishFollowUp:
    next_step: MainFollowUp
    electrical_profile_complete: bool
    functional_assessment: str
    manufacturer_finish: str
    reason: str

    def metadata(self) -> dict:
        return {
            "next_step": self.next_step.value,
            "electrical_profile_complete": self.electrical_profile_complete,
            "functional_assessment": self.functional_assessment,
            "manufacturer_finish": self.manufacturer_finish,
            "reason": self.reason,
        }


def assess_main_finish_followup(status: MainEndpointStatus) -> MainFinishFollowUp:
    """Use established electrical endpoint only. Never infer capacity/SOC/SG.

    This is an operator next-step, not a physical FINISH transition. A
    specific battery's verified manufacturer FINISH must be represented by
    its own reviewed recipe before any automatic setpoint is possible.
    """
    if not isinstance(status, MainEndpointStatus):
        raise ValueError("typed MAIN endpoint status required")
    if status is MainEndpointStatus.PROFILE_COMPLETE:
        return MainFinishFollowUp(
            MainFollowUp.VERIFY_FUNCTION, True, "UNKNOWN",
            "MODEL_PROFILE_REQUIRED",
            "electrical_profile_complete; assess service need, matching rest/SG "
            "or load evidence; manufacturer FINISH is separate",
        )
    decisions = {
        MainEndpointStatus.CC_IN_PROGRESS: (MainFollowUp.CONTINUE_MAIN, "native_cc_in_progress"),
        MainEndpointStatus.CV_IN_PROGRESS: (MainFollowUp.CONTINUE_MAIN, "native_cv_in_progress"),
        MainEndpointStatus.CURRENT_LIMITED: (MainFollowUp.REVIEW_CURRENT_LIMIT,
                                             "iset_limited_current_not_free_cv_tail"),
        MainEndpointStatus.DATA_INVALID: (MainFollowUp.RECHECK_TELEMETRY,
                                           "invalid_or_noncomparable_native_sample"),
        MainEndpointStatus.UNKNOWN: (MainFollowUp.RECHECK_TELEMETRY,
                                      "native_endpoint_unknown"),
        MainEndpointStatus.LIMIT_STOP: (MainFollowUp.REVIEW_LIMIT_STOP,
                                        "limit_stop_does_not_prove_charge_complete"),
        MainEndpointStatus.SAFETY_STOP: (MainFollowUp.REVIEW_SAFETY,
                                         "safety_stop_requires_existing_owner_clearance"),
        MainEndpointStatus.TARGET_UNESTABLISHED: (MainFollowUp.REVIEW_UNESTABLISHED_TARGET,
                                                  "charge_target_not_established"),
        MainEndpointStatus.TRANSITION_REVIEW: (MainFollowUp.REVIEW_STAGE_TRANSITION,
                                               "stage_transition_not_functional_completion"),
    }
    next_step, reason = decisions[status]
    return MainFinishFollowUp(next_step, False, "UNKNOWN", "NOT_EVALUATED", reason)


__all__ = ["MainFollowUp", "MainFinishFollowUp", "assess_main_finish_followup"]
