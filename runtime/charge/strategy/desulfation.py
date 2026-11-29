"""Pure bounded intermediate DESULFATION strategy."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math

from runtime.charge.strategy.desulfation_variables import (
    DESULFATION_BASE_VOLTAGE_V,
    DESULFATION_CURRENT_C_RATE,
    DESULFATION_MIN_CURRENT_A,
    desulfation_duration_seconds,
)
from runtime.safety.variables import MAX_STAGE_CURRENT_A


class DesulfationAction(str, Enum):
    CONTINUE = "continue"
    COMPLETE_TO_SAFE_WAIT = "complete_to_safe_wait"
    STOP_AND_DIAGNOSE = "stop_and_diagnose"
    COMPLETE_PROGRAM = "complete_program"
    REASSESS_OFF = "reassess_off"
    PAUSE_OFF = "pause_off"


@dataclass(frozen=True)
class DesulfationDecision:
    action: DesulfationAction
    reason: str


@dataclass(frozen=True)
class DesulfationTarget:
    voltage_v: float
    current_a: float


def select_desulfation_target(*, capacity_ah: float,
                              base_voltage_v: float | None = None,
                              current_c_rate: float | None = None) -> DesulfationTarget:
    capacity = max(1.0, float(capacity_ah))
    current = max(
        float(DESULFATION_MIN_CURRENT_A.default),
        capacity * float(DESULFATION_CURRENT_C_RATE.default if current_c_rate is None else current_c_rate),
    )
    current = min(current, float(MAX_STAGE_CURRENT_A.default))
    return DesulfationTarget(
        voltage_v=float(DESULFATION_BASE_VOLTAGE_V.default if base_voltage_v is None else base_voltage_v),
        current_a=current,
    )


def decide_desulfation(*, active_elapsed_s: float,
                        duration_hours: float | None = None) -> DesulfationDecision:
    elapsed = float(active_elapsed_s)
    limit = (desulfation_duration_seconds() if duration_hours is None
             else float(duration_hours) * 3600.0)
    if not math.isfinite(elapsed) or not math.isfinite(limit) or elapsed < 0 or limit < 0:
        return DesulfationDecision(DesulfationAction.STOP_AND_DIAGNOSE, "desulfation_data_invalid")
    if elapsed + 1e-6 < limit:
        return DesulfationDecision(
            DesulfationAction.CONTINUE,
            "bounded_intermediate_recovery_active",
        )
    return DesulfationDecision(
        DesulfationAction.COMPLETE_TO_SAFE_WAIT,
        "bounded_intermediate_recovery_complete",
    )


# Compatibility exports; budget arithmetic belongs to a separate owner.
from runtime.charge.strategy.recovery_budget import (
    DesulfationResearchDomain, ResearchBudgetWindow, ResearchBudgetAssessment,
    assess_research_budget, RecoveryBudgetPair,
)


@dataclass(frozen=True)
class DesulfationExposure:
    active_s: float
    ah: float
    wh: float
    actual_voltage_v: float
    actual_current_a: float
    confirmed_target: DesulfationTarget
    mode: str
    valid: bool
    safe: bool
    # Independent observation conclusion, never derived from a current drop.
    response: str = "unknown"


@dataclass(frozen=True)
class ResearchDesulfationDecision:
    decision: DesulfationDecision
    target: DesulfationTarget | None = None
    rule: str = ""


def evaluate_research_desulfation(domain, exposure, *, budget_window=None,
                                  proposed_target=None, proposal_evidence=None,
                                  context=None):
    """Compatibility projection of the D12.10 policy; no actuation.

    A single exposure window is insufficient for a new research operation.
    Positive decisions require explicit phase/program context.
    """
    from recovery_policy import RecoveryDecisionPolicy
    return RecoveryDecisionPolicy().decide_desulfation(
        domain, exposure, context=context, budget_window=budget_window,
        proposed_target=proposed_target, proposal_evidence=proposal_evidence)


__all__ = [
    "DesulfationAction",
    "DesulfationDecision",
    "DesulfationTarget",
    "DesulfationResearchDomain",
    "DesulfationExposure",
    "ResearchBudgetWindow",
    "ResearchBudgetAssessment",
    "assess_research_budget",
    "ResearchDesulfationDecision",
    "evaluate_research_desulfation",
    "decide_desulfation",
    "select_desulfation_target",
]
