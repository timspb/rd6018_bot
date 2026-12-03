"""D14 real uncertainty gates: no manufactured recovery evidence."""
from __future__ import annotations

from unittest import TestCase

from runtime.discharge.capacity_effect_assessment import assess_capacity_difference


class ReviewedCapacityEffect(TestCase):
    def assess(self,before,after,uncertainty=.5,gain=1.,loss=1.):
        return assess_capacity_difference(
            before,after,
            first_uncertainty_ah=uncertainty,
            second_uncertainty_ah=uncertainty,
            minimum_gain_ah=gain,
            minimum_relevant_loss_ah=loss)

    def test_gain_requires_lower_uncertainty_bound_over_reviewed_practical_target(self):
        result=self.assess(40.,44.,uncertainty=1.)
        self.assertEqual(result["status"],"OBSERVED_GAIN_EXCEEDS_REVIEWED_BAND")
        self.assertEqual((result["lower_bound_ah"],result["upper_bound_ah"]),(2.,6.))
        self.assertFalse(result["causal_recovery_proven"])
        self.assertFalse(result["functional_sufficiency_proven"])

    def test_decline_requires_upper_bound_below_reviewed_relevant_loss(self):
        result=self.assess(44.,40.,uncertainty=1.)
        self.assertEqual(result["status"],"OBSERVED_LOSS_EXCEEDS_REVIEWED_BAND")
        self.assertEqual((result["lower_bound_ah"],result["upper_bound_ah"]),(-6.,-2.))

    def test_practical_equivalence_really_contains_entire_confidence_interval(self):
        result=self.assess(44.,44.2,uncertainty=.1)
        self.assertEqual(result["status"],
                         "OBSERVED_CHANGE_WITHIN_REVIEWED_EQUIVALENCE_BAND")

    def test_overlap_with_practical_threshold_means_unknown_not_plateau(self):
        result=self.assess(44.,44.5,uncertainty=1.)
        self.assertEqual(result["status"],"OBSERVED_CHANGE_INDETERMINATE")

    def test_absence_or_invalid_independent_uncertainty_no_claim(self):
        for x in (None,0.,-1.,float("nan"),float("inf"),"1.0",True):
            with self.subTest(x=x):
                output=self.assess(40.,44.,uncertainty=x)
                self.assertEqual(output["status"],"UNCERTAINTY_OR_CRITERIA_NOT_REVIEWED")
                self.assertFalse(output["causal_recovery_proven"])


if __name__=="__main__":
    import unittest
    unittest.main()
