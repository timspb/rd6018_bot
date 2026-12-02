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
    ANALYSIS_REVIEW = "ANALYSIS_REVIEW"
    MANUAL_MEASUREMENT = "MANUAL_MEASUREMENT"
    TREATMENT_EXECUTION = "TREATMENT_EXECUTION"
    TREATMENT_REVIEW = "TREATMENT_REVIEW"
    TREATMENT_COMPLETION = "TREATMENT_COMPLETION"
    SERVICE_DISPOSITION = "SERVICE_DISPOSITION"


class SequenceStatus(str, Enum):
    NEXT_STEP_REVIEW = "NEXT_STEP_REVIEW"
    AWAIT_PHYSICAL_OFF = "AWAIT_PHYSICAL_OFF"
    AWAIT_CONDITION = "AWAIT_CONDITION"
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
    # Optional immutable research composition snapshot, not another executor.
    # D18's existing cursor remains the only step-order owner.
    research_document_json: str | None = None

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
        if self.research_document_json is not None:
            import json
            from runtime.charge.programs.research_program_schema import (
                validate_research_program,
            )
            if type(self.research_document_json) is not str:
                raise ValueError("invalid pinned research composition")
            doc=json.loads(self.research_document_json)
            canonical=validate_research_program({
                k:v for k,v in doc.items() if k!="bindings"})
            if (doc["battery_id"]!=self.battery_id
                    or tuple(s["id"] for s in canonical["stages"])!=
                       tuple(s.reference for s in self.steps)):
                raise ValueError("research program stages do not bind D18 sequence")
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


def _valid_visited_steps(plan,position,completed):
    if plan.research_document_json is None:
        return completed==tuple(s.reference for s in plan.steps[:position])
    if not isinstance(completed,tuple):
        return False
    import json
    from collections import Counter
    document=json.loads(plan.research_document_json)
    expected={s.reference:s for s in plan.steps}
    bounds={s["id"]:s["max_visits"] for s in document["stages"]}
    counts=Counter(completed)
    if not completed:
        return position==0
    if completed[0]!=plan.steps[0].reference:
        return False
    if (len(completed)>document["limits"]["max_transitions"]
            or any(key not in expected or count>bounds[key]
                   for key,count in counts.items())):
        return False
    allowed={step["id"]:{edge["to"] for edge in step["transitions"]}
             for step in document["stages"]}
    if any(nxt not in allowed[current]
           for current,nxt in zip(completed,completed[1:])):
        return False
    last=completed[-1]
    if position==len(plan.steps):
        return not allowed[last]
    return (position>0 and plan.steps[position].reference in allowed[last])


def _discharge_visits(plan,position,completed):
    if plan.research_document_json is None:
        return sum(plan.steps[i].kind is SequenceStepKind.DISCHARGE
                   for i in range(position))
    kinds={s.reference:s.kind for s in plan.steps}
    return sum(kinds.get(ref) is SequenceStepKind.DISCHARGE for ref in completed)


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
    # Stage outcomes belong to THIS existing immutable D18 cursor. They are
    # not a second journal, scheduler or a per-stage START authority.
    research_stage_history: tuple[dict, ...] = ()

    def __post_init__(self):
        if (not isinstance(self.plan, SequencePlan)
                or type(self.position) is not int
                or self.position < 0 or self.position > len(self.plan.steps)
                or type(self.completed) is not tuple
                or not _valid_visited_steps(self.plan,self.position,self.completed)
                or type(self.halted) is not bool
                or (self.plan.research_document_json is not None
                    and (type(self.research_stage_history) is not tuple
                         or len(self.research_stage_history)!=len(self.completed)
                         or any(not isinstance(item,dict)
                                or item.get("stage")!=self.completed[index]
                                or item.get("outcome") not in (
                                    "COMPLETED","GOAL_REACHED","PLANNED_DOSE",
                                    "NO_EFFECT","REPEATS_EXHAUSTED")
                                for index,item in enumerate(self.research_stage_history))))
                or (self.plan.research_document_json is None
                    and bool(self.research_stage_history))
                or type(self.completed_discharge_sessions) is not tuple
                or len(self.completed_discharge_sessions)!=_discharge_visits(
                    self.plan,self.position,self.completed)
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
    # Values from the pure, local research condition evaluator; never
    # synthetic evidence of physical completion or actuator authority.
    condition_evaluations: tuple[dict, ...] = ()

    def metadata(self) -> dict:
        response={
            "status": self.status.value,
            "reason": self.reason,
            "next_reference": self.next_reference,
            "completed": list(self.cursor.completed),
            "may_actuate": False,
            "physical_admission": "EXTERNAL_SINGLE_OWNER_REQUIRED",
        }
        if self.cursor.plan.research_document_json is not None:
            import json
            from collections import Counter
            doc=json.loads(self.cursor.plan.research_document_json)
            response.update({
                "program_id":doc["id"],"program_version":doc["version"],
                "battery_id":doc["battery_id"],
                "exact_recipe_bindings":doc["bindings"],
                "stage_visits":dict(Counter(self.cursor.completed)),
                "completed_discharge_sessions":list(
                    self.cursor.completed_discharge_sessions),
                "stage_results":list(self.cursor.research_stage_history),
                "condition_evaluations":list(self.condition_evaluations),
                "owner_result_reference":self.cursor.plan.review_reference,
                "physical_start_authorized":False,
            })
        return response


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
    research_samples: tuple[dict, ...] | None = None,
    research_stage_results: dict[str, str] | None = None,
    research_now_s: float | None = None,
    research_stage_elapsed_s: float | None = None,
    research_program_elapsed_s: float | None = None,
    research_outcome: str | None = None,
    research_off_receipt: object | None = None,
    research_native_off_reference: str | None = None,
    research_visit_observation: dict | None = None,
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
                       SequenceStepKind.TREATMENT_COMPLETION,
                       SequenceStepKind.TREATMENT_EXECUTION,
                       SequenceStepKind.MANUAL_MEASUREMENT):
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
    elif step.kind is SequenceStepKind.TREATMENT_EXECUTION:
        if (treatment_completed is not True
                or not isinstance(treatment_completion_reference,str)
                or not treatment_completion_reference.strip()):
            return halt("treatment_method_completion_unproven")
    elif step.kind is SequenceStepKind.MANUAL_MEASUREMENT:
        import json
        doc=json.loads(cursor.plan.research_document_json or "{}")
        stage=next((x for x in doc.get("stages",())
                    if x["id"]==step.reference),None)
        field=stage.get("observation_field") if stage else None
        if not (field and research_samples is not None
                and any(item.get("source")=="operator"
                        and item.get("quality")=="qualified"
                        and field in item.get("values",{})
                        for item in research_samples)):
            return SequenceDecision(cursor,SequenceStatus.AWAIT_CONDITION,
                                    "manual_measurement_not_recorded",
                                    step.reference)
    elif step.kind is SequenceStepKind.ANALYSIS_REVIEW:
        if research_samples is None or research_stage_results is None:
            return SequenceDecision(cursor,SequenceStatus.AWAIT_CONDITION,
                                    "local_analytical_results_missing",
                                    step.reference)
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
        if (cursor.plan.research_document_json is not None
                and step.program.mode is DischargeProgram.CAPACITY
                and cursor.pending_capacity_rest is None):
            return halt("capacity_requires_prepared_charge_and_rest")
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
            # Early analytical exposure completion is NOT model full-charge
            # completion. Only the original port's independently verified OFF
            # receipt can retire this electrical exposure before a new stage.
            from runtime.charge.programs.recipe_dispatch import ActionReceipt
            if (cursor.plan.research_document_json is None
                    or research_outcome not in (
                        "GOAL_REACHED","PLANNED_DOSE","NO_EFFECT")
                    or not isinstance(research_off_receipt,ActionReceipt)
                    or research_off_receipt.accepted is not True
                    or research_off_receipt.verified is not True
                    or research_off_receipt.output_off is not True
                    or not isinstance(
                        research_off_receipt.native_off_witness_reference,str)
                    or not research_off_receipt.native_off_witness_reference.startswith(
                        "execution-port-off:")):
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
            if charge_method_completed is not True:
                return halt("CAPACITY_requires_completed_model_charge_not_early_goal")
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
    next_position=cursor.position+1
    if cursor.plan.research_document_json is not None:
        import json
        from collections import Counter
        from runtime.charge.programs.research_program_routing import (
            route_reviewed_stage,
        )
        if (research_samples is None or research_stage_results is None
                or research_now_s is None or research_stage_elapsed_s is None
                or research_program_elapsed_s is None):
            return SequenceDecision(cursor,SequenceStatus.AWAIT_CONDITION,
                                    "local_research_context_not_ready",
                                    step.reference)
        from runtime.charge.analytics.research_conditions import RESULTS
        outcome=research_outcome or "COMPLETED"
        if outcome not in RESULTS or outcome in (
                "LIMIT","DATA_INVALID","SAFETY_STOP","OPERATOR_STOP",
                "REVIEW_REQUIRED"):
            return halt("research_stage_not_safely_completed")
        visits=dict(Counter((*cursor.completed,step.reference)))
        outcomes=dict(research_stage_results)
        outcomes[step.reference]=outcome
        routing=route_reviewed_stage(
            json.loads(cursor.plan.research_document_json),
            current_stage=step.reference,outcome=outcome,
            visits=visits,stage_results=outcomes,
            samples=research_samples,now_s=research_now_s,
            stage_elapsed_s=research_stage_elapsed_s,
            program_elapsed_s=research_program_elapsed_s)
        if routing.status=="WAIT_DATA":
            return SequenceDecision(cursor,SequenceStatus.AWAIT_CONDITION,
                                    routing.reason,step.reference,
                                    condition_evaluations=routing.conditions)
        if routing.status not in ("NEXT_REVIEWED_STAGE","FINISHED"):
            return halt("research_transition_"+routing.reason)
        if routing.status=="FINISHED":
            next_position=len(cursor.plan.steps)
        else:
            next_position=next(
                index for index,item in enumerate(cursor.plan.steps)
                if item.reference==routing.next_stage)
    history=cursor.research_stage_history
    if cursor.plan.research_document_json is not None:
        history=(*history,{
            "stage":step.reference,"visit":visits[step.reference],
            "outcome":outcome,"transition_reason":routing.reason,
            "next_stage":routing.next_stage,
            "condition_evaluations":list(routing.conditions),
            "observed":(
                dict(research_visit_observation)
                if isinstance(research_visit_observation,dict) else None),
            "verified_off_reference":(
                research_off_receipt.native_off_witness_reference
                if research_off_receipt is not None else
                research_native_off_reference
                if charge_method_completed is True
                and isinstance(research_native_off_reference,str)
                and research_native_off_reference.startswith("execution-port-off:")
                else None),
            "discharge_session":(
                discharge_tick.attempt.session_id if
                step.kind is SequenceStepKind.DISCHARGE else None),
        })
    advanced=replace(cursor,position=next_position,
                     research_stage_history=history,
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
    reviewed=inspect_sequence(advanced)
    if cursor.plan.research_document_json is not None:
        return replace(reviewed,condition_evaluations=routing.conditions)
    return reviewed


__all__ = ["SequenceStepKind","SequenceStatus","SequenceStep",
           "SequencePlan","SequenceCursor","SequenceDecision",
           "inspect_sequence","complete_reviewed_step"]
