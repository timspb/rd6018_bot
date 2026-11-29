"""Conservative recovery exposure budgets. No measurements or physical IO."""
from __future__ import annotations
from dataclasses import dataclass, replace
import math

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
class RecoveryScopeBudget:
    """Independent wall and exposure cap for one phase OR entire program.

    Bounds are explicit, never inherited from historical charger defaults.
    elapsed_wall_upper_s includes OFF/rest/link loss/restart; a lost clock
    or unknown exposure is None, never zero. Attempts count reservations,
    not successful treatment. Future window includes containment to OFF.
    """
    domain: DesulfationResearchDomain
    max_wall_s: float
    elapsed_wall_upper_s: float | None
    next_wall_through_off_upper_s: float | None
    max_attempts: int
    reserved_attempts: int | None
    additional_attempts: int
    exposure: ResearchBudgetWindow

    def assess(self) -> ResearchBudgetAssessment:
        values = (self.max_wall_s,self.elapsed_wall_upper_s,
                  self.next_wall_through_off_upper_s)
        if (any(type(x) not in (int,float) or not math.isfinite(x) for x in values)
                or self.max_wall_s <= 0 or self.elapsed_wall_upper_s < 0
                or self.next_wall_through_off_upper_s <= 0
                or any(type(x) is not int for x in (self.max_attempts,
                       self.reserved_attempts,self.additional_attempts))
                or self.max_attempts <= 0 or self.reserved_attempts < 0
                or self.additional_attempts < 0):
            return ResearchBudgetAssessment("desulfation_data_invalid")
        result = assess_research_budget(self.domain,self.exposure)
        if result.charged_upper_s is None:
            return result
        if (self.elapsed_wall_upper_s < result.charged_upper_s
                or self.next_wall_through_off_upper_s < self.exposure.next_window_through_off_upper_s):
            return ResearchBudgetAssessment("desulfation_data_invalid")
        if (math.nextafter(self.elapsed_wall_upper_s+self.next_wall_through_off_upper_s,math.inf)
                >= self.max_wall_s
                or self.reserved_attempts+self.additional_attempts > self.max_attempts):
            return replace(result,reason="desulfation_budget_exhausted")
        return result


@dataclass(frozen=True)
class RecoveryBudgetPair:
    phase: RecoveryScopeBudget
    program: RecoveryScopeBudget

    def assess(self) -> tuple[ResearchBudgetAssessment,ResearchBudgetAssessment]:
        return self.phase.assess(), self.program.assess()
