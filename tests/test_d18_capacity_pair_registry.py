"""D18 actual service writer integration: two fake BW full CAPACITY reviews.

All proof flags and readings are synthetic. NO FX electronics admission.
"""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

import database
from battery_registry import (
    init_battery_registry,upsert_battery,record_service_review,
    latest_service_review,
)
from pb_domain import BatteryIdentity,BatteryChemistry,ChargeIntent
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence,FunctionalAssessment,
)
from runtime.charge.evidence.functional_comparison import FunctionalMetric
from runtime.discharge.offline_monitor import DischargeAttempt
from tests.test_d18_capacity_functional_evidence import terminal,review
from tests.test_d18_discharge_offline import program
from application.service_discharge_capacity_pair import (
    CapacityPairReview,record_reviewed_capacity_pair,
)


class CapacityPairRegistryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.temp=tempfile.TemporaryDirectory()
        self.old=database.DB_PATH
        database.DB_PATH=str(Path(self.temp.name)/"test.db")
        await init_battery_registry()
        self.battery=BatteryIdentity(
            "synthetic:70Ah",BatteryChemistry.EFB,70.,"Synthetic Maker","Model")
        await upsert_battery(self.battery,updated_at=100.)
        self.before=terminal()
        self.after=terminal(longer=True)
        self.after=replace(
            self.after,attempt=replace(self.after.attempt,
                                       session_id="offline:after-attempt"))
        self.first_review=review(
            self.before,completed_at_s=1000.,
            observation_reference="fake:independent:before")
        self.last_review=review(
            self.after,completed_at_s=3000.,
            observation_reference="fake:independent:after")
        self.comparison=CapacityPairReview(
            treatment_completed_at_s=2000.,
            treatment_reference="fake:verified-complete-treatment",
            review_reference="fake:reviewer:method",
            minimum_meaningful_gain_ah=.001,
            required_usable_capacity_ah=None,
            max_temperature_difference_c=2.)

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.old
        self.temp.cleanup()

    async def write(self,**changes):
        kwargs=dict(
            before=self.before,before_review=self.first_review,
            after=self.after,after_review=self.last_review,
            comparison=self.comparison,reviewed_at_s=3200.)
        kwargs.update(changes)
        return await record_reviewed_capacity_pair(**kwargs)

    async def test_real_append_only_registry_writer_preserves_danger_and_no_charge(self):
        existing=ServiceReviewEvidence(
            function=FunctionalAssessment.UNKNOWN,history_kind="unknown",
            dangerous_defect=True,defect_reference="fake:inspection-danger",
            ordinary_charge_needed=False,
            charge_need_reference="fake:operator-no-charge")
        prior=await record_service_review(
            "synthetic:70Ah",intent=ChargeIntent.NORMAL,recipe_scope="default",
            evidence=existing,reviewed_at=500.)
        receipt=await self.write()
        self.assertGreater(receipt.review_id,prior)
        self.assertEqual(receipt.effect,"SUPPORTED")
        current=await latest_service_review("synthetic:70Ah")
        self.assertTrue(current.current)
        self.assertTrue(current.evidence.dangerous_defect)
        self.assertFalse(current.evidence.ordinary_charge_needed)
        self.assertEqual(current.evidence.defect_reference,"fake:inspection-danger")
        pair=current.evidence.functional_comparison
        self.assertEqual(pair.before.metric,FunctionalMetric.AVAILABLE_CAPACITY_AH)
        self.assertAlmostEqual(pair.before.value,self.before.attempt.observed_ah)
        self.assertAlmostEqual(pair.after.value,self.after.attempt.observed_ah)
        self.assertNotEqual(pair.before.evidence_reference,pair.after.evidence_reference)
        self.assertTrue((await self.write()).repeated)

    async def test_missing_off_and_gap_can_never_write_functional_pair(self):
        cases=(
            dict(before_review=replace(
                self.first_review,independent_physical_load_off=False)),
            dict(after_review=replace(
                self.last_review,full_protocol_coverage_verified=False)),
            dict(after_review=replace(
                self.last_review,current_and_voltage_metrology_reviewed=False)),
        )
        for changed in cases:
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                await self.write(**changed)
        self.assertIsNone(await latest_service_review("synthetic:70Ah"))

    async def test_replayed_discharge_session_or_mismatched_review_rejected(self):
        for changed in (
            dict(after=replace(
                self.after,attempt=replace(self.after.attempt,
                                           session_id=self.before.attempt.session_id)),
                 after_review=replace(
                     self.last_review,session_id=self.before.attempt.session_id)),
            dict(after_review=replace(
                self.last_review,observation_reference=self.first_review.observation_reference)),
            dict(after_review=replace(self.last_review,battery_id="not-same")),
            dict(comparison=replace(self.comparison,treatment_completed_at_s=4000.)),
            dict(reviewed_at_s=2500.),
            dict(after_review=replace(
                self.last_review,charge_preparation_reference=
                self.first_review.charge_preparation_reference)),
            dict(after_review=replace(
                self.last_review,preparation_rest_reference=
                self.first_review.preparation_rest_reference)),
            dict(after_review=replace(
                self.last_review,preparation_completed_at_s=1500.)),
            dict(after=replace(
                self.after,attempt=replace(self.after.attempt,
                    program=replace(self.after.attempt.program,
                        target_setpoint=2.7)))),
        ):
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                await self.write(**changed)

    async def test_recovery_review_cannot_be_replaced_by_capacity_pair(self):
        prior=await record_service_review(
            "synthetic:70Ah",intent=ChargeIntent.RECOVERY,recipe_scope="default",
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="unknown",dangerous_defect=None),
            reviewed_at=500.)
        with self.assertRaises(ValueError):
            await self.write()
        self.assertEqual(
            (await latest_service_review("synthetic:70Ah")).review_id,prior)


if __name__=="__main__":
    unittest.main()
