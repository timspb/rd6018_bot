"""D08 Native whole-program exposure coverage; NO physical START authority."""
from dataclasses import replace
import unittest
from runtime.charge.strategy.native_budget_coverage import (
    ALL_PHASES, assess_native_budget_coverage,
)
from runtime.charge.strategy.recovery_budget_ledger import PhaseLimits
from tests.test_d08_p11_review_source import P11ReviewedSourceTests


class NativeCoverageTests(unittest.TestCase):
    def setUp(self):
        fixture=P11ReviewedSourceTests(); fixture.setUp()
        self.plan=fixture.reviewed

    def test_desulf_only_plan_never_claims_full_native_exposure(self):
        report=assess_native_budget_coverage(self.plan)
        self.assertFalse(report.executable)
        self.assertIn("native_budget_missing_possible_phases",report.blockers)
        self.assertIn("native:MAIN",report.missing_phase_ids)
        self.assertIn("native:STORAGE",report.missing_phase_ids)
        self.assertIn("native_budget_storage_on_unbounded",report.blockers)
        self.assertIn("native_budget_physical_off_upper_unproven",report.blockers)
        self.assertIn("native_budget_stage_transition_closure_unproven",report.blockers)

    def test_complete_label_set_does_not_invent_storage_or_off_proof(self):
        one=self.plan.phases[0]
        phases=tuple(PhaseLimits(name,one.limits) for name in ALL_PHASES)
        plan=replace(self.plan,phases=phases,
                     desulfation_phase_ids=("native:DESULFATION",))
        report=assess_native_budget_coverage(plan)
        self.assertEqual(report.missing_phase_ids,())
        self.assertEqual(report.unexpected_phase_ids,())
        self.assertEqual(report.incorrect_desulf_ids,())
        self.assertFalse(report.executable)
        self.assertEqual(report.blockers,(
            "native_budget_stage_transition_closure_unproven",
            "native_budget_physical_off_upper_unproven",
            "native_budget_storage_on_unbounded",
            "native_budget_production_execution_binding_missing",
        ))
        # Independent proof flags must not be inferred from just a plan.
        self.assertFalse(assess_native_budget_coverage(
            plan, stage_closure_proven=True,
            physical_off_upper_proven=True,
            storage_off_proven=True).executable)

    def test_phase_names_and_desulf_identity_are_not_silent_aliases(self):
        one=self.plan.phases[0]
        phases=(PhaseLimits("desulf",one.limits),)
        plan=replace(self.plan,phases=phases,desulfation_phase_ids=("desulf",))
        report=assess_native_budget_coverage(plan)
        self.assertIn("native_budget_noncanonical_phases",report.blockers)
        self.assertIn("native_budget_desulf_identity_mismatch",report.blockers)
        self.assertFalse(report.executable)

    def test_nonboolean_claims_do_not_count_as_physical_proofs(self):
        for claim in (None,1,"true",{},[]):
            with self.subTest(claim=claim), self.assertRaises(ValueError):
                assess_native_budget_coverage(self.plan,
                    physical_off_upper_proven=claim)


if __name__=="__main__":
    unittest.main()
