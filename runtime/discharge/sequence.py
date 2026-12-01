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
from runtime.discharge.charge_preparation import ReviewedFullChargePreparation
from runtime.discharge.postcharge_rest import ReviewedPostChargeRest
from runtime.discharge.stop_policy import Result, Reason, Decision, finalize


class SequenceStepKind(str, Enum):
    INITIAL_DIAGNOSTICS = "INITIAL_DIAGNOSTICS"
    DISCHARGE = "DISCHARGE"
    CHARGE_REVIEW = "CHARGE_REVIEW"
    REST_REVIEW = "REST_REVIEW"
    TREATMENT_REVIEW = "TREATMENT_REVIEW"
    TREATMENT_COMPLETION = "TREATMENT_COMPLETION"
    SERVICE_DISPOSITION = "SERVICE_DISPOSITION"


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
        if (len(loads) > self.max_discharge_attempts
                or any(s.program.battery_id != self.battery_id for s in loads)):
            raise ValueError("sequence_discharge_plan_invalid")
        if self.steps[0].kind is not SequenceStepKind.INITIAL_DIAGNOSTICS:
            raise ValueError("service_must_begin_with_independent_diagnosis")
        for i, step in enumerate(self.steps):
            if (step.kind is SequenceStepKind.DISCHARGE
                    and step.program.mode is DischargeProgram.CAPACITY):
                # No Qout from unknown SOC: both stages are separate reviewed
                # decisions; matching typed charging/REST evidence is supplied
                # by the existing independent review owner, never guessed.
                if (i < 2 or self.steps[i-2].kind is not
                        SequenceStepKind.CHARGE_REVIEW or
                        self.steps[i-1].kind is not SequenceStepKind.REST_REVIEW):
                    raise ValueError("capacity_requires_charge_and_rest_preparation")
        for i, step in enumerate(self.steps):
            if (step.kind is SequenceStepKind.TREATMENT_REVIEW
                    and (i+1 == len(self.steps) or
                         self.steps[i+1].kind is not SequenceStepKind.TREATMENT_COMPLETION)):
                raise ValueError("treatment_selection_requires_separate_completion_step")
            if (step.kind is SequenceStepKind.TREATMENT_COMPLETION
                    and (i == 0 or self.steps[i-1].kind is not SequenceStepKind.TREATMENT_REVIEW)):
                raise ValueError("treatment_completion_requires_prior_selection")
        # Never finish a service plan with an empty/unknown SOC after load.
        # A reviewed disposition may elect retirement; otherwise an explicit
        # concluding charge review must follow, never an implicit auto-ON.
        if loads and self.steps[-1].kind not in (
                SequenceStepKind.CHARGE_REVIEW,
                SequenceStepKind.SERVICE_DISPOSITION):
            raise ValueError("service_requires_final_charge_or_retirement_review")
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
    # The existing sequence cursor must retain exact discharged session IDs,
    # otherwise one qualified endpoint can be replayed as multiple Q tests.
    completed_discharge_sessions: tuple[str, ...] = ()
    diagnostic_decision_reference: str | None = None
    # Evidence is attached to the existing cursor, never a new service owner.
    pending_capacity_charge: object | None = None
    pending_capacity_rest: object | None = None

    def __post_init__(self):
        if (not isinstance(self.plan, SequencePlan)
                or type(self.position) is not int
                or self.position < 0 or self.position > len(self.plan.steps)
                or type(self.completed) is not tuple
                or self.completed != tuple(s.reference for s in
                    self.plan.steps[:self.position])
                or type(self.halted) is not bool
                or type(self.completed_discharge_sessions) is not tuple
                or len(self.completed_discharge_sessions)!=sum(
                    self.plan.steps[i].kind is SequenceStepKind.DISCHARGE
                    for i in range(self.position))
                or len(set(self.completed_discharge_sessions))!=len(
                    self.completed_discharge_sessions)
                or any(not isinstance(value,str) or not value.strip()
                       for value in self.completed_discharge_sessions)
                or (self.position > 0 and not (
                    isinstance(self.diagnostic_decision_reference,str)
                    and self.diagnostic_decision_reference.strip()))
                or (self.position == 0
                    and self.diagnostic_decision_reference is not None)
                or (self.pending_capacity_charge is not None
                    and (self.position >= len(self.plan.steps)
                         or self.plan.steps[self.position].kind not in (
                             SequenceStepKind.REST_REVIEW, SequenceStepKind.DISCHARGE)
                         or not isinstance(self.pending_capacity_charge,ReviewedFullChargePreparation)
                         or not self.pending_capacity_charge.valid_for(self.plan.battery_id)))
                or (self.pending_capacity_rest is not None
                    and (self.position >= len(self.plan.steps)
                         or self.plan.steps[self.position].kind is not SequenceStepKind.DISCHARGE
                         or self.pending_capacity_charge is None
                         or not isinstance(self.pending_capacity_rest, ReviewedPostChargeRest)
                         or not self.pending_capacity_rest.valid_for(
                             self.pending_capacity_charge)))):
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
    discharge_tick: object | None = None,
    charge_method_completed: bool | None = None,
    full_charge_preparation: object | None = None,
    rest_comparable: bool | None = None,
    postcharge_rest_review: object | None = None,
    diagnostics_accepted: bool | None = None,
    treatment_reviewed: bool | None = None,
    treatment_completed: bool | None = None,
    treatment_completion_reference: str | None = None,
    service_retired: bool | None = None,
    diagnostic_decision_reference: str | None = None,
    treatment_diagnosis_reference: str | None = None,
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
    # Pure diagnostic/decision steps do not consume a load witness. In
    # particular, first inspection must work before a BW600 is connected.
    # A completed charging step still requires RD independently OFF. Every
    # discharge retains the stricter dual-OFF and exposure fence.
    if step.kind is SequenceStepKind.DISCHARGE:
        if any(v is not True for v in (
                independent_rd_off, independent_bw_off, physical_load_off,
                exposure_bounded_until_off)):
            return halt("dual_physical_off_or_exposure_unproven",True)
    elif step.kind in (SequenceStepKind.CHARGE_REVIEW,
                       SequenceStepKind.REST_REVIEW,
                       SequenceStepKind.TREATMENT_COMPLETION):
        if independent_rd_off is not True:
            return halt("charge_rest_or_treatment_rd_physical_off_unproven",True)
    if independent_review_accepted is not True:
        return halt("independent_next_step_review_missing")
    pending_charge = None
    pending_rest = None
    if step.kind is SequenceStepKind.INITIAL_DIAGNOSTICS:
        if (diagnostics_accepted is not True
                or not isinstance(diagnostic_decision_reference,str)
                or not diagnostic_decision_reference.strip()):
            return halt("initial_diagnostics_not_accepted")
    elif step.kind is SequenceStepKind.TREATMENT_REVIEW:
        if (treatment_reviewed is not True
                or treatment_diagnosis_reference is None
                or treatment_diagnosis_reference != cursor.diagnostic_decision_reference):
            return halt("treatment_not_selected_from_independent_diagnosis")
    elif step.kind is SequenceStepKind.TREATMENT_COMPLETION:
        # Choice and actual completion are separate events. The independent
        # stage owner must report completion and physical OFF; selecting a
        # treatment must not advance into the post-treatment capacity path.
        if (treatment_completed is not True
                or not isinstance(treatment_completion_reference, str)
                or not treatment_completion_reference.strip()
                or treatment_completion_reference == step.reference):
            return halt("treatment_independent_completion_unproven")
    elif step.kind is SequenceStepKind.SERVICE_DISPOSITION:
        if service_retired is not True:
            return halt("post_discharge_charge_or_retirement_decision_required")
    elif step.kind is SequenceStepKind.DISCHARGE:
        from runtime.discharge.offline_monitor import (
            DischargeTick, finalize_observed_discharge,
        )
        # A Decision/Result pair alone is transferable across batteries and
        # methods. Only this specific reviewed load monitor's terminal tick
        # may advance this exact immutable sequence step. An external BW RUN
        # bit or independently typed OFF flags cannot supply that binding.
        if (not isinstance(discharge_tick,DischargeTick)
                or discharge_tick.attempt.session_id in cursor.completed_discharge_sessions
                or discharge_tick.attempt.program != step.program
                or discharge_tick.attempt.stop != discharge_tick.decision
                or discharge_tick.decision != discharge_decision
                or discharge_tick.attempt.sample_count < 2
                or discharge_tick.attempt.last_sample is None
                or discharge_tick.attempt.qualified_coverage is not True):
            return halt("discharge_exact_program_terminal_monitor_missing")
        if cursor.pending_capacity_rest is not None:
            # The exact preparation checked before physical load ON must
            # survive on the same reducer attempt until its terminal report.
            a=discharge_tick.attempt
            if (a.prepared_start_at_s is None
                    or a.preparation_charge_session_reference !=
                       cursor.pending_capacity_charge.charge_session_reference
                    or a.preparation_rest_observation_reference !=
                       cursor.pending_capacity_rest.rest_observation_reference):
                return halt("capacity_discharge_prestart_binding_missing")
        if (finalize_observed_discharge(
                discharge_tick,
                independent_physical_load_off=physical_load_off,
                total_exposure_until_physical_off_bounded=(
                    exposure_bounded_until_off),
                full_protocol_coverage_verified=independent_review_accepted)
                is not discharge_result):
            return halt("discharge_terminal_monitor_not_finalised")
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
            (Reason.ENDPOINT, Result.FULL) if step.program.mode is DischargeProgram.CAPACITY
            else (Reason.ENDPOINT, Result.PARTIAL) if step.program.mode is DischargeProgram.RESIDUAL_CHARGE
            else (Reason.COMPLETE, Result.PARTIAL)
        )
        if (discharge_decision.reason, discharge_result) != expected:
            return halt("discharge_stop_not_reviewed_program_completion")
    elif step.kind is SequenceStepKind.CHARGE_REVIEW:
        if charge_method_completed is not True:
            return halt("charge_external_completion_unproven")
        # Only a charge immediately preparing a reviewed CAPACITY test needs
        # independent full-model preparation. Routine service charge is not
        # silently recast as a capacity qualification.
        followed_by_capacity = (
            cursor.position + 2 < len(cursor.plan.steps)
            and cursor.plan.steps[cursor.position+1].kind is SequenceStepKind.REST_REVIEW
            and cursor.plan.steps[cursor.position+2].kind is SequenceStepKind.DISCHARGE
            and cursor.plan.steps[cursor.position+2].program.mode is DischargeProgram.CAPACITY
        )
        if followed_by_capacity:
            from runtime.discharge.charge_preparation import ReviewedFullChargePreparation
            if (not isinstance(full_charge_preparation, ReviewedFullChargePreparation)
                    or not full_charge_preparation.valid_for(cursor.plan.battery_id)):
                return halt("capacity_requires_independently_reviewed_full_model_charge")
            pending_charge = full_charge_preparation
    elif step.kind is SequenceStepKind.REST_REVIEW:
        if rest_comparable is not True:
            return halt("independently_comparable_rest_unproven")
        followed_by_capacity = (
            cursor.position + 1 < len(cursor.plan.steps)
            and cursor.plan.steps[cursor.position+1].kind is SequenceStepKind.DISCHARGE
            and cursor.plan.steps[cursor.position+1].program.mode is DischargeProgram.CAPACITY
        )
        if followed_by_capacity:
            from runtime.discharge.postcharge_rest import ReviewedPostChargeRest
            if (not isinstance(postcharge_rest_review, ReviewedPostChargeRest)
                    or not postcharge_rest_review.valid_for(cursor.pending_capacity_charge)):
                return halt("capacity_requires_matched_independent_rest_review")
            pending_charge = cursor.pending_capacity_charge
            pending_rest = postcharge_rest_review
    else:
        return halt("unreviewed_sequence_step_kind")
    advanced=replace(cursor,position=cursor.position+1,
                     completed=(*cursor.completed,step.reference),
                     pending_capacity_charge=pending_charge,
                     pending_capacity_rest=pending_rest,
                     diagnostic_decision_reference=(
                         diagnostic_decision_reference
                         if step.kind is SequenceStepKind.INITIAL_DIAGNOSTICS
                         else cursor.diagnostic_decision_reference),
                     completed_discharge_sessions=(
                         (*cursor.completed_discharge_sessions,
                          discharge_tick.attempt.session_id)
                         if step.kind is SequenceStepKind.DISCHARGE
                         else cursor.completed_discharge_sessions))
    return inspect_sequence(advanced)


__all__ = ["SequenceStepKind","SequenceStatus","SequenceStep",
           "SequencePlan","SequenceCursor","SequenceDecision",
           "inspect_sequence","complete_reviewed_step"]
