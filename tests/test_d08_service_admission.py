"""Actual isolated registry -> preflight -> serialized START review boundary."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock

import database
from battery_registry import init_battery_registry, upsert_battery, record_service_review, latest_service_review
from pb_domain import BatteryIdentity, BatteryChemistry, BatteryCondition, BatteryLifecycle, ChargeIntent
from runtime.charge.evidence.service_assessment import FunctionalAssessment, ServiceReviewEvidence, RecoveryReview
from application.start_service_review import review_automatic_start
from application.start_preflight import StartPreflightService
from application.start_request import StartRequest
from application.start_transaction_service import start_profile_transactional_result
from runtime.safety.output_policy import EnableResult
from runtime.ui.telegram.battery_selection import parse_service_review
from tests.test_start_transaction_service import FakeApp, FakeMessage
from tests.test_start_preflight import _App


class AdmissionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.root = tempfile.TemporaryDirectory()
        self.old_path = database.DB_PATH
        database.DB_PATH = str(Path(self.root.name)/"test.db")
        self.session_path = Path(self.root.name)/"charge_session.json"
        await init_battery_registry()
        self.identity = BatteryIdentity("efb-70", BatteryChemistry.EFB, 70., "synthetic", "test")
        await upsert_battery(self.identity, BatteryLifecycle(), updated_at=100.)

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH = self.old_path
        self.root.cleanup()

    @staticmethod
    def evidence(**changes):
        args = dict(function=FunctionalAssessment.INSUFFICIENT, history_kind="ordinary_charge",
                    dangerous_defect=False, function_reference="synthetic load under defined conditions",
                    history_reference="synthetic completed ordinary profile",
                    method_reference="synthetic reviewed method", domain_reference="synthetic reviewed domain",
                    defect_reference="synthetic inspection")
        args.update(changes)
        return ServiceReviewEvidence(**args)

    async def save(self, *, evidence=None, intent=ChargeIntent.RECOVERY, scope="default"):
        return await record_service_review("efb-70", intent=intent, recipe_scope=scope,
                                           evidence=evidence or self.evidence(), reviewed_at=200.)

    async def review(self, **changes):
        args = dict(profile="EFB", capacity_ah=70., battery_id="efb-70",
                    intent=ChargeIntent.RECOVERY, condition=BatteryCondition.UNKNOWN, scope="default")
        args.update(changes)
        return await review_automatic_start(**args)

    def request(self, **changes):
        args = dict(profile="EFB",capacity_ah=70., battery_identity=self.identity,
                    battery_id="efb-70", operator="synthetic", intent=ChargeIntent.RECOVERY)
        args.update(changes)
        return StartRequest(**args)

    async def test_unknown_denied_and_history_not_suspected_condition(self):
        self.assertEqual((await self.review()).status, RecoveryReview.REVIEW_REQUIRED)
        await self.save(evidence=self.evidence(history_kind="unknown"))
        self.assertEqual((await self.review()).status, RecoveryReview.REVIEW_REQUIRED)
        await self.save(evidence=self.evidence(domain_reference=""))
        self.assertEqual((await self.review()).status, RecoveryReview.REVIEW_REQUIRED)
        await self.save(evidence=self.evidence(dangerous_defect=None))
        self.assertEqual((await self.review()).status, RecoveryReview.REVIEW_REQUIRED)

    async def test_both_admissible_histories_and_scope(self):
        for history in ("ordinary_charge", "confirmed_loss"):
            row = await self.save(evidence=self.evidence(history_kind=history))
            review = await self.review()
            self.assertTrue(review.allowed)
            self.assertEqual(review.review_id,row)
            self.assertEqual(review.battery_identity,self.identity)
        for change in (dict(profile="AGM"), dict(capacity_ah=71.), dict(battery_id="other"),
                       dict(condition=BatteryCondition.HEALTHY), dict(intent=ChargeIntent.CONDITIONING),
                       dict(scope="native:other:1")):
            with self.subTest(change=change):
                self.assertFalse((await self.review(**change)).allowed)
        await self.save(scope="native:test:2")
        self.assertFalse((await self.review()).allowed)
        self.assertTrue((await self.review(scope="native:test:2")).allowed)
        self.assertFalse((await self.review(scope="native:test:3")).allowed)

    async def test_latest_incomplete_or_defect_overrides_and_refill_invalidates(self):
        await self.save()
        await self.save(evidence=self.evidence(function=FunctionalAssessment.ADEQUATE))
        self.assertEqual((await self.review()).status, RecoveryReview.NO_NEED)
        await self.save(evidence=self.evidence(dangerous_defect=True))
        self.assertEqual((await self.review()).status, RecoveryReview.SAFETY_STOP)
        await self.save()
        await upsert_battery(self.identity, BatteryLifecycle(), updated_at=201.)
        self.assertFalse((await self.review()).allowed)
        self.assertFalse((await latest_service_review("efb-70")).current)

    async def test_normal_and_diagnostic_independent_from_review_store(self):
        with patch("battery_registry.latest_service_review", new_callable=AsyncMock,
                   side_effect=AssertionError("unneeded lookup")) as lookup:
            for intent in (ChargeIntent.NORMAL,ChargeIntent.DIAGNOSTIC):
                self.assertTrue((await self.review(intent=intent)).allowed)
            lookup.assert_not_awaited()

    async def test_actual_preflight_and_final_owner_recheck(self):
        service=StartPreflightService(_App())
        self.assertFalse((await service.evaluate(self.request())).allowed)
        review_id=await self.save()
        result=await service.evaluate(self.request())
        self.assertTrue(result.allowed,result.reasons)
        self.assertEqual(result.battery_identity,self.identity)
        # A newer unknown assessment after preview invalidates the actual START.
        await self.save(evidence=self.evidence(function=FunctionalAssessment.UNKNOWN))
        app=FakeApp(EnableResult(enabled=True))
        app.session_path=self.session_path
        pending=SimpleNamespace(profile="EFB",capacity_ah=70.,intent=ChargeIntent.RECOVERY,
                                battery_id="efb-70",condition=BatteryCondition.UNKNOWN)
        with patch("application.start_transaction_service.get_or_create_execution_port",
                   side_effect=lambda a:a.execution_port), patch(
                   "runtime.charge.persistence.SESSION_FILE",str(self.session_path)):
            outcome=await start_profile_transactional_result(app,FakeMessage(),pending)
            self.assertFalse(outcome.started)
            self.assertEqual(outcome.persistence_status.value,"NOT_ATTEMPTED")
            self.assertFalse(app.charge_controller.started)
            self.assertIsNone(app.hass.enable_kwargs)
            self.assertFalse(self.session_path.exists())
            review_id=await self.save()
            outcome=await start_profile_transactional_result(app,FakeMessage(),pending)
        self.assertTrue(outcome.started,outcome.reason)
        self.assertIn(f"service_review_id={review_id}",app.events[-1][-1])

    async def test_review_missing_store_denies_instead_of_implicit_admission(self):
        with patch("battery_registry.latest_service_review",new_callable=AsyncMock,side_effect=OSError("synthetic")):
            self.assertEqual((await self.review()).status,RecoveryReview.REVIEW_REQUIRED)

    def test_operator_input_not_a_single_boolean(self):
        ident,intent,scope,evidence=parse_service_review(
            "efb-70 | recovery | default | insufficient | confirmed_loss | clear | load | history | method | domain | inspection")
        self.assertEqual(ident,"efb-70")
        self.assertEqual(intent,ChargeIntent.RECOVERY)
        self.assertEqual(scope,"default")
        self.assertEqual(evidence.assess(self.identity,intent),RecoveryReview.CANDIDATE_REVIEWED)
        with self.assertRaises(ValueError):
            parse_service_review("efb-70 | recovery | default | insufficient | confirmed_loss | clear | | history | method | domain | inspection")
        with self.assertRaises(ValueError):
            parse_service_review("efb-70 | recovery | step:test:0 | insufficient | confirmed_loss | clear | load | history | method | domain | inspection")
