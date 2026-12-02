"""Operator next step after an independently verified NORMAL MAIN Output OFF.

Pure read-only interpretation of the existing D08 current-model review. A
favorable review never certifies full SOC, SG, Qout, model FINISH execution, or
postcharge REST. A missing/malformed review cannot authorize a next stage.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def main_terminal_next_step(actions: Mapping[str, Any]) -> str:
    """Produce specific, truthful operator guidance from accepted MAIN actions.

    Called ONLY after the single ExecutionPort has independently verified OFF.
    This method must never be used to determine whether OFF may be requested.
    """
    general = (
        "Electrical MAIN endpoint reached; physical Output OFF confirmed by "
        "Native R18. Full model charge, postcharge REST, SOC, electrolyte "
        "state and usable capacity are NOT certified. "
    )
    if not isinstance(actions, Mapping):
        return general + "Check the battery's exact manufacturer method before further service."
    followup = actions.get("service_followup")
    if not isinstance(followup, Mapping):
        return general + "Check the battery's exact manufacturer method before further service."
    review = followup.get("model_finish_review")
    if not isinstance(review, Mapping):
        return general + "Exact-model FINISH requirement has not been established."
    if (review.get("may_actuate") is not False
            or review.get("manufacturer_finish_complete") is not False
            or review.get("physical_off_proven") is not False
            or review.get("electrical_profile_complete") is not True):
        return general + "Exact-model FINISH requirement is not currently verified."
    status = review.get("status")
    if status == "REVIEWED_MAIN_ONLY_ENDPOINT_OFF_PENDING":
        return (general + "Current exact-model review says MAIN_ONLY; "
                "consider independent postcharge REST and appropriate checks "
                "before treating this as a completed service program.")
    if status == "SEPARATE_FINISH_REQUIRES_INDEPENDENT_PROCEDURE":
        return (general + "Exact-model review REQUIRES a separate manufacturer "
                "FINISH. It has NOT been executed. Keep Output OFF and arrange "
                "separate method-bound FINISH qualification before capacity testing.")
    return general + "Exact-model FINISH requirement remains unestablished."


__all__ = ["main_terminal_next_step"]
