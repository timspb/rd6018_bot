"""D18 scientific service recipes are conditional modules, not one forced cycle."""
from dataclasses import replace
import unittest

from runtime.discharge.program import DischargeProgram
from runtime.discharge.sequence import SequenceStepKind as K, SequenceCursor, inspect_sequence
from runtime.discharge.service_composition import ServiceModules, compose_service_plan
from tests.test_d18_discharge_offline import program


class ModularServiceCompositionTests(unittest.TestCase):
    def setUp(self):
        self.capacity = program(DischargeProgram.CAPACITY)
        self.residual = program(DischargeProgram.RESIDUAL_CHARGE)
        self.base = ServiceModules(self.capacity.battery_id, "review:method",
                                   "diagnosis:reviewed")

    def kinds(self, **modules):
        plan = compose_service_plan(replace(self.base, **modules))
        self.assertFalse(inspect_sequence(SequenceCursor(plan)).may_actuate)
        return tuple(s.kind for s in plan.steps)

    def test_diagnosis_only_never_forces_discharge(self):
        self.assertEqual(self.kinds(), (K.INITIAL_DIAGNOSTICS,))

    def test_ordinary_charge_without_capacity_cycle(self):
        self.assertEqual(self.kinds(ordinary_charge_reference="normal:review"),
                         (K.INITIAL_DIAGNOSTICS, K.CHARGE_REVIEW))

    def test_optional_baseline_without_recovery(self):
        self.assertEqual(self.kinds(baseline_capacity=self.capacity,
                                    final_charge_reference="final:review"),
                         (K.INITIAL_DIAGNOSTICS, K.CHARGE_REVIEW,
                          K.REST_REVIEW, K.DISCHARGE, K.CHARGE_REVIEW))

    def test_reviewed_treatment_can_skip_baseline_but_requires_post_preparation(self):
        self.assertEqual(self.kinds(treatment_reference="treatment:diagnosed",
                                    post_capacity=self.capacity,
                                    final_charge_reference="final:review"),
                         (K.INITIAL_DIAGNOSTICS, K.TREATMENT_REVIEW,
                          K.TREATMENT_COMPLETION, K.CHARGE_REVIEW,
                          K.REST_REVIEW, K.DISCHARGE,
                          K.CHARGE_REVIEW))

    def test_full_before_after_comparison_is_not_mandatory(self):
        self.assertEqual(self.kinds(baseline_capacity=self.capacity,
                                    treatment_reference="treatment:diagnosed",
                                    post_capacity=self.capacity,
                                    final_charge_reference="final:review"),
                         (K.INITIAL_DIAGNOSTICS, K.CHARGE_REVIEW,
                          K.REST_REVIEW, K.DISCHARGE, K.TREATMENT_REVIEW,
                          K.TREATMENT_COMPLETION, K.CHARGE_REVIEW,
                          K.REST_REVIEW, K.DISCHARGE,
                          K.CHARGE_REVIEW))

    def test_residual_from_unknown_soc_is_a_separate_diagnostic(self):
        self.assertEqual(self.kinds(residual_diagnostic=self.residual,
                                    retirement_reference="retire:review"),
                         (K.INITIAL_DIAGNOSTICS, K.DISCHARGE,
                          K.SERVICE_DISPOSITION))

    def test_no_automatic_treatment_or_unqualified_capacity(self):
        negative = (
            dict(post_capacity=self.capacity, final_charge_reference="final"),
            dict(baseline_capacity=self.capacity),
            dict(residual_diagnostic=self.residual),
            dict(residual_diagnostic=self.residual,
                 baseline_capacity=self.capacity, final_charge_reference="final"),
            dict(residual_diagnostic=self.residual,
                 treatment_reference="unsupported", final_charge_reference="final"),
            dict(post_capacity=self.residual,
                 treatment_reference="treatment", final_charge_reference="final"),
            dict(baseline_capacity=self.residual, final_charge_reference="final"),
            dict(baseline_capacity=self.capacity,
                 post_capacity=replace(self.capacity,target_setpoint=2.5),
                 treatment_reference="treatment",final_charge_reference="final"),
            dict(baseline_capacity=self.capacity,
                 final_charge_reference="final", retirement_reference="retire"),
            dict(baseline_capacity=replace(self.capacity,battery_id="other"),
                 final_charge_reference="final"),
        )
        for params in negative:
            with self.subTest(params=params), self.assertRaises(ValueError):
                compose_service_plan(replace(self.base, **params))


if __name__ == "__main__":
    unittest.main()
