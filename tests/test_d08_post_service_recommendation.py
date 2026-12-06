"""D08 outcome feedback for real service HMI; synthetic paired tests."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

import database
from battery_registry import (
    init_battery_registry,upsert_battery,record_service_review,
)
from pb_domain import BatteryIdentity,BatteryChemistry,ChargeIntent
from runtime.charge.evidence.functional_comparison import assess_functional_comparison
from runtime.charge.evidence.post_service_recommendation import (
    ServiceNextAction,recommend_after_service,
)
from runtime.charge.evidence.service_assessment import (
    ServiceReviewEvidence,FunctionalAssessment,ServiceObservation,ServiceStrategy,
)
from runtime.ui.telegram.service_assessment_view import render_initial_service_assessment
from application.prestart_service_read_model import load_initial_service_assessment
from tests.test_d08_functional_comparison import evidence


class PostServicePureTests(unittest.TestCase):
    def test_scientific_outcome_distinguishes_gain_from_useful_function(self):
        cases=(
            (evidence(), ServiceNextAction.ASSESS_OPERATIONAL_FITNESS),
            (evidence(pre=20.,post=30.,gain=3.,goal=60.),
             ServiceNextAction.REVIEW_OTHER_METHOD),
            # Function already sufficient despite a small non-meaningful gain:
            # finish recovery rather than proposing more treatments.
            (evidence(pre=45.,post=46.,error=1.,gain=5.,goal=44.),
             ServiceNextAction.ASSESS_OPERATIONAL_FITNESS),
            (evidence(post=35.),ServiceNextAction.STOP_METHOD_AND_REVIEW),
            (evidence(post=41.,gain=4.,goal=50.),
             ServiceNextAction.REVIEW_UNPRODUCTIVE_METHOD),
            (evidence(post=43.,error=2.,gain=3.,goal=44.),
             ServiceNextAction.COLLECT_COMPARABLE_EVIDENCE),
            (replace(evidence(),required_usable_value=None),
             ServiceNextAction.CONFIRM_USEFUL_FUNCTION),
        )
        for pair,expected in cases:
            with self.subTest(expected=expected):
                result=recommend_after_service(assess_functional_comparison(pair))
                self.assertEqual(result.next_action,expected)
                self.assertFalse(result.metadata()["may_start_charge"])
                self.assertFalse(result.effect_causality_established)
        mismatched=replace(evidence(),after=replace(
            evidence().after,method_reference="different"))
        rec=recommend_after_service(assess_functional_comparison(mismatched))
        self.assertEqual(rec.next_action,ServiceNextAction.REPEAT_MATCHED_MEASUREMENT)


class PostServiceRealRegistryUiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.folder=tempfile.TemporaryDirectory()
        self.old=database.DB_PATH
        database.DB_PATH=str(Path(self.folder.name)/"battery.db")
        await init_battery_registry()
        self.battery=BatteryIdentity("functional-72",BatteryChemistry.EFB,
                                     72.,"Maker","Model")
        await upsert_battery(self.battery,updated_at=900.)
        self.observation=ServiceObservation(12.8,0.,25.,"synthetic-native",
                                             "synthetic:fresh-sample",True)

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.old
        self.folder.cleanup()

    async def test_real_read_model_telegram_shows_post_service_decision(self):
        import battery_registry
        await record_service_review("functional-72",intent=ChargeIntent.NORMAL,
            recipe_scope="default",reviewed_at=4000.,evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,history_kind="unknown",
                dangerous_defect=None,functional_comparison=evidence(pre=20.,post=30.,
                    gain=3.,goal=60.)))
        result=await load_initial_service_assessment(battery=self.battery,
            observation=self.observation,registry=battery_registry)
        self.assertEqual(result.strategy,ServiceStrategy.OBSERVE)
        self.assertEqual(result.post_service_next_action,"REVIEW_OTHER_METHOD")
        self.assertEqual(result.comparison_effect,"SUPPORTED")
        view=render_initial_service_assessment(self.battery.battery_id,result)
        self.assertIn("После обслуживания",view)
        self.assertIn("Функция батареи пока недостаточна",view)
        self.assertNotIn("REVIEW_OTHER_METHOD",view)
        self.assertNotIn("functional_target_not_reached",view)
        # A stale review cannot supply a post-treatment recommendation.
        await upsert_battery(self.battery,updated_at=4500.)
        stale=await load_initial_service_assessment(battery=self.battery,
            observation=self.observation,registry=battery_registry)
        self.assertEqual(stale.post_service_next_action,"")


if __name__=="__main__":
    unittest.main()
