"""D13 reviewed cycle/custom composition; never an actuator or scheduler."""
from dataclasses import replace
import unittest

from runtime.discharge.program import DischargeProgram
from runtime.discharge.charge_preparation import ReviewedFullChargePreparation
from runtime.discharge.postcharge_rest import ReviewedPostChargeRest
from runtime.discharge.sequence import (
    SequenceStep, SequenceStepKind, SequencePlan, SequenceCursor,
    SequenceStatus, inspect_sequence, complete_reviewed_step,
)
from runtime.discharge.stop_policy import Reason, Result, Decision
from tests.test_d18_discharge_offline import program, begin, sample, advance


def plan():
    first = program(DischargeProgram.CAPACITY)
    second = program(DischargeProgram.PARTIAL)
    return SequencePlan(first.battery_id, "SYNTHETIC-only reviewed cycle",
        (SequenceStep(SequenceStepKind.INITIAL_DIAGNOSTICS,"diagnosis"),
         SequenceStep(SequenceStepKind.CHARGE_REVIEW,"initial-charge"),
         SequenceStep(SequenceStepKind.REST_REVIEW,"initial-rest"),
         SequenceStep(SequenceStepKind.DISCHARGE, "load-capacity", first),
         SequenceStep(SequenceStepKind.CHARGE_REVIEW, "external-charge"),
         SequenceStep(SequenceStepKind.REST_REVIEW, "isolated-rest"),
         SequenceStep(SequenceStepKind.DISCHARGE, "partial-check", second),
         SequenceStep(SequenceStepKind.CHARGE_REVIEW, "final-charge")),
        max_discharge_attempts=2)


def synthetic_rest(charge):
    return ReviewedPostChargeRest(
        battery_id=charge.battery_id,
        charge_session_reference=charge.charge_session_reference,
        rest_observation_reference=charge.charge_session_reference+":rest",
        independent_review_reference=charge.independent_review_reference+":rest",
        started_at_s=charge.completed_at_s,
        completed_at_s=charge.completed_at_s+60.,
        model_rest_method_reference="synthetic:model-rest-protocol",
        rest_method_qualified=True,
        comparable_starting_conditions_reviewed=True,
        physical_output_off_throughout_reviewed=True)


def prepared():
    p=plan()
    return SequenceCursor(p,3,tuple(s.reference for s in p.steps[:3]),
                          diagnostic_decision_reference="synthetic:diagnostic")


def complete(cursor, *, discharge_result=None, discharge_decision=None,
             charge_method_completed=None, rest_comparable=None, **changes):
    step=cursor.plan.steps[cursor.position]
    kwargs=dict(
        step_reference=step.reference, independent_rd_off=True,
        independent_bw_off=True, physical_load_off=True,
        exposure_bounded_until_off=True, independent_review_accepted=True,
        discharge_result=discharge_result, discharge_decision=discharge_decision,
        charge_method_completed=charge_method_completed,
        rest_comparable=rest_comparable,
    )
    if step.kind is SequenceStepKind.DISCHARGE:
        profile=step.program
        tick=CAPACITY_TICK if profile.mode is DischargeProgram.CAPACITY else PARTIAL_TICK
        kwargs["discharge_tick"]=tick
    kwargs.update(changes)
    return complete_reviewed_step(cursor, **kwargs)


CAPACITY_END=Decision(Reason.ENDPOINT,Result.CANDIDATE,True)
PARTIAL_END=Decision(Reason.COMPLETE,Result.PARTIAL,True)
CAPACITY_TICK=advance(begin(program()),sample(0,12.6,3),
                      sample(10,12,3),sample(20,10.8,3))
PARTIAL_TICK=advance(begin(program(DischargeProgram.PARTIAL)),
                     sample(0,12.6,3),sample(10,12,3),sample(20,11.8,3))
PARTIAL_TICK=replace(PARTIAL_TICK,attempt=replace(
    PARTIAL_TICK.attempt,session_id="offline:partial-different-session"))


class DischargeSequenceTests(unittest.TestCase):
    def test_composed_sequence_never_automatically_restarts_or_enables_load(self):
        cursor=prepared()
        status=inspect_sequence(cursor)
        self.assertEqual(status.status,SequenceStatus.NEXT_STEP_REVIEW)
        self.assertFalse(status.may_actuate)
        first=complete(cursor,discharge_result=Result.FULL,
                       discharge_decision=CAPACITY_END)
        self.assertEqual(first.cursor.position,4)
        self.assertEqual(first.next_reference,"external-charge")
        self.assertFalse(first.metadata()["may_actuate"])
        charge=complete(first.cursor,charge_method_completed=True)
        self.assertEqual(charge.next_reference,"isolated-rest")
        rest=complete(charge.cursor,rest_comparable=True)
        self.assertEqual(rest.next_reference,"partial-check")
        second=complete(rest.cursor,discharge_result=Result.PARTIAL,
                        discharge_decision=PARTIAL_END)
        self.assertEqual(second.next_reference,"final-charge")
        final=complete(second.cursor,charge_method_completed=True)
        self.assertEqual(final.status,SequenceStatus.FINISHED)
        self.assertEqual(final.cursor.position,8)
        self.assertEqual(final.metadata()["completed"],
                         [s.reference for s in plan().steps])
        self.assertIs(inspect_sequence(final.cursor).status,SequenceStatus.FINISHED)
        self.assertFalse(final.may_actuate)

    def test_discharge_result_cannot_advance_wrong_battery_or_method(self):
        base=CAPACITY_TICK
        for candidate in (
            None,
            PARTIAL_TICK,
            replace(base,attempt=replace(base.attempt,
                      program=replace(base.attempt.program,
                                      battery_id="different-battery"))),
            replace(base,attempt=replace(base.attempt,
                      program=replace(base.attempt.program,
                                      method_reference="unreviewed-method"))),
            replace(base,attempt=replace(base.attempt,
                      program=replace(base.attempt.program,
                                      program_reference="not-reviewed-program"))),
            replace(base,attempt=replace(base.attempt,
                      qualified_coverage=False)),
            replace(base,attempt=replace(base.attempt,sample_count=1)),
            replace(base,attempt=replace(base.attempt,stop=None)),
        ):
            with self.subTest(candidate=candidate):
                decision=complete(prepared(),
                    discharge_result=Result.FULL,
                    discharge_decision=CAPACITY_END,
                    discharge_tick=candidate)
                self.assertEqual(decision.status,SequenceStatus.STOP_AND_REVIEW)
                self.assertEqual(decision.reason,
                    "discharge_exact_program_terminal_monitor_missing")
                self.assertTrue(decision.cursor.halted)
                self.assertEqual(decision.cursor.position,3)

    def test_same_discharge_session_cannot_claim_before_and_after(self):
        p=program(DischargeProgram.CAPACITY)
        plan_two=SequencePlan(p.battery_id,"synthetic:paired-reviewed",
            (SequenceStep(SequenceStepKind.INITIAL_DIAGNOSTICS,"diagnosis"),
             SequenceStep(SequenceStepKind.CHARGE_REVIEW,"baseline-charge"),
             SequenceStep(SequenceStepKind.REST_REVIEW,"baseline-rest"),
             SequenceStep(SequenceStepKind.DISCHARGE,"before",p),
             SequenceStep(SequenceStepKind.TREATMENT_REVIEW,"treatment"),
             SequenceStep(SequenceStepKind.TREATMENT_COMPLETION,"treatment-complete"),
             SequenceStep(SequenceStepKind.CHARGE_REVIEW,"after-charge"),
             SequenceStep(SequenceStepKind.REST_REVIEW,"after-rest"),
             SequenceStep(SequenceStepKind.DISCHARGE,"after",p),
             SequenceStep(SequenceStepKind.CHARGE_REVIEW,"final-charge")),2)
        cursor=SequenceCursor(plan_two,3,("diagnosis","baseline-charge","baseline-rest"),
                              diagnostic_decision_reference="synthetic:diagnostic")
        def take(cursor,**params):
            return complete_reviewed_step(cursor,
                step_reference=cursor.plan.steps[cursor.position].reference,
                independent_rd_off=True, independent_bw_off=True,
                physical_load_off=True, exposure_bounded_until_off=True,
                independent_review_accepted=True, **params)
        first=take(cursor,discharge_result=Result.FULL,
                   discharge_decision=CAPACITY_END,discharge_tick=CAPACITY_TICK)
        self.assertEqual(first.cursor.completed_discharge_sessions,
                         (CAPACITY_TICK.attempt.session_id,))
        recovery=take(first.cursor,treatment_reviewed=True,
                      treatment_diagnosis_reference="synthetic:diagnostic")
        completion=take(recovery.cursor,treatment_completed=True,
                        treatment_completion_reference="synthetic:completed-treatment")
        charge=take(completion.cursor,charge_method_completed=True,
                    full_charge_preparation=ReviewedFullChargePreparation(
                        battery_id=p.battery_id,
                        model_profile_reference="synthetic:model-profile",
                        charge_session_reference="synthetic:session-after",
                        physical_off_reference="execution-port-off:synthetic:after",
                        independent_review_reference="synthetic:review-after",
                        completed_at_s=1000.,
                        model_profile_applicability_reviewed=True,
                        model_charge_endpoint_reviewed=True,
                        physical_off_independently_reviewed=True))
        rest=take(charge.cursor,rest_comparable=True,
                  postcharge_rest_review=synthetic_rest(
                      charge.cursor.pending_capacity_charge))
        self.assertEqual(rest.cursor.position,8)
        reused=take(rest.cursor,discharge_result=Result.FULL,
                    discharge_decision=CAPACITY_END,discharge_tick=CAPACITY_TICK)
        self.assertEqual(reused.status,SequenceStatus.STOP_AND_REVIEW)
        self.assertEqual(reused.reason,
                         "discharge_exact_program_terminal_monitor_missing")
        from runtime.discharge.capacity_start import bind_prepared_capacity_start
        rest_review=rest.cursor.pending_capacity_rest
        bound=bind_prepared_capacity_start(
            rest.cursor,
            replace(CAPACITY_TICK.attempt,session_id="offline:independent-after",
                    last_sample=None,sample_count=0,stop=None),
            started_at_s=rest_review.completed_at_s+10.,
            last_state_change_at_s=rest_review.started_at_s)
        after_tick=replace(CAPACITY_TICK,attempt=replace(
            CAPACITY_TICK.attempt,session_id="offline:independent-after",
            prepared_start_at_s=bound.prepared_start_at_s,
            preparation_charge_session_reference=bound.preparation_charge_session_reference,
            preparation_rest_observation_reference=bound.preparation_rest_observation_reference))
        accepted=take(rest.cursor,discharge_result=Result.FULL,
                      discharge_decision=CAPACITY_END,discharge_tick=after_tick)
        self.assertEqual(accepted.cursor.position,9)
        self.assertEqual(accepted.cursor.completed_discharge_sessions,
            (CAPACITY_TICK.attempt.session_id,after_tick.attempt.session_id))
        with self.assertRaises(ValueError):
            replace(accepted.cursor,completed_discharge_sessions=(
                after_tick.attempt.session_id,after_tick.attempt.session_id))

    def test_treatment_selection_is_not_completion(self):
        p=program(DischargeProgram.CAPACITY)
        workflow=SequencePlan(p.battery_id,"synthetic:treatment-boundary",
            (SequenceStep(SequenceStepKind.INITIAL_DIAGNOSTICS,"diagnosis"),
             SequenceStep(SequenceStepKind.TREATMENT_REVIEW,"chosen-method"),
             SequenceStep(SequenceStepKind.TREATMENT_COMPLETION,"finished-method"),
             SequenceStep(SequenceStepKind.CHARGE_REVIEW,"final-charge")),1)
        diagnosed=complete_reviewed_step(SequenceCursor(workflow),
            step_reference="diagnosis",independent_rd_off=None,
            independent_bw_off=None,physical_load_off=None,
            exposure_bounded_until_off=None,independent_review_accepted=True,
            diagnostics_accepted=True,
            diagnostic_decision_reference="synthetic:diagnostic-evidence")
        self.assertEqual(diagnosed.cursor.position,1)
        common=dict(step_reference="chosen-method",independent_rd_off=None,
                    independent_bw_off=None,physical_load_off=None,
                    exposure_bounded_until_off=None,independent_review_accepted=True,
                    treatment_reviewed=True,
                    treatment_diagnosis_reference="synthetic:diagnostic-evidence")
        selected=complete_reviewed_step(diagnosed.cursor,**common)
        self.assertEqual(selected.cursor.position,2)
        self.assertFalse(selected.may_actuate)
        # Choice is read-only. Actual completion additionally needs RD OFF.
        completion=dict(step_reference="finished-method",independent_rd_off=True,
                        independent_bw_off=None,physical_load_off=None,
                        exposure_bounded_until_off=None,independent_review_accepted=True)
        no_off=complete_reviewed_step(selected.cursor,**(
            completion | dict(independent_rd_off=None,treatment_completed=True,
                              treatment_completion_reference="synthetic:completed-dose")))
        self.assertEqual(no_off.status,SequenceStatus.AWAIT_PHYSICAL_OFF)
        for changed in (
            {},dict(treatment_completed=False),
            dict(treatment_completed=True),
            dict(treatment_completed=True,
                 treatment_completion_reference="finished-method"),
        ):
            with self.subTest(changed=changed):
                rejected=complete_reviewed_step(selected.cursor,
                                                 **(completion | changed))
                self.assertEqual(rejected.status,SequenceStatus.STOP_AND_REVIEW)
                self.assertEqual(rejected.reason,
                                 "treatment_independent_completion_unproven")
        accepted=complete_reviewed_step(selected.cursor,**(
            completion | dict(treatment_completed=True,
                              treatment_completion_reference="synthetic:completed-dose")))
        self.assertEqual(accepted.cursor.position,3)
        self.assertFalse(accepted.may_actuate)

    def test_unknown_soc_residual_diagnostic_is_optional_and_not_qout(self):
        p=program(DischargeProgram.RESIDUAL_CHARGE)
        residual=SequencePlan(p.battery_id,"synthetic:remaining-charge-only",
            (SequenceStep(SequenceStepKind.INITIAL_DIAGNOSTICS,"diagnosis"),
             SequenceStep(SequenceStepKind.DISCHARGE,"residual-available-charge",p),
             SequenceStep(SequenceStepKind.SERVICE_DISPOSITION,"retirement-review")),1)
        def take(cursor,**params):
            return complete_reviewed_step(cursor,
                step_reference=cursor.plan.steps[cursor.position].reference,
                independent_rd_off=True,independent_bw_off=True,
                physical_load_off=True,exposure_bounded_until_off=True,
                independent_review_accepted=True,**params)
        diag=take(SequenceCursor(residual),diagnostics_accepted=True,
                  diagnostic_decision_reference="synthetic:residual-diagnostic")
        residual_tick=advance(begin(p),sample(0,12.6,3),
                              sample(10,12.,3),sample(20,10.8,3))
        measured=take(diag.cursor,discharge_tick=residual_tick,
                      discharge_result=Result.PARTIAL,
                      discharge_decision=residual_tick.decision)
        self.assertEqual(measured.status,SequenceStatus.NEXT_STEP_REVIEW)
        self.assertEqual(measured.next_reference,"retirement-review")
        rejected=take(measured.cursor,service_retired=False)
        self.assertEqual(rejected.status,SequenceStatus.STOP_AND_REVIEW)
        finish=take(measured.cursor,service_retired=True)
        self.assertEqual(finish.status,SequenceStatus.FINISHED)
        self.assertFalse(finish.may_actuate)

    def test_diagnosis_before_bw_attachment_and_charge_off_boundaries(self):
        p=program(DischargeProgram.CAPACITY)
        workflow=SequencePlan(p.battery_id,"synthetic:diagnostic-first",
            (SequenceStep(SequenceStepKind.INITIAL_DIAGNOSTICS,"diagnosis"),
             SequenceStep(SequenceStepKind.CHARGE_REVIEW,"charge"),
             SequenceStep(SequenceStepKind.REST_REVIEW,"rest"),
             SequenceStep(SequenceStepKind.DISCHARGE,"capacity",p),
             SequenceStep(SequenceStepKind.CHARGE_REVIEW,"final-charge")),1)
        def reviewed(cursor,**extra):
            return complete_reviewed_step(
                cursor,step_reference=cursor.plan.steps[cursor.position].reference,
                independent_rd_off=extra.pop("independent_rd_off",None),
                independent_bw_off=None,physical_load_off=None,
                exposure_bounded_until_off=None,independent_review_accepted=True,
                **extra)
        # Read-only diagnosis must not require BW600 or an invented FX witness.
        diagnosed=reviewed(SequenceCursor(workflow),diagnostics_accepted=True,
                           diagnostic_decision_reference="synthetic:diagnostic")
        self.assertEqual(diagnosed.cursor.position,1)
        self.assertFalse(diagnosed.may_actuate)
        # A purported charge completion, unlike diagnosis, still requires RD OFF.
        denied=reviewed(diagnosed.cursor,charge_method_completed=True)
        self.assertEqual(denied.status,SequenceStatus.AWAIT_PHYSICAL_OFF)
        without_model_review=reviewed(
            diagnosed.cursor,independent_rd_off=True,charge_method_completed=True)
        self.assertEqual(without_model_review.status,SequenceStatus.STOP_AND_REVIEW)
        self.assertEqual(without_model_review.reason,
                         "capacity_requires_independently_reviewed_full_model_charge")
        charged=reviewed(diagnosed.cursor,independent_rd_off=True,
                         charge_method_completed=True,
                         full_charge_preparation=ReviewedFullChargePreparation(
                            battery_id=p.battery_id,
                            model_profile_reference="synthetic:model",
                            charge_session_reference="synthetic:session",
                            physical_off_reference="execution-port-off:synthetic",
                            independent_review_reference="synthetic:review",
                            completed_at_s=1000.,
                            model_profile_applicability_reviewed=True,
                            model_charge_endpoint_reviewed=True,
                            physical_off_independently_reviewed=True))
        self.assertEqual(charged.cursor.position,2)
        resting=reviewed(charged.cursor,independent_rd_off=True,
                         rest_comparable=True,
                         postcharge_rest_review=synthetic_rest(
                             charged.cursor.pending_capacity_charge))
        self.assertEqual(resting.cursor.position,3)
        # No BW600/FX proof may promote a load to completed CAPACITY.
        unproven=reviewed(resting.cursor,independent_rd_off=True,
                          discharge_result=Result.FULL,
                          discharge_decision=CAPACITY_END,
                          discharge_tick=CAPACITY_TICK)
        self.assertEqual(unproven.status,SequenceStatus.AWAIT_PHYSICAL_OFF)

    def test_capacity_rest_must_match_exact_preceding_charge_and_chronology(self):
        p=program(DischargeProgram.CAPACITY)
        workflow=SequencePlan(p.battery_id,"synthetic:rest-binding",
            (SequenceStep(SequenceStepKind.INITIAL_DIAGNOSTICS,"diagnosis"),
             SequenceStep(SequenceStepKind.CHARGE_REVIEW,"charge"),
             SequenceStep(SequenceStepKind.REST_REVIEW,"rest"),
             SequenceStep(SequenceStepKind.DISCHARGE,"capacity",p),
             SequenceStep(SequenceStepKind.CHARGE_REVIEW,"final")),1)
        def advance_cursor(cursor, **kwargs):
            return complete_reviewed_step(
                cursor,step_reference=cursor.plan.steps[cursor.position].reference,
                independent_rd_off=True, independent_bw_off=None,
                physical_load_off=None, exposure_bounded_until_off=None,
                independent_review_accepted=True, **kwargs)
        diagnosed=advance_cursor(SequenceCursor(workflow),
            diagnostics_accepted=True,
            diagnostic_decision_reference="synthetic:diagnostic").cursor
        charge=ReviewedFullChargePreparation(
            battery_id=p.battery_id,
            model_profile_reference="synthetic:model",
            charge_session_reference="synthetic:charge",
            physical_off_reference="execution-port-off:synthetic:charge",
            independent_review_reference="synthetic:charge-review",
            completed_at_s=1000.,
            model_profile_applicability_reviewed=True,
            model_charge_endpoint_reviewed=True,
            physical_off_independently_reviewed=True)
        charged=advance_cursor(diagnosed,charge_method_completed=True,
                               full_charge_preparation=charge).cursor
        self.assertEqual(charged.position,2)
        accepted_rest=synthetic_rest(charge)
        for candidate in (
            None,
            replace(accepted_rest,charge_session_reference="synthetic:other"),
            replace(accepted_rest,started_at_s=999.),
            replace(accepted_rest,completed_at_s=1000.),
            replace(accepted_rest,rest_method_qualified=False),
            replace(accepted_rest,comparable_starting_conditions_reviewed=False),
            replace(accepted_rest,physical_output_off_throughout_reviewed=False),
            replace(accepted_rest,rest_observation_reference=charge.physical_off_reference),
        ):
            with self.subTest(candidate=candidate):
                result=advance_cursor(charged,rest_comparable=True,
                    postcharge_rest_review=candidate)
                self.assertEqual(result.status,SequenceStatus.STOP_AND_REVIEW)
                self.assertEqual(result.reason,
                                 "capacity_requires_matched_independent_rest_review")
        finished=advance_cursor(charged,rest_comparable=True,
                               postcharge_rest_review=accepted_rest)
        self.assertEqual(finished.cursor.position,3)
        # Prepared-charge and REST identity must survive into CAPACITY.
        self.assertEqual(finished.cursor.pending_capacity_charge,charge)
        self.assertEqual(finished.cursor.pending_capacity_rest,accepted_rest)
        self.assertFalse(finished.may_actuate)

    def test_capacity_plan_denies_unknown_soc_and_missing_post_discharge_charge(self):
        p=program(DischargeProgram.CAPACITY)
        with self.assertRaisesRegex(ValueError,"begin_with_independent_diagnosis"):
            SequencePlan(p.battery_id,"unprepared",
                (SequenceStep(SequenceStepKind.DISCHARGE,"first",p),
                 SequenceStep(SequenceStepKind.SERVICE_DISPOSITION,"disposition")),1)
        with self.assertRaisesRegex(ValueError,"requires_charge_and_rest"):
            SequencePlan(p.battery_id,"diagnosed-but-unknown-soc",
                (SequenceStep(SequenceStepKind.INITIAL_DIAGNOSTICS,"diagnosis"),
                 SequenceStep(SequenceStepKind.DISCHARGE,"first",p),
                 SequenceStep(SequenceStepKind.SERVICE_DISPOSITION,"disposition")),1)
        with self.assertRaisesRegex(ValueError,"final_charge_or_retirement"):
            SequencePlan(p.battery_id,"prepared-but-empty",
                (SequenceStep(SequenceStepKind.INITIAL_DIAGNOSTICS,"diagnosis"),
                 SequenceStep(SequenceStepKind.CHARGE_REVIEW,"charge"),
                 SequenceStep(SequenceStepKind.REST_REVIEW,"rest"),
                 SequenceStep(SequenceStepKind.DISCHARGE,"first",p),
                 SequenceStep(SequenceStepKind.REST_REVIEW,"final-rest")),1)
        # Capacity baseline is diagnostic optional: no discharge at all is
        # valid when initial diagnostic decision stops unnecessary testing.
        decision_only=SequencePlan(p.battery_id,"diagnose-and-monitor",
            (SequenceStep(SequenceStepKind.INITIAL_DIAGNOSTICS,"diagnosis"),),1)
        declined=complete_reviewed_step(SequenceCursor(decision_only),
            step_reference="diagnosis",independent_rd_off=True,
            independent_bw_off=True,physical_load_off=True,
            exposure_bounded_until_off=True,independent_review_accepted=True,
            diagnostics_accepted=False)
        self.assertEqual(declined.status,SequenceStatus.STOP_AND_REVIEW)
        self.assertEqual(declined.cursor.position,0)

    def test_missing_dual_off_or_unknown_containment_latches_no_next_step(self):
        for changed in (
            dict(independent_rd_off=False), dict(independent_bw_off=None),
            dict(physical_load_off=False),
            dict(exposure_bounded_until_off=None),
            dict(independent_review_accepted=None),
        ):
            with self.subTest(changed=changed):
                first=complete(prepared(),
                               discharge_result=Result.FULL,
                               discharge_decision=CAPACITY_END,**changed)
                self.assertTrue(first.cursor.halted)
                self.assertIsNone(first.next_reference)
                self.assertIn(first.status,
                    {SequenceStatus.AWAIT_PHYSICAL_OFF,
                     SequenceStatus.STOP_AND_REVIEW})
                retry=complete(first.cursor,discharge_result=Result.FULL,
                               discharge_decision=CAPACITY_END)
                self.assertEqual(retry.cursor,first.cursor)
                self.assertEqual(retry.status,SequenceStatus.STOP_AND_REVIEW)

    def test_only_exact_final_program_completion_can_advance(self):
        invalid=(
            (None,None),
            (Result.CANDIDATE,CAPACITY_END),
            (Result.PARTIAL,Decision(Reason.SAFETY,Result.PARTIAL,True)),
            (Result.PARTIAL,Decision(Reason.LIMIT,Result.PARTIAL,True)),
            (Result.PARTIAL,Decision(Reason.EARLY,Result.PARTIAL,True)),
            (Result.PARTIAL,Decision(Reason.CANCEL,Result.PARTIAL,True)),
            (Result.INVALID,Decision(Reason.INVALID,Result.INVALID,True)),
            (Result.FULL,Decision(Reason.CONTINUE,Result.CANDIDATE,False)),
            (Result.FULL,Decision(Reason.LIMIT,Result.CANDIDATE,True)),
        )
        for result,decision in invalid:
            with self.subTest(result=result,decision=decision):
                stopped=complete(prepared(),
                                 discharge_result=result,discharge_decision=decision)
                self.assertEqual(stopped.status,SequenceStatus.STOP_AND_REVIEW)
                self.assertEqual(stopped.cursor.position,3)

    def test_charge_requires_external_completion_and_rest_requires_comparability(self):
        first=complete(prepared(),discharge_result=Result.FULL,
                       discharge_decision=CAPACITY_END)
        for claim in (None,False):
            with self.subTest(claim=claim):
                denied=complete(first.cursor,charge_method_completed=claim)
                self.assertEqual(denied.status,SequenceStatus.STOP_AND_REVIEW)
        charge=complete(first.cursor,charge_method_completed=True)
        for claim in (None,False):
            with self.subTest(claim=claim):
                denied=complete(charge.cursor,rest_comparable=claim)
                self.assertEqual(denied.status,SequenceStatus.STOP_AND_REVIEW)

    def test_wrong_step_or_cursor_replay_never_advances(self):
        cursor=prepared()
        denied=complete(cursor,discharge_result=Result.FULL,
                        discharge_decision=CAPACITY_END,
                        step_reference="another-step")
        self.assertEqual(denied.status,SequenceStatus.STOP_AND_REVIEW)
        self.assertEqual(denied.cursor.position,3)
        with self.assertRaises(ValueError):
            SequenceCursor(plan(),1,())
        with self.assertRaises(ValueError):
            SequenceCursor(plan(),2,("load-capacity",))
        with self.assertRaises(ValueError):
            SequenceCursor(plan(),-1)

    def test_plan_rejects_unreviewed_loads_and_adjacent_discharge(self):
        original=plan()
        for changed in (
            dict(max_discharge_attempts=1),
            dict(steps=(original.steps[0],original.steps[3],original.steps[-1])),
            dict(steps=(*original.steps[:-1],)),
            dict(steps=(SequenceStep(SequenceStepKind.DISCHARGE,"foreign",
                        replace(program(),battery_id="wrong")),original.steps[-1])),
            dict(steps=(original.steps[0],original.steps[0],original.steps[-1])),
        ):
            with self.subTest(changed=str(changed)[:80]),self.assertRaises(ValueError):
                replace(original,**changed)
        with self.assertRaises(ValueError):
            SequenceStep(SequenceStepKind.CHARGE_REVIEW,"bad",program())
        with self.assertRaises(ValueError):
            SequenceStep(SequenceStepKind.DISCHARGE,"bad")


if __name__ == "__main__":
    unittest.main()
