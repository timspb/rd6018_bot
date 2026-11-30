"""Synthetic D12.10 adaptive sequence: one policy + one ledger; no device.

All durations/voltages and rest qualifications are fake model inputs and
never copied into physical presets.
"""
from dataclasses import replace
import unittest

from runtime.charge.strategy.adaptive_desulf_sequence import (
    AdaptiveDisposition,choose_adaptive_desulf_operation,
)
from runtime.charge.strategy.desulfation import DesulfationTarget
from runtime.charge.strategy.recovery_method_policy import ReviewedAlternative
from runtime.charge.strategy.recovery_budget_ledger import (
    BudgetIdentity,BudgetLedger,BudgetPlan,ScopeLimits,PhaseLimits,
    ElapsedBounds,ExposureReservation,OffSettlement,reserve_exposure,
    settle_exposure,
)
from runtime.charge.evidence.service_assessment import FunctionalResult,FunctionalAssessment
from tests.test_d08_desulfation_research import ResearchDesulfationTests


class AdaptiveDesulfSequenceTests(unittest.TestCase):
    def setUp(self):
        fixture=ResearchDesulfationTests();fixture.setUp()
        self.domain=fixture.domain
        self.exposure=fixture.exposure
        self.context=fixture.context
        limits=ScopeLimits(self.domain,300.,3)
        plan=BudgetPlan(BudgetIdentity("synthetic-session","synthetic-battery",
            1,"step:synthetic:1","synthetic-digest"),
            ScopeLimits(replace(self.domain,max_active_s=300.,max_ah=.3,max_wh=4.),600.,5),
            (PhaseLimits("desulf",limits),))
        self.ledger=BudgetLedger(plan,ElapsedBounds("fake-process",0.,0.,
            "SYNTHETIC-only time origin"),"SYNTHETIC-only OFF")
        self.lower=ReviewedAlternative("lower-i",DesulfationTarget(14.5,.8),
                                       "SYNTHETIC reviewed current reduction")
        self.rest=ReviewedAlternative("rest-off",None,
                                      "SYNTHETIC independent rest question")
        self.next=ReviewedAlternative("next-u",DesulfationTarget(14.,.7),
                                      "SYNTHETIC alternative lower U/I")

    def choose(self,**changes):
        data=dict(context=self.context,ledger=self.ledger,
                  independent_rest_comparable=False)
        data.update(changes)
        return choose_adaptive_desulf_operation(self.domain,self.exposure,**data)

    def settled(self,operation_id="lower-i"):
        reservation=ExposureReservation(operation_id,"desulf",
            ElapsedBounds("fake-process",1.,1.,"SYNTHETIC reservation"),
            10.,15.,2.,"SYNTHETIC virtual physical containment")
        ledger=reserve_exposure(self.ledger,reservation)
        return settle_exposure(ledger,OffSettlement(operation_id,
            ElapsedBounds("fake-process",5.,5.,"SYNTHETIC OFF stamp"),
            True,"SYNTHETIC confirmed OFF",receipt_key="fake-off-R18",
            request_started_elapsed_s=2.))

    def test_selects_reviewed_lower_current_p09_only_in_cc(self):
        context=replace(self.context,cc_working_boundary=True,
                        alternatives=(self.lower,self.rest))
        proposed=self.choose(context=context)
        self.assertEqual(proposed.disposition,AdaptiveDisposition.CANDIDATE)
        self.assertEqual(proposed.rule,"P09")
        self.assertEqual(proposed.alternative_id,"lower-i")
        self.assertEqual(proposed.target_current_a,.8)
        self.assertFalse(proposed.metadata()["may_actuate"])
        self.assertEqual(self.choose(context=replace(context,comparable_window=False)).disposition,
                         AdaptiveDisposition.OBSERVE)

    def test_diagnostic_off_and_second_operation_require_independent_rest(self):
        ctx=replace(self.context,alternatives=(self.rest,self.next),
                    independent_reason="SYNTHETIC independent question")
        first=self.choose(context=ctx)
        self.assertEqual((first.disposition,first.rule,first.alternative_id),
                         (AdaptiveDisposition.REST_OFF,"P11","rest-off"))
        previous=self.settled("rest-off")
        without=self.choose(context=ctx,ledger=previous)
        self.assertEqual(without.disposition,AdaptiveDisposition.REASSESS_OFF)
        with_rest=self.choose(context=ctx,ledger=previous,
                              independent_rest_comparable=True)
        self.assertEqual((with_rest.disposition,with_rest.alternative_id,with_rest.rule),
                         (AdaptiveDisposition.CANDIDATE,"next-u","P11"))
        self.assertFalse(with_rest.metadata()["may_actuate"])

    def test_no_repeat_on_replay_and_second_program_done(self):
        ctx=replace(self.context,cc_working_boundary=True,
                    alternatives=(self.lower,))
        previous=self.settled()
        result=self.choose(context=ctx,ledger=previous,
                           independent_rest_comparable=True)
        self.assertEqual((result.disposition,result.rule),
                         (AdaptiveDisposition.STOP,"P12"))
        self.assertEqual(self.choose(context=replace(ctx,phase_complete=True)).disposition,
                         AdaptiveDisposition.REASSESS_OFF)
        adequate=replace(ctx,result=FunctionalResult(
            FunctionalAssessment.ADEQUATE,function_reference="SYNTHETIC load"))
        self.assertEqual(self.choose(context=adequate).disposition,
                         AdaptiveDisposition.FINISHED)

    def test_pending_budget_and_invalid_signal_never_select_positive(self):
        ctx=replace(self.context,cc_working_boundary=True,
                    alternatives=(self.lower,))
        reservation=ExposureReservation("lower-i","desulf",
            ElapsedBounds("fake-process",1.,1.,"SYNTHETIC reservation"),
            10.,15.,2.,"SYNTHETIC containment")
        active=reserve_exposure(self.ledger,reservation)
        self.assertEqual(self.choose(context=ctx,ledger=active).disposition,
                         AdaptiveDisposition.STOP)
        self.assertEqual(self.choose(context=ctx,ledger=self.ledger,
            ).disposition,AdaptiveDisposition.CANDIDATE)
        self.assertEqual(self.choose(context=replace(ctx,operation_reviewed=False)).rule,
                         "P05")
        self.assertEqual(choose_adaptive_desulf_operation(
            self.domain,replace(self.exposure,safe=False),context=ctx,
            ledger=self.ledger).rule,"P01")

    def test_function_adequate_or_phase_complete_without_further_alternatives(self):
        adequate=replace(self.context,alternatives=(),result=FunctionalResult(
            FunctionalAssessment.ADEQUATE,function_reference="SYNTHETIC matched load"))
        finished=self.choose(context=adequate)
        self.assertEqual((finished.disposition,finished.rule),
                         (AdaptiveDisposition.FINISHED,"P04"))
        completed=self.choose(context=replace(self.context,alternatives=(),
                                              phase_complete=True))
        self.assertEqual((completed.disposition,completed.rule),
                         (AdaptiveDisposition.REASSESS_OFF,"P06"))

    def test_reviewed_alternative_missing_or_doubled_does_not_select(self):
        for alternatives in ((),(self.lower,self.lower)):
            with self.subTest(alternatives=alternatives):
                result=self.choose(context=replace(self.context,
                    alternatives=alternatives))
                self.assertEqual(result.disposition,AdaptiveDisposition.STOP)
                self.assertEqual(result.rule,"P05")


if __name__=="__main__":
    unittest.main()
