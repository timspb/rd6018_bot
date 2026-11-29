"""D08 REQ04 pure research inputs; all numerical examples are synthetic."""
from dataclasses import replace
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

    def test_no_implicit_domain_or_increase(self):
        for mode in ("CC", "CV"):
            x = replace(self.exposure, mode=mode)
            self.assertEqual(evaluate_research_desulfation(self.domain,x,budget_window=self.budget).decision.action,
                             DesulfationAction.CONTINUE)
            down = DesulfationTarget(14., .8)
            self.assertEqual(evaluate_research_desulfation(self.domain,x,
                  proposed_target=down,proposal_evidence="synthetic reviewed decision",budget_window=self.budget).target,down)
            for target in (DesulfationTarget(14.6,1.),DesulfationTarget(14.5,1.1)):
                result = evaluate_research_desulfation(self.domain,x,proposed_target=target,
                                                      proposal_evidence="synthetic",budget_window=self.budget)
                self.assertEqual(result.decision.action,DesulfationAction.STOP_AND_DIAGNOSE)
                self.assertIsNone(result.target)
            self.assertIsNone(evaluate_research_desulfation(self.domain,x,proposed_target=down,budget_window=self.budget).target)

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
        r=evaluate_research_desulfation(self.domain,self.exposure,budget_window=gap)
        self.assertEqual(r.decision.reason,"desulfation_budget_exhausted")
        self.assertIsNone(r.target)

    def test_missing_bounds_restart_and_contradictions_stop(self):
        for window in (None,replace(self.budget,potential_on_upper_s=None),
                       replace(self.budget,next_window_through_off_upper_s=None),
                       replace(self.budget,enforced_current_upper_a=None),
                       replace(self.budget,next_window_through_off_upper_s=0.),
                       replace(self.budget,potential_on_upper_s=float("nan"))):
            with self.subTest(window=window):
                r=evaluate_research_desulfation(self.domain,self.exposure,budget_window=window)
                self.assertEqual(r.decision.reason,"desulfation_data_invalid")
                self.assertIsNone(r.target)
        for field,value in (("active_s",31.),("ah",.02),("wh",.26)):
            r=evaluate_research_desulfation(self.domain,replace(self.exposure,**{field:value}),
                                            budget_window=self.budget)
            self.assertEqual(r.decision.reason,"desulfation_data_invalid")
        for window in (replace(self.budget,enforced_voltage_upper_v=16.),
                       replace(self.budget,enforced_current_upper_a=3.),
                       replace(self.budget,enforced_voltage_upper_v=14.2)):
            r=evaluate_research_desulfation(self.domain,self.exposure,budget_window=window)
            self.assertEqual(r.decision.reason,"desulfation_safety_stop")

    def test_all_budgets_win_at_boundary(self):
        for field, value in (("active_s",120.),("ah",.1),("wh",1.5)):
            with self.subTest(field=field):
                result=evaluate_research_desulfation(self.domain,replace(self.exposure,**{field:value}),
                     proposed_target=DesulfationTarget(14.,.8),proposal_evidence="synthetic")
                self.assertEqual(result.decision.reason,"desulfation_budget_exhausted")
                self.assertIsNone(result.target)

    def test_unknown_pause_no_effect_and_invalid_measurements(self):
        for response in ("unknown","pause_required","no_effect"):
            result=evaluate_research_desulfation(self.domain,replace(self.exposure,response=response))
            self.assertEqual(result.decision.reason,"desulfation_response_unestablished")
            self.assertIsNone(result.target)
        for changes in (dict(valid=False),dict(mode="unknown"),dict(wh=float("nan")),
                        dict(ah=-1),dict(active_s=True)):
            self.assertEqual(evaluate_research_desulfation(self.domain,replace(self.exposure,**changes)).decision.reason,
                             "desulfation_data_invalid")
        for changes in (dict(safe=False),dict(actual_voltage_v=15.1),dict(actual_current_a=2.1)):
            self.assertEqual(evaluate_research_desulfation(self.domain,replace(self.exposure,**changes)).decision.reason,
                             "desulfation_safety_stop")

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
