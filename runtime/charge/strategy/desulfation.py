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


@dataclass(frozen=True)
class DesulfationResearchDomain:
    evidence_reference: str
    max_voltage_v: float
    max_current_a: float
    max_active_s: float
    max_ah: float
    max_wh: float

    def __post_init__(self):
        if not isinstance(self.evidence_reference, str) or not self.evidence_reference.strip():
            raise ValueError("reviewed research domain required")
        for value in (self.max_voltage_v, self.max_current_a, self.max_active_s,
                      self.max_ah, self.max_wh):
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError("explicit positive finite research limits required")


@dataclass(frozen=True)
class ResearchBudgetWindow:
    """Caller-supplied upper bounds, never derived from the sampled trace.

    Potential ON time starts before the first possibly effective command,
    includes gaps and ends only at independently proven OFF. A restart
    without a conservative elapsed bound is represented by None. The
    prospective window includes the next exposure and worst-case time to
    physical OFF; a nominal poll or lease setting is not such a guarantee.
    The voltage/current upper bounds must be physically established by the
    existing execution/safety owner, not just declared working setpoints.
    """
    potential_on_upper_s: float | None
    next_window_through_off_upper_s: float | None
    enforced_voltage_upper_v: float | None
    enforced_current_upper_a: float | None


@dataclass(frozen=True)
class ResearchBudgetAssessment:
    reason: str
    charged_upper_s: float | None = None
    charged_upper_ah: float | None = None
    charged_upper_wh: float | None = None
    remaining_s: float | None = None
    remaining_ah: float | None = None
    remaining_wh: float | None = None

    @property
    def can_continue(self) -> bool:
        return self.reason == "research_budget_within_bounds"


def assess_research_budget(domain: DesulfationResearchDomain,
                           window: ResearchBudgetWindow | None) -> ResearchBudgetAssessment:
    """Conservative arithmetic only. Does not prove the supplied physical bounds.

    Charge every potentially ON second at the independently established
    maximum U/I. Sampled Ah/Wh cannot reduce this upper bound. No grant
    when elapsed/containment time or actual physical bounds are unknown.
    """
    if not isinstance(window, ResearchBudgetWindow):
        return ResearchBudgetAssessment("desulfation_data_invalid")
    elapsed, future, u, i = (
        window.potential_on_upper_s, window.next_window_through_off_upper_s,
        window.enforced_voltage_upper_v, window.enforced_current_upper_a,
    )
    if (any(type(x) not in (int,float) or not math.isfinite(x)
            for x in (elapsed,future,u,i))
            or elapsed < 0 or future <= 0 or u <= 0 or i <= 0):
        return ResearchBudgetAssessment("desulfation_data_invalid")
    if u > domain.max_voltage_v or i > domain.max_current_a:
        return ResearchBudgetAssessment("desulfation_safety_stop")
    ah = elapsed*i/3600.
    wh = elapsed*u*i/3600.
    future_ah = future*i/3600.
    future_wh = future*u*i/3600.
    if not all(math.isfinite(x) for x in (ah,wh,future_ah,future_wh)):
        return ResearchBudgetAssessment("desulfation_data_invalid")
    left_s = domain.max_active_s-elapsed
    left_ah = domain.max_ah-ah
    left_wh = domain.max_wh-wh
    # Compare prospective totals directly, avoiding cancellation when
    # subtracting remaining budget. Round toward the conservative side.
    total_s = math.nextafter(elapsed + future, math.inf)
    total_ah = math.nextafter(total_s*i/3600., math.inf)
    total_wh = math.nextafter(total_s*u*i/3600., math.inf)
    enough = (total_s < domain.max_active_s and total_ah < domain.max_ah
              and total_wh < domain.max_wh)
    return ResearchBudgetAssessment(
        "research_budget_within_bounds" if enough else "desulfation_budget_exhausted",
        elapsed,ah,wh,max(0.,left_s),max(0.,left_ah),max(0.,left_wh))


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


def evaluate_research_desulfation(
    domain: DesulfationResearchDomain, exposure: DesulfationExposure, *,
    proposed_target: DesulfationTarget | None = None,
    proposal_evidence: str | None = None,
    budget_window: ResearchBudgetWindow | None = None,
) -> ResearchDesulfationDecision:
    """Pure policy contract for reviewed experimental exposures.

    Active seconds/Ah/Wh must be independently measured by the existing
    observer, not wall time or assumptions about a setpoint. A diagnostic
    pause is a request for OFF/reassessment via the existing owner.
    This function never confirms physical OFF, chemistry or actuation.
    """
    def stop(reason):
        return ResearchDesulfationDecision(
            DesulfationDecision(DesulfationAction.STOP_AND_DIAGNOSE, reason))
    if exposure.safe is not True:
        return stop("desulfation_safety_stop")
    values = (exposure.active_s, exposure.ah, exposure.wh,
              exposure.actual_voltage_v, exposure.actual_current_a,
              exposure.confirmed_target.voltage_v, exposure.confirmed_target.current_a)
    if (exposure.valid is not True or exposure.mode not in {"CC", "CV"}
            or any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in values)
            or min(exposure.confirmed_target.voltage_v, exposure.confirmed_target.current_a) <= 0
            or exposure.response not in {"unknown", "supported", "no_effect", "pause_required"}):
        return stop("desulfation_data_invalid")
    if (max(exposure.actual_voltage_v, exposure.confirmed_target.voltage_v) > domain.max_voltage_v
            or max(exposure.actual_current_a, exposure.confirmed_target.current_a) > domain.max_current_a):
        return stop("desulfation_safety_stop")
    if (exposure.active_s >= domain.max_active_s or exposure.ah >= domain.max_ah
            or exposure.wh >= domain.max_wh):
        return stop("desulfation_budget_exhausted")
    if exposure.response in {"no_effect", "pause_required", "unknown"}:
        return stop("desulfation_response_unestablished")
    budget = assess_research_budget(domain, budget_window)
    if not budget.can_continue:
        return stop(budget.reason)
    # A contradiction between observed exposure and the asserted physical
    # upper bound invalidates the proposed budget, not the observed data.
    if (exposure.active_s > budget.charged_upper_s
            or exposure.ah > budget.charged_upper_ah
            or exposure.wh > budget.charged_upper_wh):
        return stop("desulfation_data_invalid")
    if (max(exposure.actual_voltage_v, exposure.confirmed_target.voltage_v)
            > budget_window.enforced_voltage_upper_v
            or max(exposure.actual_current_a, exposure.confirmed_target.current_a)
            > budget_window.enforced_current_upper_a):
        return stop("desulfation_safety_stop")
    if proposed_target is not None:
        if not isinstance(proposal_evidence, str) or not proposal_evidence.strip():
            return stop("desulfation_response_unestablished")
        v, i = proposed_target.voltage_v, proposed_target.current_a
        if (any(type(x) not in (int, float) or not math.isfinite(x) or x <= 0 for x in (v, i))
                or v > domain.max_voltage_v or i > domain.max_current_a):
            return stop("desulfation_safety_stop")
        # No automatic increase in either target in this initial contract.
        # Higher exposures require a separately reviewed research step.
        if v > exposure.confirmed_target.voltage_v or i > exposure.confirmed_target.current_a:
            return stop("desulfation_response_unestablished")
    return ResearchDesulfationDecision(
        DesulfationDecision(DesulfationAction.CONTINUE, "reviewed_research_exposure"),
        proposed_target,
    )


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
