"""D08 P3: MAIN electrical endpoint classification from the accepted owner.

This pure reader does not alter the MAIN stage strategy, MAIN Guard, setpoints
or safety. It consumes the existing Native CV qualification, first-stage
analysis and authoritative transition. A current tail is not battery SOC,
capacity, equal electrolyte concentration or proven functional fitness.

NIR D11/D12: PRACTICAL_CHARGE_ENDPOINTS and PRACTICAL_CHARGE_OBSERVABILITY.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping

from runtime.charge.decisions import AuthorityAction, AuthorityDecision
from runtime.charge.evidence.first_stage import FirstStageAssessment, FirstStageState


class MainEndpointStatus(str, Enum):
    UNKNOWN = "unknown"
    CC_IN_PROGRESS = "cc_in_progress"
    CV_IN_PROGRESS = "cv_in_progress"
    CURRENT_LIMITED = "current_limited"
    DATA_INVALID = "data_invalid"
    PROFILE_COMPLETE = "profile_complete"
    LIMIT_STOP = "limit_stop"
    SAFETY_STOP = "safety_stop"
    TARGET_UNESTABLISHED = "target_unestablished"
    TRANSITION_REVIEW = "transition_review"


@dataclass(frozen=True)
class MainEndpointAssessment:
    status: MainEndpointStatus
    reason: str
    regulation: str
    free_cv_confirmed: bool
    electrical_profile_complete: bool
    functional_status: str = "UNKNOWN"
    charge_state: str = "UNKNOWN"

    def metadata(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "reason": self.reason,
            "regulation": self.regulation,
            "free_cv_confirmed": self.free_cv_confirmed,
            "electrical_profile_complete": self.electrical_profile_complete,
            "functional_status": self.functional_status,
            "soc": self.charge_state,
        }


def assess_main_endpoint(*, native: Mapping[str, Any] | None,
                         is_cv: bool, is_cc: bool,
                         first_stage: FirstStageAssessment | None,
                         decision: AuthorityDecision | None) -> MainEndpointAssessment:
    """Classify the observed MAIN endpoint, without authorizing an action.

    Source-quality failures cannot establish a CV tail even when an older
    signal analyzer extrema/hold window looked complete. The only positive
    completion is the existing authoritative COMPLETE_NORMAL on independently
    qualified free CV and accepted first-stage TAIL_READY.
    """
    mode = "CV" if is_cv and not is_cc else "CC" if is_cc and not is_cv else "UNKNOWN"
    qualified = native is not None and native.get("eligible") is True
    native_reason = native.get("reason", "missing_native_cv_evidence") if native is not None else "missing_native_cv_evidence"
    native_reason = native_reason if isinstance(native_reason, str) and native_reason else "invalid_native_evidence"

    def result(status: MainEndpointStatus, reason: str, completed: bool = False) -> MainEndpointAssessment:
        return MainEndpointAssessment(status, reason, mode, qualified, completed)

    if decision is not None and decision.action is AuthorityAction.STOP_AND_DIAGNOSE:
        if "timeout" in decision.reason or "budget_exhausted" in decision.reason:
            return result(MainEndpointStatus.LIMIT_STOP, decision.reason)
        if "SAFETY" in decision.reason.upper() or "unsafe" in decision.reason.lower():
            return result(MainEndpointStatus.SAFETY_STOP, decision.reason)
        return result(MainEndpointStatus.TARGET_UNESTABLISHED, decision.reason)

    if first_stage is not None and first_stage.state in {
        FirstStageState.TELEMETRY_INVALID,
        FirstStageState.THERMALLY_UNSTABLE,
        FirstStageState.VOLTAGE_UNSTABLE,
    }:
        return result(MainEndpointStatus.DATA_INVALID, first_stage.state.value)

    if mode == "CC":
        # The CV eligibility bit cannot validate CC. Require the same already
        # qualified Native producer cohort and physical ON/regulation code.
        fields = native.get("fields") if isinstance(native, Mapping) else None
        output = fields.get("output_state_code_v2") if isinstance(fields, Mapping) else None
        regulator = fields.get("regulation_code") if isinstance(fields, Mapping) else None
        confirmed_cc = (
            native is not None and native.get("native_fresh") is True
            and isinstance(output, Mapping) and output.get("value") == 1
            and isinstance(regulator, Mapping) and regulator.get("value") == 1
            and native_reason == "not_proven_native_cv_on"
        )
        if confirmed_cc:
            return result(MainEndpointStatus.CC_IN_PROGRESS, "native_cc_on_in_progress")
        return result(MainEndpointStatus.DATA_INVALID if native is not None
                      else MainEndpointStatus.UNKNOWN,
                      "cc_mode_without_coherent_native_on" if native is not None
                      else "missing_native_cc_evidence")

    if mode != "CV" or native is None:
        return result(MainEndpointStatus.UNKNOWN, native_reason)

    if not qualified:
        if native_reason == "current_at_limit_or_unknown":
            return result(MainEndpointStatus.CURRENT_LIMITED, native_reason)
        return result(MainEndpointStatus.DATA_INVALID, native_reason)

    if decision is not None and decision.action in {
        AuthorityAction.ENTER_MIX, AuthorityAction.ENTER_DESULFATION,
        AuthorityAction.ADVANCE_AGM_STEP, AuthorityAction.COMPLETE_TO_SAFE_WAIT,
    }:
        # Other stage transition does not prove a charged or usable battery.
        return result(MainEndpointStatus.TRANSITION_REVIEW, decision.reason)

    if decision is not None and decision.action is AuthorityAction.COMPLETE_NORMAL:
        if first_stage is None or first_stage.state is not FirstStageState.TAIL_READY:
            return result(MainEndpointStatus.DATA_INVALID, "completion_without_qualified_tail")
        return result(MainEndpointStatus.PROFILE_COMPLETE, decision.reason, completed=True)

    return result(MainEndpointStatus.CV_IN_PROGRESS,
                  first_stage.reason if first_stage is not None else "native_cv_tail_not_established")
