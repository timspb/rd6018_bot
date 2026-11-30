"""D08 source-of-truth boundary for finite Native exposure coverage.

This is a deterministic contract over the actual Native stage possibilities,
not a second engine or a guess at physical OFF latency. The existing Native
AUTO owner can enter several energized stages, revisit MAIN after OFF, and
finish in Output-ON Storage. A DESULF-only budget can never authorize that.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from runtime.charge.evidence.reviewed_budget_plan import ReviewedBudgetPlan

# Stable *plan* phase names, not runtime state literals. The existing owner
# uses MAIN, DESULFATION, MIX, SAFE_WAIT, COOLING, DONE and Storage intents.
# PREP may be energized from START for a low-voltage battery.
ENERGIZED: Final = ("native:PREP", "native:MAIN", "native:DESULFATION", "native:MIX")
OFF_OR_TRANSITION: Final = ("native:SAFE_WAIT", "native:COOLING")
# Native DONE may request Storage Output ON without a finite end-time.
UNBOUNDED: Final = ("native:STORAGE",)
ALL_PHASES: Final = ENERGIZED + OFF_OR_TRANSITION + UNBOUNDED


@dataclass(frozen=True)
class NativeBudgetCoverage:
    missing_phase_ids: tuple[str, ...]
    unexpected_phase_ids: tuple[str, ...]
    incorrect_desulf_ids: tuple[str, ...]
    stage_closure_proven: bool
    physical_off_upper_proven: bool
    storage_off_proven: bool
    executable: bool
    blockers: tuple[str, ...]


def assess_native_budget_coverage(plan: ReviewedBudgetPlan,
                                  *, stage_closure_proven: bool = False,
                                  physical_off_upper_proven: bool = False,
                                  storage_off_proven: bool = False) -> NativeBudgetCoverage:
    """Report full Native budget gaps; *never* infer physical proof from plan.

    Positive proof inputs are reserved for future independent witnesses from
    the one physical execution/clock owner. No current production caller has
    these witnesses; the ordinary operator-facing report calls this with all
    three False. This module NEVER grants START or schedules physical Output.
    """
    if not isinstance(plan, ReviewedBudgetPlan):
        raise ValueError("native coverage requires typed reviewed plan")
    if any(type(x) is not bool for x in (
        stage_closure_proven, physical_off_upper_proven, storage_off_proven
    )):
        raise ValueError("native coverage requires typed proof flags")
    ids={p.phase_id for p in plan.phases}
    missing=tuple(x for x in ALL_PHASES if x not in ids)
    unexpected=tuple(sorted(ids.difference(ALL_PHASES)))
    incorrect=tuple(sorted(set(plan.desulfation_phase_ids).symmetric_difference(
        {"native:DESULFATION"})))
    blockers=[]
    if missing:
        blockers.append("native_budget_missing_possible_phases")
    if unexpected:
        blockers.append("native_budget_noncanonical_phases")
    if incorrect:
        blockers.append("native_budget_desulf_identity_mismatch")
    if plan.mixed is not None:
        blockers.append("native_budget_mixed_hardware_not_accepted")
    if not stage_closure_proven:
        blockers.append("native_budget_stage_transition_closure_unproven")
    if not physical_off_upper_proven:
        blockers.append("native_budget_physical_off_upper_unproven")
    if not storage_off_proven:
        blockers.append("native_budget_storage_on_unbounded")
    # No production Native stage transaction/clock source can yet bind these
    # flags to the existing ExecutionPort. Always HOLD, even when a caller
    # asserts all three proofs. This is report data, never a START grant.
    blockers.append("native_budget_production_execution_binding_missing")
    return NativeBudgetCoverage(
        missing,unexpected,incorrect,stage_closure_proven,
        physical_off_upper_proven,storage_off_proven,False,tuple(blockers))


__all__=["ALL_PHASES","ENERGIZED","OFF_OR_TRANSITION","UNBOUNDED",
         "NativeBudgetCoverage","assess_native_budget_coverage"]
