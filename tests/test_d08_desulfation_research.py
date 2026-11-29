"""D08 REQ04 pure research inputs; all numerical examples are synthetic."""
from dataclasses import replace
from runtime.charge.strategy.recovery_budget import RecoveryScopeBudget, RecoveryBudgetPair
from runtime.charge.strategy.recovery_method_policy import RecoveryMethodContext, ReviewedAlternative
from runtime.charge.evidence.service_assessment import FunctionalResult, FunctionalAssessment, UsefulEffect
import unittest
from runtime.charge.strategy.desulfation import (
    DesulfationAction, DesulfationTarget, DesulfationResearchDomain,
    DesulfationExposure, evaluate_research_desulfation, decide_desulfation,
    ResearchBudgetWindow, assess_research_budget,
)
from runtime.charge.runtime.recovery_scaffold import apply_desulfation_authority_tick
from tests import test_d123_p3_desulfation_completion_effect as completion_tests
from unittest.mock import patch


class ResearchDesulfationTests(unittest.TestCase):
    def setUp(self):
        self.domain = DesulfationResearchDomain("synthetic review", 15., 2., 120., .1, 1.5)
        self.exposure = DesulfationExposure(30., .01, .14, 14.1, .8,
                                            DesulfationTarget(14.5, 1.), "CC", True, True,
                                            "supported")
        self.budget = ResearchBudgetWindow(30.,10.,15.,2.)
        phase=RecoveryScopeBudget(self.domain,300.,40.,20.,3,1,0,self.budget)
        whole=replace(phase,domain=replace(self.domain,max_active_s=300.,max_ah=.3,max_wh=4.),
                      max_wall_s=600.,elapsed_wall_upper_s=60.,max_attempts=5)
        self.context=RecoveryMethodContext(RecoveryBudgetPair(phase,whole),FunctionalResult(),
                                           True,False,True,False,False)

    def evaluate(self, *, exposure=None, context=None, **kwargs):
        return evaluate_research_desulfation(self.domain,exposure or self.exposure,
                    context=self.context if context is None else context,**kwargs)

    def with_window(self, window):
        return replace(self.context,budgets=replace(self.context.budgets,
                       phase=replace(self.context.budgets.phase,exposure=window)))


    def test_reviewed_alternatives_and_unknown_effect(self):
        for mode in ("CC","CV"):
            exposure=replace(self.exposure,mode=mode,response="unknown")
            result=self.evaluate(exposure=exposure)
            self.assertEqual(result.decision.action,DesulfationAction.CONTINUE)
            self.assertIsNone(result.target)
            self.assertEqual(result.rule,"P08" if mode=="CC" else "P10")
            for target in (DesulfationTarget(14.,.8),DesulfationTarget(14.6,1.1)):
                context=replace(self.context,alternatives=(ReviewedAlternative("candidate",target,"method reference"),),
                                selected_alternative_id="candidate",independent_reason="independent evidence")
                r=self.evaluate(exposure=exposure,context=context)
                self.assertEqual(r.rule,"P11")
                self.assertEqual(r.target,target)
                # Without independent reason, neither a current decrease nor
                # the fact that an alternative exists justifies a change.
                r=self.evaluate(exposure=exposure,context=replace(context,independent_reason=""))
                self.assertIsNone(r.target)
        target=DesulfationTarget(14.5,.8)
        ctx=replace(self.context,cc_working_boundary=True,
                    alternatives=(ReviewedAlternative("cc",target,"pre-reviewed lower I"),),
                    selected_alternative_id="cc")
        self.assertEqual(self.evaluate(context=ctx).rule,"P09")
        self.assertEqual(self.evaluate(context=ctx).target,target)
        self.assertEqual(self.evaluate(proposed_target=target,proposal_evidence="arbitrary").rule,"P05")
        self.assertEqual(evaluate_research_desulfation(self.domain,self.exposure,
                         budget_window=self.budget).rule,"P02")

    def test_priority_p01_p12(self):
        adequate=FunctionalResult(FunctionalAssessment.ADEQUATE,function_reference="load observation")
        no_effect=FunctionalResult(effect=UsefulEffect.INSUFFICIENT,effect_reference="comparable function")
        base=self.context
        for changes,rule in (
            (dict(result=adequate),"P04"),
            (dict(operation_reviewed=False),"P05"),
            (dict(phase_complete=True),"P06"),
            (dict(result=no_effect),"P07"),
            (dict(comparable_window=False),"P08"),
            (dict(transition_active=True),"P08"),
            (dict(assessment_complete=True),"P12"),
        ):
            with self.subTest(rule=rule,changes=changes):
                self.assertEqual(self.evaluate(context=replace(base,**changes)).rule,rule)
        r=self.evaluate(context=replace(base,result=adequate))
        self.assertEqual(r.decision.action,DesulfationAction.COMPLETE_PROGRAM)
        r=self.evaluate(context=replace(base,phase_complete=True))
        self.assertEqual(r.decision.action,DesulfationAction.REASSESS_OFF)
        r=self.evaluate(context=replace(base,alternatives=(ReviewedAlternative("rest",None,"reviewed rest"),),
                            selected_alternative_id="rest",independent_reason="separate reason"))
        self.assertEqual(r.rule,"P11")
        self.assertEqual(r.decision.action,DesulfationAction.PAUSE_OFF)
        for exposure,rule in ((replace(self.exposure,safe=False,valid=False),"P01"),
                              (replace(self.exposure,valid=False),"P02")):
            self.assertEqual(self.evaluate(exposure=exposure,context=replace(base,result=adequate)).rule,rule)
        self.assertEqual(self.evaluate(context=replace(base,result=adequate,budgets=replace(
             base.budgets,program=replace(base.budgets.program,max_wall_s=80.)))).rule,"P03")

    def test_independent_phase_and_program_limits(self):
        for side in ("phase","program"):
            scope=getattr(self.context.budgets,side)
            for changes in (dict(max_wall_s=scope.elapsed_wall_upper_s+scope.next_wall_through_off_upper_s),
                            dict(max_attempts=1,reserved_attempts=1,additional_attempts=1)):
                # A phase reservation cannot exceed the program reservation.
                pair=replace(self.context.budgets,**{side:replace(scope,**changes)})
                if side=="phase" and "additional_attempts" in changes:
                    pair=replace(pair,program=replace(pair.program,additional_attempts=1))
                r=self.evaluate(context=replace(self.context,budgets=pair))
                self.assertEqual(r.rule,"P03", (side,changes,r))
        for changes in (dict(elapsed_wall_upper_s=None),dict(reserved_attempts=None)):
            pair=replace(self.context.budgets,program=replace(self.context.budgets.program,**changes))
            self.assertEqual(self.evaluate(context=replace(self.context,budgets=pair)).rule,"P02")

    def test_worst_case_budget_reserves_containment_and_charges_unknown_time(self):
        result=assess_research_budget(self.domain,self.budget)
        self.assertTrue(result.can_continue)
        self.assertEqual(result.charged_upper_s,30.)
        self.assertAlmostEqual(result.charged_upper_ah,60/3600)
        self.assertAlmostEqual(result.charged_upper_wh,900/3600)
        self.assertAlmostEqual(result.remaining_ah,.1-60/3600)
        self.assertAlmostEqual(result.remaining_wh,1.5-.25)
        # The same observed values cannot turn a larger unknown duration
        # into zero charge. At exact prospective exhaustion, refuse.
        for changes in (dict(max_active_s=40.),dict(max_ah=80/3600),dict(max_wh=1200/3600)):
            with self.subTest(changes=changes):
                d=replace(self.domain,**changes)
                r=assess_research_budget(d,self.budget)
                self.assertFalse(r.can_continue)
                self.assertEqual(r.reason,"desulfation_budget_exhausted")
        gap=replace(self.budget,potential_on_upper_s=115.)
        r=assess_research_budget(self.domain,gap)
        self.assertEqual(r.reason,"desulfation_budget_exhausted")

    def test_missing_bounds_restart_and_contradictions_stop(self):
        for window in (None,replace(self.budget,potential_on_upper_s=None),
                       replace(self.budget,next_window_through_off_upper_s=None),
                       replace(self.budget,enforced_current_upper_a=None),
                       replace(self.budget,next_window_through_off_upper_s=0.),
                       replace(self.budget,potential_on_upper_s=float("nan"))):
            with self.subTest(window=window):
                r=self.evaluate(context=self.with_window(window))
                self.assertEqual(r.decision.reason,"desulfation_data_invalid")
                self.assertIsNone(r.target)
        for field,value in (("active_s",31.),("ah",.02),("wh",.26)):
            r=self.evaluate(exposure=replace(self.exposure,**{field:value}))
            self.assertEqual(r.decision.reason,"desulfation_data_invalid")
        for window in (replace(self.budget,enforced_voltage_upper_v=16.),
                       replace(self.budget,enforced_current_upper_a=3.),
                       replace(self.budget,enforced_voltage_upper_v=14.2)):
            r=self.evaluate(context=self.with_window(window))
            self.assertEqual(r.decision.reason,"desulfation_safety_stop")

    def test_invalid_measurement_and_safety(self):
        for changes in (dict(valid=False),dict(mode="unknown"),dict(wh=float("nan")),
                        dict(ah=-1),dict(active_s=True)):
            self.assertEqual(self.evaluate(exposure=replace(self.exposure,**changes)).rule,"P02")
        for changes in (dict(safe=False),dict(actual_voltage_v=15.1),dict(actual_current_a=2.1)):
            self.assertEqual(self.evaluate(exposure=replace(self.exposure,**changes)).rule,"P01")

    def test_domain_requires_explicit_finite_positive_limits(self):
        for changes in (dict(evidence_reference=""),dict(max_ah=0),dict(max_wh=float("inf")),
                        dict(max_active_s=True)):
            with self.assertRaises(ValueError):
                replace(self.domain,**changes)

    def test_existing_duration_invalid_never_completes_or_continues(self):
        for elapsed,duration in ((float("nan"),1.),(-1.,1.),(10.,float("inf")),(10.,-1.)):
            self.assertEqual(decide_desulfation(active_elapsed_s=elapsed,duration_hours=duration).action,
                             DesulfationAction.STOP_AND_DIAGNOSE)

    def test_existing_owner_logs_actual_pinned_duration(self):
        host = completion_tests.DesulfationCompletionEffectTests()._host("EFB")
        actions = {}
        with patch("runtime.charge.programs.native_recipe_session.native_target_parameters",
                   side_effect=lambda host,stage: {"duration_hours":1.} if stage=="DESULFATION" else {}):
            result = apply_desulfation_authority_tick(host,timestamp_s=5400.,voltage=15.,
                       current=.8,temp=25.,ah=3.,actions=actions)
        self.assertEqual(result.action.value,"complete_to_safe_wait")
        self.assertEqual(actions["log_event_end"]["trigger"],"bounded intermediate recovery 1h complete")
        self.assertTrue(actions["turn_off"])
        self.assertNotIn("turn_on",actions)

    def test_existing_owner_invalid_clock_requests_off_not_resume(self):
        host = completion_tests.DesulfationCompletionEffectTests()._host("EFB")
        actions = {}
        with patch.object(host, "_save_session"):
            result = apply_desulfation_authority_tick(host,timestamp_s=1700.,voltage=15.,
                       current=.8,temp=25.,ah=3.,actions=actions)
        self.assertEqual(result.action.value,"stop_and_diagnose")
        self.assertEqual(result.reason,"desulfation_data_invalid")
        self.assertTrue(actions["turn_off"])
        self.assertNotIn("turn_on",actions)
        self.assertIsNone(host._recovery_safe_wait)
