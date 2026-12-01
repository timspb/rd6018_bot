"""D08/P4: one-shot Telegram evidence pair and atomic registry revision checks.

All samples are synthetic and no real Output/ESP/HA writes are permitted.
"""
import asyncio
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
import tempfile
import unittest

import database
from battery_registry import (
    init_battery_registry, get_battery, latest_service_review,
    record_service_review, upsert_battery,
)
from pb_domain import (
    BatteryChemistry, BatteryIdentity, BatteryLifecycle, ChargeIntent,
)
from application.functional_pair_input import parse_functional_pair_input
from application.service_functional_pair_record import append_operator_functional_pair
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment, ServiceReviewEvidence, ServiceStrategy,
)
from runtime.charge.evidence.functional_comparison import FunctionalMetric


INPUT = (
    "functional-72 | available_capacity_ah | method:C20-complete | "
    "prep:standard | "
    "40,1,2026-11-20T12:00:00Z,25,test:before,yes,synthetic:charge-before,synthetic:rest-before,2026-11-19T12:00:00Z | "
    "49,1,2026-11-25T12:00:00Z,25,test:after,yes,synthetic:charge-after,synthetic:rest-after,2026-11-24T12:00:00Z | "
    "2026-11-22T12:00:00Z,treatment:finish | "
    "3 | 45 | 2 | reviewer:operator1"
)
NOW = datetime(2026, 11, 30, 12, tzinfo=timezone.utc).timestamp()


def parsed(text=INPUT):
    return parse_functional_pair_input(text, now_s=NOW)


class FunctionalPairOperatorInputTests(unittest.TestCase):
    def test_parse_completed_pair_with_timezone_and_explicit_protocol(self):
        pair = parsed()
        self.assertEqual(pair.before.battery_id, "functional-72")
        self.assertIs(pair.before.metric, FunctionalMetric.AVAILABLE_CAPACITY_AH)
        self.assertTrue(pair.before.protocol_qualified)
        self.assertTrue(pair.after.protocol_qualified)
        self.assertLess(pair.before.measured_at_s, pair.treatment_completed_at_s)
        self.assertLess(pair.treatment_completed_at_s, pair.after.measured_at_s)
        self.assertEqual(pair.minimum_meaningful_gain, 3)
        self.assertEqual(pair.required_usable_value, 45.)

    def test_old_six_field_capacity_entry_is_not_a_full_charge_baseline(self):
        old=INPUT.replace(
            ",synthetic:charge-before,synthetic:rest-before,2026-11-19T12:00:00Z","")
        with self.assertRaisesRegex(ValueError,
                                    "before_capacity_requires_full_charge_rest_witnesses"):
            parsed(old)

    def test_missing_timezone_rejected(self):
        with self.assertRaisesRegex(ValueError, "requires_iso8601_with_timezone"):
            parsed(INPUT.replace("2026-11-20T12:00:00Z",
                                 "2026-11-20T12:00:00"))

    def test_explicit_non_qualification_never_accepted_as_comparable(self):
        with self.assertRaisesRegex(ValueError, "measurement_qualification_missing"):
            parsed(INPUT.replace("test:after,yes", "test:after,no"))

    def test_replayed_reference_never_accepted(self):
        with self.assertRaisesRegex(ValueError, "independent_observations_required"):
            parsed(INPUT.replace("test:after", "test:before"))

    def test_treatment_has_to_be_between_completed_tests(self):
        with self.assertRaisesRegex(ValueError, "capacity_preparation_treatment_chronology_invalid"):
            parsed(INPUT.replace("2026-11-22T12:00:00Z",
                                 "2026-11-18T12:00:00Z"))

    def test_operator_review_not_valid_without_a_real_method(self):
        with self.assertRaisesRegex(ValueError, "method_reference_invalid"):
            parsed(INPUT.replace("method:C20-complete", "-"))

    def test_operator_review_not_valid_without_a_real_evidence_reference(self):
        with self.assertRaisesRegex(ValueError, "before_reference_invalid"):
            parsed(INPUT.replace("test:before", "-"))

    def test_physical_temperatures_cannot_be_outside_reviewed_comparability(self):
        with self.assertRaisesRegex(ValueError, "temperature_not_comparable"):
            parsed(INPUT.replace("49,1,2026-11-25T12:00:00Z,25,",
                                 "49,1,2026-11-25T12:00:00Z,30,"))

    def test_missing_or_unreviewed_threshold_rejected(self):
        with self.assertRaisesRegex(ValueError, "functional_review_bounds_invalid"):
            parsed(INPUT.replace(" | 3 | 45 | 2 | ", " | 0 | 45 | 2 | "))
        with self.assertRaisesRegex(ValueError, "not_numeric"):
            parsed(INPUT.replace(" | 3 | 45 | 2 | ", " | - | 45 | 2 | "))

    def test_future_and_nonfinite_sample_rejected(self):
        with self.assertRaisesRegex(ValueError, "future_observation"):
            parsed(INPUT.replace("2026-11-25T12:00:00Z",
                                 "2026-12-05T12:00:00Z"))
        with self.assertRaisesRegex(ValueError, "not_finite"):
            parsed(INPUT.replace("49,1,2026-11-25", "nan,1,2026-11-25"))

    def test_optional_service_threshold_can_be_explicitly_unknown(self):
        pair = parsed(INPUT.replace(" | 3 | 45 | 2 | ", " | 3 | - | 2 | "))
        self.assertIsNone(pair.required_usable_value)

    def test_bounded_input_and_known_metric(self):
        with self.assertRaisesRegex(ValueError, "input_length"):
            parsed(INPUT + "a" * 3400)
        with self.assertRaisesRegex(ValueError, "metric_invalid"):
            parsed(INPUT.replace("available_capacity_ah", "charge_input_ah"))
        with self.assertRaisesRegex(ValueError, "requires_11_pipe_fields"):
            parsed(INPUT.replace(" | reviewer:operator1", ""))


class _Router:
    def __init__(self):
        self.handlers = {}

    def message(self, *filters):
        def register(func):
            self.handlers[func.__name__] = func
            return func
        return register


class FunctionalPairRegistryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.db_before = database.DB_PATH
        database.DB_PATH = str(Path(self.folder.name) / "review.db")
        await init_battery_registry()
        self.identity = BatteryIdentity(
            "functional-72", BatteryChemistry.EFB, 72., "Maker", "Model")
        await upsert_battery(self.identity, BatteryLifecycle(), updated_at=1000.)

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH = self.db_before

    async def record(self, evidence, intent=ChargeIntent.NORMAL, at=NOW-1000):
        return await record_service_review(
            self.identity.battery_id, intent=intent,
            recipe_scope="default", evidence=evidence, reviewed_at=at)

    def manual(self, *, danger=True):
        return ServiceReviewEvidence(
            function=FunctionalAssessment.ADEQUATE, history_kind="unknown",
            dangerous_defect=danger,
            function_reference="load:independent",
            defect_reference="inspection:danger" if danger else "inspection:clear",
            ordinary_charge_needed=False,
            charge_need_reference="field:no-charge-needed",
        )

    async def test_pair_updates_existing_current_review_without_erasing_danger(self):
        first = await self.record(self.manual())
        receipt = await append_operator_functional_pair(pair=parsed(), reviewed_at=NOW)
        self.assertGreater(receipt.review_id, first)
        self.assertEqual(receipt.effect, "SUPPORTED")
        self.assertEqual(receipt.function, "ADEQUATE")
        latest = await latest_service_review(self.identity.battery_id)
        self.assertTrue(latest.current)
        self.assertEqual(latest.evidence.functional_comparison, parsed())
        self.assertTrue(latest.evidence.dangerous_defect)
        self.assertEqual(latest.evidence.function, FunctionalAssessment.ADEQUATE)
        self.assertIs(latest.evidence.ordinary_charge_needed, False)
        self.assertEqual(latest.evidence.charge_need_reference, "field:no-charge-needed")
        # Redelivery of exact evidence must not append a second review.
        second = await append_operator_functional_pair(pair=parsed(), reviewed_at=NOW + 1)
        self.assertTrue(second.repeated)
        self.assertEqual(second.review_id, receipt.review_id)
        from application.prestart_service_read_model import load_initial_service_assessment
        from runtime.charge.evidence.service_assessment import ServiceObservation
        assessed = await load_initial_service_assessment(
            battery=self.identity,
            observation=ServiceObservation(12.7,0.,25.,"native","live:sample",True))
        self.assertEqual(assessed.strategy, ServiceStrategy.STOP)
        self.assertEqual(assessed.comparison_effect, "SUPPORTED")

    async def test_special_recovery_review_is_never_rebound_by_pair(self):
        first = await self.record(self.manual(),intent=ChargeIntent.RECOVERY)
        with self.assertRaisesRegex(ValueError,"cannot_repin_special_recovery_review"):
            await append_operator_functional_pair(pair=parsed(),reviewed_at=NOW)
        self.assertEqual((await latest_service_review(
            self.identity.battery_id)).review_id, first)

    async def test_no_prior_review_creates_neutral_non_actuating_record(self):
        receipt=await append_operator_functional_pair(pair=parsed(),reviewed_at=NOW)
        latest=await latest_service_review(self.identity.battery_id)
        self.assertEqual(receipt.review_id, latest.review_id)
        self.assertIsNone(latest.evidence.dangerous_defect)
        self.assertIsNone(latest.evidence.ordinary_charge_needed)
        self.assertIs(latest.evidence.function,FunctionalAssessment.UNKNOWN)

    async def test_stale_battery_revision_does_not_restore_danger_review(self):
        await self.record(self.manual())
        await upsert_battery(self.identity,BatteryLifecycle(),updated_at=2000.)
        await append_operator_functional_pair(pair=parsed(),reviewed_at=NOW)
        latest=await latest_service_review(self.identity.battery_id)
        self.assertIs(latest.evidence.function,FunctionalAssessment.UNKNOWN)
        self.assertIsNone(latest.evidence.dangerous_defect)

    async def test_atomic_latest_revision_prevents_silent_review_supersession(self):
        row=await get_battery(self.identity.battery_id)
        await record_service_review(
            self.identity.battery_id,intent=ChargeIntent.NORMAL,
            recipe_scope="default",evidence=self.manual(),reviewed_at=NOW-20,
            expected_latest_review_id=0,
            expected_battery_snapshot=row.registry_snapshot)
        with self.assertRaisesRegex(ValueError,"latest_review_changed"):
            await record_service_review(
                self.identity.battery_id,intent=ChargeIntent.NORMAL,
                recipe_scope="default",evidence=self.manual(),reviewed_at=NOW-10,
                expected_latest_review_id=0,
                expected_battery_snapshot=row.registry_snapshot)

    async def test_atomic_battery_snapshot_prevents_stale_review_injection(self):
        row=await get_battery(self.identity.battery_id)
        await upsert_battery(self.identity,BatteryLifecycle(),updated_at=2000.)
        with self.assertRaisesRegex(ValueError,"battery_snapshot_changed"):
            await record_service_review(
                self.identity.battery_id,intent=ChargeIntent.NORMAL,
                recipe_scope="default",evidence=self.manual(),reviewed_at=NOW,
                expected_latest_review_id=0,
                expected_battery_snapshot=row.registry_snapshot)
        self.assertIsNone(await latest_service_review(self.identity.battery_id))

    async def test_race_in_operator_pipeline_never_clobbers_other_review(self):
        from battery_registry import get_battery as real_get
        from battery_registry import latest_service_review as real_latest
        from battery_registry import record_service_review as real_record
        class ConcurrentRegistry:
            get_battery = staticmethod(real_get)
            latest_service_review = staticmethod(real_latest)
            async def record_service_review(self, *args, **kwargs):
                await real_record(
                    "functional-72", intent=ChargeIntent.NORMAL,
                    recipe_scope="default", evidence=self_manual,
                    reviewed_at=NOW-1)
                return await real_record(*args, **kwargs)
        self_manual=self.manual()
        with self.assertRaisesRegex(ValueError,"latest_review_changed"):
            await append_operator_functional_pair(
                pair=parsed(), reviewed_at=NOW, registry=ConcurrentRegistry())
        latest=await latest_service_review("functional-72")
        self.assertIsNone(latest.evidence.functional_comparison)
        self.assertTrue(latest.evidence.dangerous_defect)

    async def test_operator_ui_uses_existing_optional_service_assessment_install(self):
        from integrations.service_assessment.module import install
        app=SimpleNamespace(
            router=_Router(), charge_controller=SimpleNamespace(is_active=False),
            _check_chat_and_respond=AsyncMock(return_value=True),
            hass=SimpleNamespace(writes=[]),
        )
        install(app)
        self.assertEqual(len(app.router.handlers),5)
        self.assertIn('battery_program',app.router.handlers)
        install(app)
        self.assertEqual(len(app.router.handlers),5)
        handler=app.router.handlers["_record_functional_pair"]
        response=AsyncMock()
        msg=SimpleNamespace(text="/battery_pair "+INPUT, answer=response)
        from unittest.mock import patch
        with patch("runtime.ui.telegram.functional_pair_route.time.time",
                   return_value=NOW):
            await handler(msg)
        response.assert_awaited_once()
        self.assertIn("SUPPORTED",response.await_args.args[0])
        self.assertEqual(app.hass.writes,[])
        self.assertIsNotNone(await latest_service_review("functional-72"))
        # A second identical Telegram delivery is idempotent.
        response2=AsyncMock()
        with patch("runtime.ui.telegram.functional_pair_route.time.time",
                   return_value=NOW+1):
            await handler(SimpleNamespace(text=msg.text,answer=response2))
        self.assertIn("уже зарегистрировано",response2.await_args.args[0])

    async def test_operator_ui_permission_and_active_session_prevent_record(self):
        from runtime.ui.telegram.functional_pair_route import install_functional_pair_route
        app=SimpleNamespace(
            router=_Router(),charge_controller=SimpleNamespace(is_active=True),
            _check_chat_and_respond=AsyncMock(return_value=True))
        install_functional_pair_route(app)
        handler=app.router.handlers["_record_functional_pair"]
        msg=SimpleNamespace(text="/battery_pair "+INPUT,answer=AsyncMock())
        await handler(msg)
        self.assertIn("сессия активна",msg.answer.await_args.args[0])
        self.assertIsNone(await latest_service_review("functional-72"))
        app._check_chat_and_respond=AsyncMock(return_value=False)
        other=SimpleNamespace(text="/battery_pair "+INPUT,answer=AsyncMock())
        await handler(other)
        other.answer.assert_not_awaited()
        self.assertIsNone(await latest_service_review("functional-72"))

    async def test_invalid_input_fails_without_persistence_or_actuator(self):
        from runtime.ui.telegram.functional_pair_route import install_functional_pair_route
        app=SimpleNamespace(
            router=_Router(), charge_controller=SimpleNamespace(is_active=False),
            _check_chat_and_respond=AsyncMock(return_value=True),
            hass=SimpleNamespace(writes=[]),
        )
        install_functional_pair_route(app)
        handler=app.router.handlers["_record_functional_pair"]
        msg=SimpleNamespace(text="/battery_pair "+INPUT.replace(
            "test:after,yes","test:after,no"),answer=AsyncMock())
        await handler(msg)
        self.assertIn("не записано",msg.answer.await_args.args[0])
        self.assertIsNone(await latest_service_review("functional-72"))
        self.assertEqual(app.hass.writes,[])


    async def test_missing_charge_owner_refuses_to_append_independent_pair(self):
        from runtime.ui.telegram.functional_pair_route import install_functional_pair_route
        app = SimpleNamespace(
            router=_Router(),
            _check_chat_and_respond=AsyncMock(return_value=True),
        )
        install_functional_pair_route(app)
        msg=SimpleNamespace(text="/battery_pair "+INPUT, answer=AsyncMock())
        await app.router.handlers["_record_functional_pair"](msg)
        self.assertIn("Состояние владельца заряда недоступно",
                      msg.answer.await_args.args[0])
        self.assertIsNone(await latest_service_review("functional-72"))
