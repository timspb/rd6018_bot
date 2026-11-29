import unittest
from pb_domain import BatteryChemistry, BatteryIdentity, ChargeIntent
from runtime.charge.evidence.service_assessment import (
    TerminationReason, FunctionalAssessment, RecoveryReview, ServiceOutcome, review_recovery,
    ServiceObservation, ServiceStrategy, assess_initial_service,
)


class ServiceAssessmentTests(unittest.TestCase):
    def test_initial_assessment_is_advisory_and_conservative(self):
        battery = BatteryIdentity("b1", BatteryChemistry.EFB, 72, "maker", "model")
        observation = ServiceObservation(12.4, 0.0, 22.0, "esp_native_api", "sample-1", True,
                                         external_test_reference="load-test-1")
        base = dict(battery=battery, observation=observation,
                    function=FunctionalAssessment.UNKNOWN)
        self.assertEqual(assess_initial_service(**base).strategy, ServiceStrategy.OBSERVE)
        use = assess_initial_service(**{**base, "function": FunctionalAssessment.ADEQUATE,
                                        "function_reference": "field-use-1",
                                        "ordinary_charge_needed": False})
        self.assertEqual(use.strategy, ServiceStrategy.USE)
        self.assertEqual(use.observation, observation)
        ordinary = assess_initial_service(**{**base, "function": FunctionalAssessment.INSUFFICIENT,
                                             "function_reference": "load-test-1",
                                             "ordinary_charge_needed": True})
        self.assertEqual(ordinary.strategy, ServiceStrategy.ORDINARY_CHARGE)
        safety = assess_initial_service(**{**base, "observation": ServiceObservation(
            12.4, 0.0, 22.0, "esp_native_api", "old-sample", False),
            "dangerous_defect": True, "defect_reference": "independent-inspection-1"})
        self.assertEqual(safety.strategy, ServiceStrategy.STOP)
        stale = assess_initial_service(**{**base, "observation": ServiceObservation(
            12.4, 0.0, 22.0, "esp_native_api", "old-sample", False)})
        self.assertEqual(stale.strategy, ServiceStrategy.OBSERVE)
        diagnostic = assess_initial_service(**{**base, "diagnostic_question": "measure response",
                                               "diagnostic_admitted": True})
        self.assertEqual(diagnostic.strategy, ServiceStrategy.DIAGNOSTIC)

    def test_unknown_never_selects_recovery_and_unreviewed_mix_is_absent(self):
        battery = BatteryIdentity("b1", BatteryChemistry.EFB, 72, "maker", "model")
        observation = ServiceObservation(12.4, 0.0, 22.0, "esp_native_api", "sample-1", True)
        result = assess_initial_service(
            battery=battery, observation=observation,
            function=FunctionalAssessment.INSUFFICIENT,
            function_reference="assessment-1", ordinary_charge_needed=False,
            recovery_review=RecoveryReview.REVIEW_REQUIRED, recovery_admitted=False)
        self.assertEqual(result.strategy, ServiceStrategy.OBSERVE)
        self.assertNotIn("MIX", {item.value for item in ServiceStrategy})

    def test_recovery_requires_both_existing_review_and_admission(self):
        battery = BatteryIdentity("b1", BatteryChemistry.EFB, 72, "maker", "model")
        observation = ServiceObservation(12.4, 0.0, 22.0, "esp_native_api", "sample-1", True)
        args = dict(battery=battery, observation=observation,
                    function=FunctionalAssessment.INSUFFICIENT,
                    function_reference="function-1", ordinary_charge_needed=False,
                    recovery_review=RecoveryReview.CANDIDATE_REVIEWED)
        self.assertEqual(assess_initial_service(**args).strategy, ServiceStrategy.OBSERVE)
        self.assertEqual(assess_initial_service(**args, recovery_admitted=True).strategy,
                         ServiceStrategy.RECOVERY_REVIEW)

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
