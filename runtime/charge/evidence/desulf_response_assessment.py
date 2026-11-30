"""D08 P4: consume existing DESULF signal and independent function evidence.

Only the established stage owner may apply this pure decision. No inferred
sulfation, restored capacity, useful charge fraction, phase clock, new envelope,
voltage/current choice or alternative hardware command.

NIR D12.10 P01/P02/P07: dangerous signal -> stop/review; an independently
matched functional comparison showing insufficient/worsened effect -> stop
the method. UNKNOWN, current plateau or END_OF_CHARGE_LIKELY do not establish
function, so the existing finite-duration stage remains authoritative.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from recovery_policy import RecoveryDecision, RecoveryDecisionResult
from runtime.charge.evidence.analytical_conclusion import AnalyticalConclusion
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment, FunctionalResult, UsefulEffect,
)


class DesulfResponseStatus(str, Enum):
    OBSERVE = "observe"
    DATA_INVALID = "data_invalid"
    THERMAL_STOP = "thermal_stop"
    CONTRADICTION_STOP = "contradiction_stop"
    INSUFFICIENT_EFFECT = "insufficient_effect"
    FUNCTION_SUFFICIENT = "function_sufficient"
    PHASE_SIGNAL_ONLY = "phase_signal_only"


@dataclass(frozen=True)
class DesulfResponseAssessment:
    status: DesulfResponseStatus
    reason: str
    stop_requested: bool
    useful_effect: str = "UNKNOWN"
    independent_reference: str = ""

    def metadata(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "reason": self.reason,
            "stop_requested": self.stop_requested,
            "useful_effect": self.useful_effect,
            "independent_reference": self.independent_reference,
            "actuator_owner": "existing_desulfation_stage",
        }


def assess_desulf_response(*, decision: RecoveryDecisionResult,
                           conclusion: AnalyticalConclusion | None,
                           session_id: str | None, battery_id: str | None,
                           timestamp_s: float) -> DesulfResponseAssessment:
    """No sampling or DB access. Current-session evidence only.

    The existing signal-analysis owner is already responsible for classifying
    invalid/thermal/voltage-sag windows. A compared functional result is
    trusted only with an explicit independent reference, positive comparability
    AND a fresh matching sample in the exact current session.
    """
    def make(status: DesulfResponseStatus, reason: str, stop: bool,
             effect: str = "UNKNOWN", ref: str = "") -> DesulfResponseAssessment:
        return DesulfResponseAssessment(status, reason, stop, effect, ref)
    if not isinstance(decision, RecoveryDecisionResult):
        return make(DesulfResponseStatus.OBSERVE, "signal_owner_evidence_unavailable", False)

    signal = decision.decision
    if signal is RecoveryDecision.HOLD_OUTPUT_OFF:
        return make(DesulfResponseStatus.DATA_INVALID,
                    "desulfation_signal_data_invalid", True)
    if signal is RecoveryDecision.PAUSE_THERMAL:
        return make(DesulfResponseStatus.THERMAL_STOP,
                    "desulfation_signal_thermal_stop", True)
    if signal is RecoveryDecision.REST_AND_DIAGNOSE:
        return make(DesulfResponseStatus.CONTRADICTION_STOP,
                    "desulfation_signal_voltage_sag_review", True)

    if (isinstance(conclusion, AnalyticalConclusion)
            and conclusion.session_id is not None
            and conclusion.session_id == session_id
            and conclusion.battery_id is not None
            and conclusion.battery_id == battery_id
            and conclusion.sample_valid is True
            and conclusion.native_fresh is True
            and conclusion.comparable_window is True
            and conclusion.output_on is True
            and conclusion.observation.timestamp_s == timestamp_s
            and isinstance(conclusion.functional, FunctionalResult)):
        # A separately established adequate *function* ends restoration
        # even when the causal treatment effect is still UNKNOWN. This is
        # not an electrical-profile completion or a capacity/SOH claim.
        function = conclusion.functional.function
        function_ref = conclusion.functional.function_reference
        if (function is FunctionalAssessment.ADEQUATE and function_ref.strip()
                and conclusion.functional.effect is not UsefulEffect.WORSENED):
            return make(DesulfResponseStatus.FUNCTION_SUFFICIENT,
                        "desulfation_function_sufficient", True,
                        conclusion.functional.effect.value, function_ref)
        effect = conclusion.functional.effect
        ref = conclusion.functional.effect_reference
        if effect in {UsefulEffect.INSUFFICIENT, UsefulEffect.WORSENED} and ref.strip():
            return make(DesulfResponseStatus.INSUFFICIENT_EFFECT,
                        "desulfation_response_unestablished", True,
                        effect.value, ref)

    if signal is RecoveryDecision.FINISH_STAGE:
        return make(DesulfResponseStatus.PHASE_SIGNAL_ONLY,
                    "desulfation_end_of_charge_signal_not_functional_proof", False)
    return make(DesulfResponseStatus.OBSERVE,
                "desulfation_effect_unproven_observe_bounded_phase", False)
