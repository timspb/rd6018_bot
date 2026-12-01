"""D13 reviewed cycle/custom composition; never an actuator or scheduler."""
from dataclasses import replace
import unittest

from runtime.discharge.program import DischargeProgram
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
        (SequenceStep(SequenceStepKind.DISCHARGE, "load-capacity", first),
         SequenceStep(SequenceStepKind.CHARGE_REVIEW, "external-charge"),
         SequenceStep(SequenceStepKind.REST_REVIEW, "isolated-rest"),
         SequenceStep(SequenceStepKind.DISCHARGE, "partial-check", second),
         SequenceStep(SequenceStepKind.REST_REVIEW, "final-rest")),
        max_discharge_attempts=2)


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
        cursor=SequenceCursor(plan())
        status=inspect_sequence(cursor)
        self.assertEqual(status.status,SequenceStatus.NEXT_STEP_REVIEW)
        self.assertFalse(status.may_actuate)
        first=complete(cursor,discharge_result=Result.FULL,
                       discharge_decision=CAPACITY_END)
        self.assertEqual(first.cursor.position,1)
        self.assertEqual(first.next_reference,"external-charge")
        self.assertFalse(first.metadata()["may_actuate"])
        charge=complete(first.cursor,charge_method_completed=True)
        self.assertEqual(charge.next_reference,"isolated-rest")
        rest=complete(charge.cursor,rest_comparable=True)
        self.assertEqual(rest.next_reference,"partial-check")
        second=complete(rest.cursor,discharge_result=Result.PARTIAL,
                        discharge_decision=PARTIAL_END)
        self.assertEqual(second.next_reference,"final-rest")
        final=complete(second.cursor,rest_comparable=True)
        self.assertEqual(final.status,SequenceStatus.FINISHED)
        self.assertEqual(final.cursor.position,5)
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
                decision=complete(SequenceCursor(plan()),
                    discharge_result=Result.FULL,
                    discharge_decision=CAPACITY_END,
                    discharge_tick=candidate)
                self.assertEqual(decision.status,SequenceStatus.STOP_AND_REVIEW)
                self.assertEqual(decision.reason,
                    "discharge_exact_program_terminal_monitor_missing")
                self.assertTrue(decision.cursor.halted)
                self.assertEqual(decision.cursor.position,0)

    def test_same_discharge_session_cannot_claim_before_and_after(self):
        p=program(DischargeProgram.CAPACITY)
        plan_two=SequencePlan(p.battery_id,"synthetic:paired-reviewed",
            (SequenceStep(SequenceStepKind.DISCHARGE,"before",p),
             SequenceStep(SequenceStepKind.REST_REVIEW,"independent-rest"),
             SequenceStep(SequenceStepKind.DISCHARGE,"after",p),
             SequenceStep(SequenceStepKind.REST_REVIEW,"final-rest")),2)
        cursor=SequenceCursor(plan_two)
        first=complete_reviewed_step(cursor,
            step_reference="before",independent_rd_off=True,
            independent_bw_off=True,physical_load_off=True,
            exposure_bounded_until_off=True,independent_review_accepted=True,
            discharge_result=Result.FULL,discharge_decision=CAPACITY_END,
            discharge_tick=CAPACITY_TICK)
        self.assertEqual(first.cursor.completed_discharge_sessions,
                         (CAPACITY_TICK.attempt.session_id,))
        rest=complete_reviewed_step(first.cursor,
            step_reference="independent-rest",independent_rd_off=True,
            independent_bw_off=True,physical_load_off=True,
            exposure_bounded_until_off=True,independent_review_accepted=True,
            rest_comparable=True)
        self.assertEqual(rest.cursor.position,2)
        reused=complete_reviewed_step(rest.cursor,
            step_reference="after",independent_rd_off=True,
            independent_bw_off=True,physical_load_off=True,
            exposure_bounded_until_off=True,independent_review_accepted=True,
            discharge_result=Result.FULL,discharge_decision=CAPACITY_END,
            discharge_tick=CAPACITY_TICK)
        self.assertEqual(reused.status,SequenceStatus.STOP_AND_REVIEW)
        self.assertEqual(reused.reason,
                         "discharge_exact_program_terminal_monitor_missing")
        self.assertTrue(reused.cursor.halted)
        after_tick=replace(CAPACITY_TICK,attempt=replace(
            CAPACITY_TICK.attempt,session_id="offline:independent-after"))
        accepted=complete_reviewed_step(rest.cursor,
            step_reference="after",independent_rd_off=True,
            independent_bw_off=True,physical_load_off=True,
            exposure_bounded_until_off=True,independent_review_accepted=True,
            discharge_result=Result.FULL,discharge_decision=CAPACITY_END,
            discharge_tick=after_tick)
        self.assertEqual(accepted.cursor.position,3)
        self.assertEqual(accepted.cursor.completed_discharge_sessions,
            (CAPACITY_TICK.attempt.session_id,after_tick.attempt.session_id))
        with self.assertRaises(ValueError):
            replace(accepted.cursor,completed_discharge_sessions=(
                after_tick.attempt.session_id,after_tick.attempt.session_id))

    def test_missing_dual_off_or_unknown_containment_latches_no_next_step(self):
        for changed in (
            dict(independent_rd_off=False), dict(independent_bw_off=None),
            dict(physical_load_off=False),
            dict(exposure_bounded_until_off=None),
            dict(independent_review_accepted=None),
        ):
            with self.subTest(changed=changed):
                first=complete(SequenceCursor(plan()),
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
                stopped=complete(SequenceCursor(plan()),
                                 discharge_result=result,discharge_decision=decision)
                self.assertEqual(stopped.status,SequenceStatus.STOP_AND_REVIEW)
                self.assertEqual(stopped.cursor.position,0)

    def test_charge_requires_external_completion_and_rest_requires_comparability(self):
        first=complete(SequenceCursor(plan()),discharge_result=Result.FULL,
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
        cursor=SequenceCursor(plan())
        denied=complete(cursor,discharge_result=Result.FULL,
                        discharge_decision=CAPACITY_END,
                        step_reference="another-step")
        self.assertEqual(denied.status,SequenceStatus.STOP_AND_REVIEW)
        self.assertEqual(denied.cursor.position,0)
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
