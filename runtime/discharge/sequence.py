"""D13 composite/CYCLE discharge planning over canonical reviewed programs.

Pure immutable workflow: no BW600 driver, START/ON, timers, database, executor
or implicit charge after discharge. Every load segment needs its own accepted
physical admission from the one real owner; completion requires independently
proven dual OFF, final outcome, and independently reviewed next-step decision.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum

from runtime.discharge.program import ReviewedProgram, DischargeProgram
from runtime.discharge.stop_policy import Result, Reason, Decision, finalize


class SequenceStepKind(str, Enum):
    DISCHARGE = "DISCHARGE"
    CHARGE_REVIEW = "CHARGE_REVIEW"
    REST_REVIEW = "REST_REVIEW"


class SequenceStatus(str, Enum):
    NEXT_STEP_REVIEW = "NEXT_STEP_REVIEW"
    AWAIT_PHYSICAL_OFF = "AWAIT_PHYSICAL_OFF"
    STOP_AND_REVIEW = "STOP_AND_REVIEW"
    FINISHED = "FINISHED"


@dataclass(frozen=True)
class SequenceStep:
    kind: SequenceStepKind
    reference: str
    program: ReviewedProgram | None = None

    def __post_init__(self):
        if (not isinstance(self.kind, SequenceStepKind)
                or not isinstance(self.reference, str)
                or not self.reference.strip()):
            raise ValueError("sequence_step_identity_invalid")
        if self.kind is SequenceStepKind.DISCHARGE:
            if not isinstance(self.program, ReviewedProgram):
                raise ValueError("sequence_discharge_requires_reviewed_program")
        elif self.program is not None:
            raise ValueError("sequence_nonload_step_cannot_have_discharge_program")


@dataclass(frozen=True)
class SequencePlan:
    battery_id: str
    review_reference: str
    steps: tuple[SequenceStep, ...]
    max_discharge_attempts: int

    def __post_init__(self):
        if (not isinstance(self.battery_id, str)
                or not self.battery_id.strip()
                or not isinstance(self.review_reference, str)
                or not self.review_reference.strip()
                or type(self.steps) is not tuple
                or not self.steps
                or any(not isinstance(s, SequenceStep) for s in self.steps)
                or len({s.reference for s in self.steps}) != len(self.steps)
                or type(self.max_discharge_attempts) is not int
                or self.max_discharge_attempts <= 0):
            raise ValueError("sequence_plan_invalid")
        loads = [s for s in self.steps if s.kind is SequenceStepKind.DISCHARGE]
        if (not loads or len(loads) > self.max_discharge_attempts
                or any(s.program.battery_id != self.battery_id for s in loads)):
            raise ValueError("sequence_discharge_plan_invalid")
        # No chained battery discharge can silently start another load without
        # an independent intervening REST/charge review boundary.
        for a,b in zip(self.steps, self.steps[1:]):
            if a.kind is SequenceStepKind.DISCHARGE and b.kind is SequenceStepKind.DISCHARGE:
                raise ValueError("adjacent_discharge_steps_require_review")
        if self.steps[-1].kind is SequenceStepKind.DISCHARGE:
            raise ValueError("last_discharge_requires_post_off_review")


@dataclass(frozen=True)
class SequenceCursor:
    plan: SequencePlan
    position: int = 0
    completed: tuple[str, ...] = ()
    halted: bool = False

    def __post_init__(self):
        if (not isinstance(self.plan, SequencePlan)
                or type(self.position) is not int
                or self.position < 0 or self.position > len(self.plan.steps)
                or type(self.completed) is not tuple
                or self.completed != tuple(s.reference for s in
                    self.plan.steps[:self.position])
                or type(self.halted) is not bool):
            raise ValueError("sequence_cursor_invalid")


@dataclass(frozen=True)
class SequenceDecision:
    cursor: SequenceCursor
    status: SequenceStatus
    reason: str
    next_reference: str | None
    may_actuate: bool = False

    def metadata(self) -> dict:
        return {
            "status": self.status.value,
            "reason": self.reason,
            "next_reference": self.next_reference,
            "completed": list(self.cursor.completed),
            "may_actuate": False,
            "physical_admission": "EXTERNAL_SINGLE_OWNER_REQUIRED",
        }


def inspect_sequence(cursor: SequenceCursor) -> SequenceDecision:
    """Describe the next manually reviewed step. Never authorizes output."""
    if not isinstance(cursor, SequenceCursor):
        raise ValueError("typed_sequence_cursor_required")
    if cursor.halted:
        return SequenceDecision(cursor, SequenceStatus.STOP_AND_REVIEW,
                                "sequence_halted_no_automatic_resume", None)
    if cursor.position == len(cursor.plan.steps):
        return SequenceDecision(cursor, SequenceStatus.FINISHED,
                                "all_reviewed_steps_completed", None)
    step = cursor.plan.steps[cursor.position]
    return SequenceDecision(cursor, SequenceStatus.NEXT_STEP_REVIEW,
                            "independent_step_admission_required", step.reference)


def complete_reviewed_step(
    cursor: SequenceCursor, *, step_reference: str,
    independent_rd_off: bool | None,
    independent_bw_off: bool | None,
    physical_load_off: bool | None,
    exposure_bounded_until_off: bool | None,
    independent_review_accepted: bool | None,
    discharge_result: Result | None = None,
    discharge_decision: Decision | None = None,
    charge_method_completed: bool | None = None,
    rest_comparable: bool | None = None,
) -> SequenceDecision:
    """Consume external certified result once; uncertain results latch HOLD.

    Discharge cannot advance on an OFF request, pending FULL candidate, or
    missing physical end-to-end coverage. Charge must be a separately accepted
    procedure, not invoked or inferred here. Rest requires independent
    comparability; two isolated OFF telemetry samples are insufficient.
    """
    if not isinstance(cursor, SequenceCursor):
        raise ValueError("typed_sequence_cursor_required")
    current = inspect_sequence(cursor)
    if current.status is not SequenceStatus.NEXT_STEP_REVIEW:
        return current
    step = cursor.plan.steps[cursor.position]
    def halt(reason: str, awaiting_off: bool = False):
        frozen=replace(cursor,halted=True)
        return SequenceDecision(frozen,
            SequenceStatus.AWAIT_PHYSICAL_OFF if awaiting_off
            else SequenceStatus.STOP_AND_REVIEW,reason,None)
    if step_reference != step.reference:
        return halt("sequence_step_identity_mismatch")
    if any(v is not True for v in (
        independent_rd_off, independent_bw_off, physical_load_off,
        exposure_bounded_until_off)):
        return halt("dual_physical_off_or_exposure_unproven",True)
    if independent_review_accepted is not True:
        return halt("independent_next_step_review_missing")
    if step.kind is SequenceStepKind.DISCHARGE:
        if (not isinstance(discharge_decision,Decision)
                or discharge_decision.request_off is not True
                or not isinstance(discharge_result,Result)
                or finalize(discharge_decision,off_proven=True,
                            coverage_valid=True,
                            post_stop_bounds_proven=True) is not discharge_result):
            return halt("discharge_final_result_not_verified")
        # Fail-closed on invalidity, limit, cancel, early protection and safety;
        # PARTIAL due to a safety STOP never authorizes a following step.
        expected = (
            (Reason.ENDPOINT, Result.FULL) if step.program.mode is
                DischargeProgram.CAPACITY else (Reason.COMPLETE, Result.PARTIAL)
        )
        if (discharge_decision.reason, discharge_result) != expected:
            return halt("discharge_stop_not_reviewed_program_completion")
    elif step.kind is SequenceStepKind.CHARGE_REVIEW:
        if charge_method_completed is not True:
            return halt("charge_external_completion_unproven")
    else:
        if rest_comparable is not True:
            return halt("independently_comparable_rest_unproven")
    advanced=replace(cursor,position=cursor.position+1,
                     completed=(*cursor.completed,step.reference))
    return inspect_sequence(advanced)


__all__ = ["SequenceStepKind","SequenceStatus","SequenceStep",
           "SequencePlan","SequenceCursor","SequenceDecision",
           "inspect_sequence","complete_reviewed_step"]
