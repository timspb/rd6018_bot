"""D08/D18: source-qualified paired functional outcome, no device control."""
from dataclasses import asdict, replace
import json
import unittest

from pb_domain import BatteryChemistry, BatteryIdentity, BatteryLifecycle, ChargeIntent
from runtime.charge.evidence.functional_comparison import (
    FunctionalMeasurement, FunctionalMetric, ReviewedFunctionalComparison,
    assess_functional_comparison, functional_comparison_from_document,
)
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment, ServiceReviewEvidence, ServiceObservation,
    ServiceStrategy, UsefulEffect,
)


def evidence(*, pre=40., post=50., error=1., gain=3., goal=45., before_temp=25.,
             after_temp=25., before_ref="test:before", after_ref="test:after"):
    def measure(value, at, ref, temp):
        return FunctionalMeasurement(
            battery_id="functional-72", metric=FunctionalMetric.AVAILABLE_CAPACITY_AH,
            value=value, uncertainty=error, measured_at_s=at,
            evidence_reference=ref, method_reference="protocol:C20/same cutoff/current",
            preparation_protocol_reference="prep:standard-complete",
            temperature_c=temp, protocol_qualified=True,
            capacity_preparation_reviewed=True,
            charge_preparation_reference="synthetic:completed-charge:"+ref,
            rest_preparation_reference="synthetic:reviewed-rest:"+ref,
            preparation_completed_at_s=at-100.)
    return ReviewedFunctionalComparison(
        before=measure(pre, 1000., before_ref, before_temp),
        after=measure(post, 3000., after_ref, after_temp),
        treatment_completed_at_s=2000., treatment_reference="session:service:end",
        review_reference="review:paired-protocol", minimum_meaningful_gain=gain,
        required_usable_value=goal, max_temperature_difference_c=2.)


class FunctionalComparatorTests(unittest.TestCase):
    def test_legacy_qout_document_without_full_charge_rest_proof_is_hidden(self):
        from dataclasses import asdict
        from types import SimpleNamespace
        from runtime.ui.telegram.service_assessment_view import render_capacity_pair_summary
        raw=asdict(evidence())
        for name in ("before","after"):
            for field in ("capacity_preparation_reviewed",
                          "charge_preparation_reference",
                          "rest_preparation_reference",
                          "preparation_completed_at_s"):
                raw[name].pop(field)
        historic=functional_comparison_from_document(raw)
        self.assertFalse(historic.before.capacity_preparation_reviewed)
        result=assess_functional_comparison(historic)
        self.assertFalse(result.comparable)
        self.assertEqual(result.reason,
            "capacity_requires_reviewed_charge_and_rest_before_both_tests")
        view=SimpleNamespace(current=True,
            identity=SimpleNamespace(battery_id="functional-72"),
            evidence=SimpleNamespace(functional_comparison=historic))
        card=render_capacity_pair_summary(view)
        self.assertNotIn("Before:",card)
        self.assertNotIn("After:",card)
        self.assertIn("No comparable",card)

    def test_c20_after_valid_service_reports_both_adequacy_and_delta_not_causality(self):
        result = assess_functional_comparison(evidence())
        self.assertTrue(result.comparable)
        self.assertEqual(result.functional.effect, UsefulEffect.SUPPORTED)
        self.assertEqual(result.functional.function, FunctionalAssessment.ADEQUATE)
        self.assertAlmostEqual(result.gain_lower, 8.)
        self.assertAlmostEqual(result.gain_upper, 12.)
        self.assertFalse(result.metadata()["effect_is_causal_proof"])
        self.assertFalse(result.metadata()["actuator_authority"])

    def test_marginal_gain_is_insufficient_not_a_sulfate_measure(self):
        result = assess_functional_comparison(evidence(post=41.,gain=4.,goal=50.))
        self.assertTrue(result.comparable)
        self.assertEqual(result.functional.effect, UsefulEffect.INSUFFICIENT)
        self.assertEqual(result.functional.function, FunctionalAssessment.INSUFFICIENT)

    def test_matched_actual_decline_is_worsened(self):
        result = assess_functional_comparison(evidence(post=35.))
        self.assertEqual(result.functional.effect, UsefulEffect.WORSENED)

    def test_uncertainty_prevents_force_fitting_an_effect_or_function(self):
        result = assess_functional_comparison(evidence(post=43.,error=2.,gain=3.,goal=44.))
        self.assertEqual(result.functional.effect, UsefulEffect.UNKNOWN)
        self.assertEqual(result.functional.function, FunctionalAssessment.UNKNOWN)
        self.assertEqual(result.functional.effect_reference, "")

    def test_qualified_after_only_cannot_prove_caused_capacity_change(self):
        # No pre-treatment matched observation means retrospective
        # reference capacity or a standalone tester result must not be
        # mistaken for recovery evidence.
        result = assess_functional_comparison(
            replace(evidence(), before=replace(evidence().before, protocol_qualified=False)))
        self.assertFalse(result.comparable)
        self.assertEqual(result.functional.effect, UsefulEffect.UNKNOWN)

    def test_all_comparability_boundaries_abstain(self):
        base = evidence()
        variants = (
            (replace(base,before=replace(base.before,battery_id="other")), "battery_identity_mismatch"),
            (replace(base,after=replace(base.after,metric=FunctionalMetric.MATCHED_START_LOAD_VOLTAGE_V,capacity_preparation_reviewed=False)), "functional_metric_mismatch"),
            (replace(base,after=replace(base.after,method_reference="another profile")), "test_protocol_mismatch"),
            (replace(base,after=replace(base.after,preparation_protocol_reference="another prep")), "preparation_protocol_mismatch"),
            (replace(base,after=replace(base.after,evidence_reference="test:before")), "independent_observations_required"),
            (replace(base,after=replace(base.after,protocol_qualified=False)), "measurement_qualification_missing"),
            (replace(base,after=replace(base.after,measured_at_s=1500.,preparation_completed_at_s=1400.)), "capacity_preparation_treatment_chronology_invalid"),
            (replace(base,after=replace(base.after,temperature_c=30.)), "temperature_not_comparable"),
        )
        for case, reason in variants:
            with self.subTest(reason=reason):
                result=assess_functional_comparison(case)
                self.assertFalse(result.comparable)
                self.assertEqual(result.reason, reason)
                self.assertEqual(result.functional.effect, UsefulEffect.UNKNOWN)
                self.assertIsNone(result.gain_upper)

    def test_invalid_math_or_unreviewed_numeric_objective_rejected(self):
        base = evidence()
        for modified in (
            dict(minimum_meaningful_gain=0.),
            dict(minimum_meaningful_gain=float("nan")),
            dict(minimum_meaningful_gain=True),
            dict(required_usable_value=float("inf")),
            dict(max_temperature_difference_c=-1.),
            dict(treatment_completed_at_s=0.),
        ):
            with self.subTest(modified=modified), self.assertRaises(ValueError):
                replace(base,**modified)
        with self.assertRaises(ValueError):
            replace(base.after, uncertainty=-1.)
        with self.assertRaises(ValueError):
            replace(base.after, value=float("nan"))

    def test_document_round_trip_and_invalid_schema(self):
        original=evidence()
        raw=json.loads(json.dumps(asdict(original)))
        self.assertEqual(functional_comparison_from_document(raw), original)
        with self.assertRaises(ValueError):
            functional_comparison_from_document({"after": {"metric": "unknown"}})


class FunctionalReviewRegistryTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_existing_review_db_round_trip_and_visible_without_start(self):
        import tempfile
        from pathlib import Path
        import database
        from battery_registry import (
            init_battery_registry, upsert_battery, record_service_review,
            latest_service_review, get_battery, list_recovery_cycles,
        )
        from application.prestart_service_read_model import load_initial_service_assessment
        from runtime.ui.telegram.service_assessment_view import render_initial_service_assessment
        await database.close_db()
        temp = tempfile.TemporaryDirectory()
        original_path = database.DB_PATH
        try:
            database.DB_PATH = str(Path(temp.name) / "functional.db")
            await init_battery_registry()
            battery=BatteryIdentity("functional-72", BatteryChemistry.EFB, 72., "Maker", "Type")
            await upsert_battery(battery,BatteryLifecycle(),updated_at=800.)
            comparison=evidence()
            manual=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,history_kind="unknown",
                dangerous_defect=None,functional_comparison=comparison)
            id1=await record_service_review(
                battery.battery_id,intent=ChargeIntent.NORMAL,recipe_scope="default",
                evidence=manual,reviewed_at=4000.)
            current=await latest_service_review(battery.battery_id)
            self.assertTrue(current.current)
            self.assertEqual(current.review_id,id1)
            self.assertEqual(current.evidence.functional_comparison,comparison)
            registry=__import__("battery_registry")
            observation=ServiceObservation(
                12.8, 0., 25., "native", "sample:checked", True)
            result=await load_initial_service_assessment(
                battery=battery, observation=observation, registry=registry)
            self.assertEqual(result.strategy,ServiceStrategy.OBSERVE)
            self.assertEqual(result.comparison_effect,"SUPPORTED")
            self.assertEqual(result.comparison_gain_interval,(8.,12.))
            self.assertIn("qualified_functional_pair_recorded",result.facts)
            view=render_initial_service_assessment(battery.battery_id,result)
            self.assertIn("SUPPORTED",view)
            self.assertIn("не разрешает START",view)
            # Other fields do not become asserted need for charge/recovery.
            self.assertEqual(result.charge_need_reference,"")
            await upsert_battery(battery,BatteryLifecycle(),updated_at=5000.)
            stale=await load_initial_service_assessment(
                battery=battery,observation=observation,registry=registry)
            self.assertEqual(stale.comparison_effect,"UNKNOWN")
            self.assertNotIn("qualified_functional_pair_recorded",stale.facts)
            self.assertIn("stale_or_mismatched_review_not_used",stale.reasons)
        finally:
            await database.close_db()
            database.DB_PATH=original_path
            temp.cleanup()

    async def test_battery_identity_mismatch_rejected_without_db_write(self):
        import tempfile
        from pathlib import Path
        import database
        from battery_registry import (
            init_battery_registry, upsert_battery, record_service_review,
            latest_service_review,
        )
        await database.close_db()
        temp=tempfile.TemporaryDirectory()
        original=database.DB_PATH
        try:
            database.DB_PATH=str(Path(temp.name)/"identity.db")
            await init_battery_registry()
            battery=BatteryIdentity("other",BatteryChemistry.EFB,72.,"Maker","Model")
            await upsert_battery(battery,BatteryLifecycle(),updated_at=800.)
            manual=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="unknown",dangerous_defect=None,
                functional_comparison=evidence())
            with self.assertRaisesRegex(ValueError,"functional_comparison_battery_identity_mismatch"):
                await record_service_review("other",intent=ChargeIntent.NORMAL,
                    recipe_scope="default",evidence=manual,reviewed_at=4000.)
            self.assertIsNone(await latest_service_review("other"))
        finally:
            await database.close_db()
            database.DB_PATH=original
            temp.cleanup()


class FunctionalIndependenceTests(unittest.TestCase):
    def test_large_gain_still_can_leave_battery_functionally_inadequate(self):
        result=assess_functional_comparison(evidence(pre=20.,post=30.,gain=3.,goal=60.))
        self.assertEqual(result.functional.effect,UsefulEffect.SUPPORTED)
        self.assertEqual(result.functional.function,FunctionalAssessment.INSUFFICIENT)
        self.assertFalse(result.effect_is_causal_proof)

    def test_adequate_battery_can_still_show_significant_deterioration(self):
        result=assess_functional_comparison(evidence(pre=60.,post=55.,gain=3.,goal=50.))
        self.assertEqual(result.functional.function,FunctionalAssessment.ADEQUATE)
        self.assertEqual(result.functional.effect,UsefulEffect.WORSENED)

    def test_no_protocol_service_function_target_does_not_invent_adequacy(self):
        result=assess_functional_comparison(
            replace(evidence(), required_usable_value=None))
        self.assertTrue(result.comparable)
        self.assertEqual(result.functional.effect,UsefulEffect.SUPPORTED)
        self.assertEqual(result.functional.function,FunctionalAssessment.UNKNOWN)

    def test_review_storage_rejects_post_measurement_in_the_future(self):
        # Exact reviewed_at >= post timestamp is enforced before I/O.
        from battery_registry import record_service_review
        with self.assertRaisesRegex(ValueError,"functional_comparison_after_review_time"):
            import asyncio
            asyncio.run(record_service_review(
                "functional-72",intent=ChargeIntent.NORMAL,
                recipe_scope="default",reviewed_at=2500.,
                evidence=ServiceReviewEvidence(
                    function=FunctionalAssessment.UNKNOWN,history_kind="unknown",
                    dangerous_defect=None,functional_comparison=evidence())))
