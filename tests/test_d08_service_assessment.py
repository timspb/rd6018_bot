import unittest
from pb_domain import BatteryChemistry, BatteryIdentity, ChargeIntent
from runtime.charge.evidence.service_assessment import (
    TerminationReason, FunctionalAssessment, RecoveryReview, ServiceOutcome, review_recovery,
)


class ServiceAssessmentTests(unittest.TestCase):
    def review(self, **kw):
        args = dict(battery=BatteryIdentity("synthetic", BatteryChemistry.EFB, 72, "test", "test"),
                    intent=ChargeIntent.RECOVERY, function=FunctionalAssessment.INSUFFICIENT,
                    ordinary_charge_adequate=True, safe_domain_established=True,
                    dangerous_defect=False, recovery_basis="independent evidence reference")
        args.update(kw)
        return review_recovery(**args)

    def test_profile_completion_does_not_prove_function(self):
        result = ServiceOutcome(TerminationReason.PROFILE_COMPLETE)
        self.assertEqual(result.function, FunctionalAssessment.UNKNOWN)
        with self.assertRaises(ValueError):
            ServiceOutcome(TerminationReason.PROFILE_COMPLETE, FunctionalAssessment.ADEQUATE)
        self.assertEqual(ServiceOutcome(TerminationReason.LIMIT_STOP,
                         FunctionalAssessment.ADEQUATE, "separate load result").function,
                         FunctionalAssessment.ADEQUATE)

    def test_recovery_review_is_not_automatic(self):
        self.assertEqual(self.review(), RecoveryReview.CANDIDATE_REVIEWED)
        self.assertEqual(self.review(function=FunctionalAssessment.ADEQUATE), RecoveryReview.NO_NEED)
        self.assertEqual(self.review(function=FunctionalAssessment.UNKNOWN), RecoveryReview.REVIEW_REQUIRED)
        self.assertEqual(self.review(ordinary_charge_adequate=None), RecoveryReview.REVIEW_REQUIRED)
        self.assertEqual(self.review(ordinary_charge_adequate=None, confirmed_loss_history=True),
                         RecoveryReview.CANDIDATE_REVIEWED)
        self.assertEqual(self.review(ordinary_charge_adequate=None, confirmed_loss_history=False),
                         RecoveryReview.REVIEW_REQUIRED)
        self.assertEqual(self.review(recovery_basis=None), RecoveryReview.REVIEW_REQUIRED)
        self.assertEqual(self.review(safe_domain_established=None), RecoveryReview.REVIEW_REQUIRED)
        self.assertEqual(self.review(dangerous_defect=True), RecoveryReview.SAFETY_STOP)
        self.assertEqual(self.review(intent=ChargeIntent.NORMAL), RecoveryReview.NOT_REQUESTED)
        self.assertEqual(self.review(intent=ChargeIntent.DIAGNOSTIC), RecoveryReview.NOT_REQUESTED)
