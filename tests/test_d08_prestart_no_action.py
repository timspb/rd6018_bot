"""D08/D32: real pre-START no-action and recorded functional assessments."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
import tempfile
import unittest

import database
from battery_registry import (
    init_battery_registry, upsert_battery, record_service_review,
    latest_service_review,
)
from pb_domain import BatteryChemistry, BatteryIdentity, BatteryLifecycle, ChargeIntent
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment, ServiceReviewEvidence, ServiceStrategy,
)
from application.initial_service_assessment_input import parse_initial_service_review
from application.initial_service_assessment_query import query_initial_service_for_operator
from application.start_request import StartRequest
from application.start_preflight import StartPreflightService
from tests.test_start_preflight import _App
from runtime.ui.telegram.service_assessment_view import render_initial_service_assessment


class InitialReviewParsing(unittest.TestCase):
    def test_adequate_and_no_charge_require_independent_references(self):
        battery_id, evidence = parse_initial_service_review(
            "b1 | adequate | no | unknown | measured-function-1 | charge-assessment-1 | -")
        self.assertEqual(battery_id, "b1")
        self.assertEqual(evidence.function, FunctionalAssessment.ADEQUATE)
        self.assertIs(evidence.ordinary_charge_needed, False)
        self.assertEqual(evidence.charge_need_reference, "charge-assessment-1")

    def test_unknown_is_not_intervention(self):
        _, evidence = parse_initial_service_review(
            "b1 | unknown | unknown | unknown | - | - | -")
        self.assertEqual(evidence.function, FunctionalAssessment.UNKNOWN)
        self.assertIsNone(evidence.ordinary_charge_needed)
        self.assertIsNone(evidence.dangerous_defect)

    def test_unsupported_or_unreferenced_answers_rejected(self):
        for text in (
            "b1 | adequate | no | unknown | - | ref | -",
            "b1 | adequate | no | unknown | function-ref | - | -",
            "b1 | unknown | unknown | danger | - | - | -",
            "b1 | adequate | no",
            "b1 | adequate | maybe | unknown | function | ref | -",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_initial_service_review(text)


class RealInitialServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.root = tempfile.TemporaryDirectory()
        self.previous_db = database.DB_PATH
        database.DB_PATH = str(Path(self.root.name) / "assessment.db")
        await init_battery_registry()
        self.identity = BatteryIdentity("b1", BatteryChemistry.AGM, 70., "Maker", "Model")
        await upsert_battery(self.identity, BatteryLifecycle(), updated_at=100.)
        self.app = _App()

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH = self.previous_db
        self.root.cleanup()

    def request(self, *, capacity=70):
        # Production Telegram START conveys the battery ID, not a full identity.
        return StartRequest(
            profile="AGM", capacity_ah=capacity,
            battery_id=self.identity.battery_id, operator="tester",
            intent=ChargeIntent.NORMAL,
        )

    async def record(self, *, function=FunctionalAssessment.ADEQUATE,
                     need=False, danger=None):
        return await record_service_review(
            self.identity.battery_id, intent=ChargeIntent.NORMAL,
            recipe_scope="default",
            evidence=ServiceReviewEvidence(
                function=function,
                history_kind="unknown",
                dangerous_defect=danger,
                function_reference="external-function-1" if function is not FunctionalAssessment.UNKNOWN else "",
                ordinary_charge_needed=need,
                charge_need_reference="independent-charge-need-1" if need is not None else "",
                defect_reference="independent-inspection-1" if danger is not None else ""),
            reviewed_at=101.)

    async def test_use_no_intervention_prevents_start_before_port_write(self):
        await self.record()
        result = await StartPreflightService(self.app).evaluate(self.request())
        self.assertFalse(result.allowed)
        self.assertEqual(result.battery_identity, self.identity)
        self.assertEqual(result.service_assessment.strategy, ServiceStrategy.USE)
        self.assertEqual(result.service_assessment.charge_need_reference, "independent-charge-need-1")
        self.assertIn("service_no_intervention_needed", result.reasons)
        self.assertEqual(self.app.hass.writes, [])
        shown = await query_initial_service_for_operator(
            app=self.app, battery_id=self.identity.battery_id)
        self.assertEqual(shown.strategy, ServiceStrategy.USE)
        text = render_initial_service_assessment(self.identity.battery_id, shown)
        self.assertIn("без вмешательства", text)
        self.assertIn("independent-charge-need-1", text)
        self.assertIn("не измерение SOC/SOH/CCA", text)

    async def test_normal_charge_needed_is_advisory_and_existing_start_works(self):
        await self.record(function=FunctionalAssessment.INSUFFICIENT, need=True)
        result = await StartPreflightService(self.app).evaluate(self.request())
        self.assertTrue(result.allowed)
        self.assertEqual(result.service_assessment.strategy, ServiceStrategy.ORDINARY_CHARGE)
        self.assertEqual(result.battery_identity, self.identity)
        self.assertEqual(self.app.hass.writes, [])

    async def test_current_independent_danger_denies_start(self):
        await self.record(function=FunctionalAssessment.UNKNOWN, need=None, danger=True)
        result = await StartPreflightService(self.app).evaluate(self.request())
        self.assertFalse(result.allowed)
        self.assertEqual(result.service_assessment.strategy, ServiceStrategy.STOP)
        self.assertIn("service_independent_defect_stop", result.reasons)
        self.assertEqual(self.app.hass.writes, [])

    async def test_supersession_discards_no_action_and_preserves_legacy_start(self):
        await self.record()
        await upsert_battery(self.identity, BatteryLifecycle(), updated_at=102.)
        result = await StartPreflightService(self.app).evaluate(self.request())
        self.assertTrue(result.allowed)
        self.assertEqual(result.service_assessment.strategy, ServiceStrategy.OBSERVE)
        self.assertIn("stale_or_mismatched_review_not_used", result.service_assessment.reasons)
        self.assertEqual(self.app.hass.writes, [])

    async def test_conflicting_catalog_capacity_rejects_before_output(self):
        with self.assertRaisesRegex(ValueError, "stored battery identity conflicts"):
            await StartPreflightService(self.app).evaluate(self.request(capacity=71))
        self.assertEqual(self.app.hass.writes, [])

    async def test_recorded_external_review_roundtrip(self):
        row_id = await self.record()
        stored = await latest_service_review(self.identity.battery_id)
        self.assertEqual(stored.review_id, row_id)
        self.assertEqual(stored.intent, ChargeIntent.NORMAL)
        self.assertIs(stored.evidence.ordinary_charge_needed, False)
        self.assertTrue(stored.current)
        self.assertEqual(stored.evidence.function_reference, "external-function-1")

    async def test_no_record_preserves_existing_normal_start(self):
        result = await StartPreflightService(self.app).evaluate(self.request())
        self.assertTrue(result.allowed)
        self.assertEqual(result.service_assessment.strategy, ServiceStrategy.OBSERVE)

    async def test_unknown_observation_never_invents_no_charge(self):
        await self.record(function=FunctionalAssessment.UNKNOWN, need=None)
        result = await StartPreflightService(self.app).evaluate(self.request())
        self.assertEqual(result.service_assessment.strategy, ServiceStrategy.OBSERVE)
        self.assertTrue(result.allowed)


class _Router:
    def __init__(self):
        self.handlers = {}

    def message(self, *filters):
        def register(func):
            self.handlers[func.__name__] = func
            return func
        return register


class TelegramInitialReviewTests(RealInitialServiceTests):
    async def test_operator_review_record_and_query_are_non_actuating(self):
        from runtime.ui.telegram.initial_service_assessment_route import (
            install_initial_service_assessment_route,
        )
        self.app.router = _Router()
        self.app._check_chat_and_respond = AsyncMock(return_value=True)
        install_initial_service_assessment_route(self.app)
        self.assertEqual(len(self.app.router.handlers), 3)
        install_initial_service_assessment_route(self.app)
        self.assertEqual(len(self.app.router.handlers), 3)
        record_msg = SimpleNamespace(
            text="/service_assess b1 | adequate | no | unknown | function-ref | charge-ref | -",
            from_user=SimpleNamespace(id=123), answer=AsyncMock())
        await self.app.router.handlers["_record_initial_service"](record_msg)
        record_msg.answer.assert_awaited_once()
        self.assertEqual(self.app.hass.writes, [])
        show_msg = SimpleNamespace(
            text="/battery_assess b1",
            from_user=SimpleNamespace(id=123), answer=AsyncMock())
        await self.app.router.handlers["_show_initial_service"](show_msg)
        html = show_msg.answer.await_args.args[0]
        self.assertIn("Эксплуатация без вмешательства", html)
        self.assertIn("charge-ref", html)
        self.assertEqual(self.app.hass.writes, [])


class OptionalServiceAssessmentModuleTests(unittest.TestCase):
    def test_disabled_operator_plugin_does_not_change_core_service(self):
        import os
        from unittest.mock import patch
        from runtime.optional_modules import ModuleManager
        with patch.dict(os.environ, {"RD6018_MODULE_SERVICE_ASSESSMENT": "0"}):
            manager = ModuleManager()
            app = SimpleNamespace(router=_Router())
            self.assertEqual(manager.status("service_assessment"), "disabled")
            self.assertFalse(manager.install("service_assessment", app))
            self.assertFalse(manager.installed("service_assessment"))
            self.assertEqual(app.router.handlers, {})

    def test_enabled_operator_plugin_installs_only_once(self):
        import os
        from unittest.mock import patch
        from runtime.optional_modules import ModuleManager
        with patch.dict(os.environ, {"RD6018_MODULE_SERVICE_ASSESSMENT": "1"}):
            manager = ModuleManager()
            app = SimpleNamespace(router=_Router())
            self.assertTrue(manager.install("service_assessment", app))
            self.assertTrue(manager.installed("service_assessment"))
            self.assertEqual(len(app.router.handlers), 5)
            self.assertIn("_record_functional_pair", app.router.handlers)
            self.assertIn("battery_program", app.router.handlers)
            self.assertTrue(manager.install("service_assessment", app))
            self.assertEqual(len(app.router.handlers), 5)
