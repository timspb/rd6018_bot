"""D18 S04 functional acceptance: ordinary charge without compulsory C20 test.

Tests invoke the *existing* battery registry, START preflight and optional
Telegram router, not a second persistence/actuation owner. All measurements
and operator evidence here are synthetic; no real electrical operations.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import tempfile
import unittest

import database
from battery_registry import (
    init_battery_registry, upsert_battery, latest_service_review,
    record_service_review, get_battery,
)
from pb_domain import (
    BatteryChemistry, BatteryIdentity, BatteryLifecycle, ChargeIntent,
)
from runtime.charge.evidence.service_assessment import (
    FunctionalAssessment, ServiceReviewEvidence, ServiceObservation,
    ServiceStrategy, assess_initial_service,
)
from application.service_charge_need_record import update_charge_need
from application.start_preflight import StartPreflightService
from application.start_request import StartRequest
from application.prestart_service_read_model import load_initial_service_assessment
from tests.test_start_preflight import _App


class D18NormalChargePriorityTests(unittest.TestCase):
    def setUp(self):
        self.battery = BatteryIdentity(
            "synthetic:72", BatteryChemistry.EFB, 72, "maker", "model")
        self.live = ServiceObservation(
            12.3, 0., 23., "esp_native_api", "current-native", True)

    def evaluate(self, **changes):
        kwargs = dict(
            battery=self.battery, observation=self.live,
            function=FunctionalAssessment.UNKNOWN,
        )
        return assess_initial_service(**(kwargs | changes))

    def test_documented_need_precedes_unknown_function_d18_s04(self):
        report = self.evaluate(ordinary_charge_needed=True)
        self.assertIs(report.strategy, ServiceStrategy.ORDINARY_CHARGE)
        self.assertIn("independent_charge_need", report.reasons)
        self.assertNotIn("function_assessed", report.facts)
        self.assertEqual(report.hypotheses, ())
        self.assertEqual(report.observation, self.live)

    def test_danger_and_stale_evidence_still_take_priority(self):
        report = self.evaluate(
            ordinary_charge_needed=True, dangerous_defect=True,
            defect_reference="operator:observed-external-damage")
        self.assertIs(report.strategy, ServiceStrategy.STOP)
        stale = self.evaluate(
            observation=replace(self.live, fresh=False),
            ordinary_charge_needed=True)
        self.assertIs(stale.strategy, ServiceStrategy.OBSERVE)
        self.assertIn("observation_not_fresh", stale.reasons)

    def test_no_need_without_functional_proof_does_not_claim_use(self):
        report = self.evaluate(ordinary_charge_needed=False)
        self.assertIs(report.strategy, ServiceStrategy.OBSERVE)
        self.assertEqual(report.comparison_effect, "UNKNOWN")

    def test_prior_adequate_function_and_explicit_need_can_still_need_charge(self):
        report = self.evaluate(
            function=FunctionalAssessment.ADEQUATE,
            function_reference="independent:field-use",
            ordinary_charge_needed=True)
        self.assertIs(report.strategy, ServiceStrategy.ORDINARY_CHARGE)
        not_needed = self.evaluate(
            function=FunctionalAssessment.ADEQUATE,
            function_reference="independent:field-use",
            ordinary_charge_needed=False)
        self.assertIs(not_needed.strategy, ServiceStrategy.USE)

    def test_unknown_without_need_does_not_create_lab_requirement(self):
        report = self.evaluate()
        self.assertIs(report.strategy, ServiceStrategy.OBSERVE)
        self.assertIn("function_unknown_without_admitted_diagnostic",
                      report.reasons)
        self.assertFalse(any("desulf" in x for x in report.reasons))


class D18ServiceRecordAndStartTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await database.close_db()
        self.temp = tempfile.TemporaryDirectory()
        self.before = database.DB_PATH
        database.DB_PATH = str(Path(self.temp.name) / "battery.sqlite")
        await init_battery_registry()
        self.battery = BatteryIdentity(
            "service72", BatteryChemistry.AGM, 72., "maker", "model")
        await upsert_battery(
            self.battery, BatteryLifecycle(), updated_at=100.)
        self.app = _App()

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH = self.before
        self.temp.cleanup()

    def request(self):
        return StartRequest(
            profile="AGM", capacity_ah=72., battery_id=self.battery.battery_id,
            operator="test", intent=ChargeIntent.NORMAL,
        )

    async def record(self, needed=True, *, reference="operator_message:8:42"):
        return await update_charge_need(
            battery_id=self.battery.battery_id, need=needed,
            source_reference=reference, reviewed_at=200.)

    async def test_actual_registry_preflight_unknown_function_and_charge_need(self):
        rec = await self.record()
        self.assertFalse(rec.repeated)
        review = await latest_service_review(self.battery.battery_id)
        self.assertEqual(review.review_id, rec.review_id)
        self.assertIs(review.evidence.function, FunctionalAssessment.UNKNOWN)
        self.assertIs(review.evidence.ordinary_charge_needed, True)
        self.assertEqual(review.evidence.charge_need_reference,
                         "operator_message:8:42")
        start = await StartPreflightService(self.app).evaluate(self.request())
        self.assertTrue(start.allowed, start.reasons)
        self.assertIs(start.service_assessment.strategy,
                      ServiceStrategy.ORDINARY_CHARGE)
        self.assertEqual(self.app.hass.writes, [])

    async def test_repeat_same_decision_does_not_churn_review(self):
        one = await self.record()
        two = await update_charge_need(
            battery_id=self.battery.battery_id, need=True,
            source_reference="operator_message:8:43", reviewed_at=201.)
        self.assertTrue(two.repeated)
        self.assertEqual(one.review_id, two.review_id)
        self.assertEqual(two.reference, one.reference)

    async def test_negative_need_does_not_block_start_without_function(self):
        await self.record(False)
        start = await StartPreflightService(self.app).evaluate(self.request())
        self.assertTrue(start.allowed, start.reasons)
        self.assertIs(start.service_assessment.strategy, ServiceStrategy.OBSERVE)
        self.assertEqual(self.app.hass.writes, [])

    async def test_preserves_existing_function_and_danger_on_update(self):
        await record_service_review(
            self.battery.battery_id, intent=ChargeIntent.NORMAL,
            recipe_scope="default", reviewed_at=150.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.INSUFFICIENT,
                history_kind="confirmed_loss",
                dangerous_defect=True,
                function_reference="field:independent-load",
                history_reference="history:verified",
                defect_reference="inspection:damaged-case"))
        await self.record(True)
        current = await latest_service_review(self.battery.battery_id)
        self.assertTrue(current.evidence.dangerous_defect)
        self.assertEqual(current.evidence.function_reference,
                         "field:independent-load")
        self.assertEqual(current.evidence.history_reference,
                         "history:verified")
        start = await StartPreflightService(self.app).evaluate(self.request())
        self.assertFalse(start.allowed)
        self.assertIs(start.service_assessment.strategy, ServiceStrategy.STOP)
        self.assertEqual(self.app.hass.writes, [])

    async def test_refuses_to_repin_special_recovery_record(self):
        await record_service_review(
            self.battery.battery_id, intent=ChargeIntent.RECOVERY,
            recipe_scope="default", reviewed_at=150.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="unknown", dangerous_defect=None))
        with self.assertRaisesRegex(ValueError, "cannot_be_replaced"):
            await self.record(True)

    async def test_changed_battery_revision_discards_outdated_review_evidence(self):
        await record_service_review(
            self.battery.battery_id, intent=ChargeIntent.NORMAL,
            recipe_scope="default", reviewed_at=150.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.ADEQUATE,
                history_kind="unknown", dangerous_defect=True,
                function_reference="external:old",
                defect_reference="inspection:old"))
        await upsert_battery(self.battery, BatteryLifecycle(), updated_at=175.)
        receipt = await self.record(True)
        current = await latest_service_review(self.battery.battery_id)
        self.assertEqual(receipt.review_id, current.review_id)
        self.assertIs(current.evidence.function, FunctionalAssessment.UNKNOWN)
        self.assertIsNone(current.evidence.dangerous_defect)

    async def test_invalid_evidence_cannot_be_written(self):
        for need in (1, "yes", False):
            ref = "" if need is False else "operator_message:8:42"
            with self.subTest(need=need):
                if need is False:
                    with self.assertRaises(ValueError):
                        await self.record(need, reference=ref)
                else:
                    with self.assertRaises(ValueError):
                        await self.record(need)
        with self.assertRaises(KeyError):
            await update_charge_need(
                battery_id="absent", need=True,
                source_reference="operator_message:8:1", reviewed_at=201.)


class _Router:
    def __init__(self):
        self.handlers = {}
    def message(self, *unused):
        def register(fn):
            self.handlers[fn.__name__] = fn
            return fn
        return register


class D18ShortTelegramEntryTests(D18ServiceRecordAndStartTests):
    async def test_short_command_with_explicit_id_writes_only_registry(self):
        from runtime.ui.telegram.initial_service_assessment_route import (
            install_initial_service_assessment_route,
        )
        app=self.app
        app.router=_Router()
        app._check_chat_and_respond=AsyncMock(return_value=True)
        install_initial_service_assessment_route(app)
        self.assertEqual(len(app.router.handlers), 3)
        msg=SimpleNamespace(
            text="/battery_need service72 да",
            from_user=SimpleNamespace(id=17),
            chat=SimpleNamespace(id=188),
            message_id=42, answer=AsyncMock())
        await app.router.handlers["_record_charge_need"](msg)
        msg.answer.assert_awaited_once()
        current=await latest_service_review("service72")
        self.assertTrue(current.evidence.ordinary_charge_needed)
        self.assertEqual(current.evidence.charge_need_reference,
                         "operator_message:188:42")
        self.assertEqual(self.app.hass.writes, [])

    async def test_short_command_uses_existing_battery_selection(self):
        from runtime.ui.telegram.initial_service_assessment_route import (
            install_initial_service_assessment_route,
        )
        from runtime.ui.telegram.battery_selection import selected_battery_for_user
        app=self.app
        app.router=_Router()
        app._check_chat_and_respond=AsyncMock(return_value=True)
        install_initial_service_assessment_route(app)
        rec=await get_battery("service72")
        msg=SimpleNamespace(
            text="/battery_need yes", from_user=SimpleNamespace(id=17),
            chat=SimpleNamespace(id=188), message_id=55, answer=AsyncMock())
        with patch("runtime.ui.telegram.battery_selection.selected_battery_for_user",
                   return_value=rec):
            await app.router.handlers["_record_charge_need"](msg)
        self.assertTrue((await latest_service_review(
            "service72")).evidence.ordinary_charge_needed)

    async def test_missing_selected_battery_or_message_identity_refused(self):
        from runtime.ui.telegram.initial_service_assessment_route import (
            install_initial_service_assessment_route,
        )
        app=self.app
        app.router=_Router()
        app._check_chat_and_respond=AsyncMock(return_value=True)
        install_initial_service_assessment_route(app)
        msg=SimpleNamespace(
            text="/battery_need да", from_user=SimpleNamespace(id=17),
            chat=SimpleNamespace(id=188), message_id=42, answer=AsyncMock())
        with patch("runtime.ui.telegram.battery_selection.selected_battery_for_user",
                   return_value=None):
            await app.router.handlers["_record_charge_need"](msg)
        self.assertIsNone(await latest_service_review("service72"))
        msg.text="/battery_need service72 да"
        msg.message_id=None
        await app.router.handlers["_record_charge_need"](msg)
        self.assertIsNone(await latest_service_review("service72"))

    async def test_auth_checked_before_registry_write(self):
        from runtime.ui.telegram.initial_service_assessment_route import (
            install_initial_service_assessment_route,
        )
        app=self.app
        app.router=_Router()
        app._check_chat_and_respond=AsyncMock(return_value=False)
        install_initial_service_assessment_route(app)
        msg=SimpleNamespace(
            text="/battery_need service72 да", from_user=SimpleNamespace(id=17),
            chat=SimpleNamespace(id=188),message_id=45,answer=AsyncMock())
        await app.router.handlers["_record_charge_need"](msg)
        self.assertIsNone(await latest_service_review("service72"))
        msg.answer.assert_not_awaited()


class D18SerializedStartRecheckTests(D18ServiceRecordAndStartTests):
    """The *actual* existing START owner must recheck after GUI preflight.

    Without this, a current USE or danger review written between operator
    preview and physical START could be bypassed by the older V2 owner.
    """

    async def _direct_start(self):
        from tests.test_start_transaction_service import FakeApp, FakeMessage
        from runtime.safety.output_policy import EnableResult
        from pb_domain import BatteryCondition
        from application.start_transaction_service import start_profile_transactional_result
        physical = FakeApp(EnableResult(enabled=True))
        msg = FakeMessage()
        pending = SimpleNamespace(
            profile="AGM", capacity_ah=72.,
            battery_id=self.battery.battery_id,
            condition=BatteryCondition.UNKNOWN,
            intent=ChargeIntent.NORMAL,
        )
        with patch(
            "application.start_transaction_service.get_or_create_execution_port",
            return_value=physical.execution_port,
        ):
            outcome = await start_profile_transactional_result(
                physical, msg, pending)
        return outcome, physical, msg

    async def test_current_use_record_denies_real_owner_without_pending_or_io(self):
        await record_service_review(
            self.battery.battery_id, intent=ChargeIntent.NORMAL,
            recipe_scope="default", reviewed_at=150.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.ADEQUATE,
                history_kind="unknown", dangerous_defect=None,
                function_reference="field:passed",
                ordinary_charge_needed=False,
                charge_need_reference="field:no-charge"))
        outcome, physical, message = await self._direct_start()
        self.assertFalse(outcome.started)
        self.assertEqual(outcome.reason, "service_no_intervention_needed")
        self.assertEqual(outcome.persistence_status.value, "NOT_ATTEMPTED")
        self.assertIsNone(physical.hass.enable_kwargs)
        self.assertEqual(physical.execution_port.off_calls, 0)
        self.assertEqual(physical.charge_controller.start_calls, 0)
        self.assertEqual(physical.hass.live_read_calls, 1)

    async def test_current_danger_record_denies_real_owner_without_output(self):
        await record_service_review(
            self.battery.battery_id, intent=ChargeIntent.NORMAL,
            recipe_scope="default", reviewed_at=150.,
            evidence=ServiceReviewEvidence(
                function=FunctionalAssessment.UNKNOWN,
                history_kind="unknown", dangerous_defect=True,
                defect_reference="independent:damaged-case"))
        outcome, physical, _ = await self._direct_start()
        self.assertFalse(outcome.started)
        self.assertEqual(outcome.reason, "service_independent_defect_stop")
        self.assertEqual(outcome.persistence_status.value, "NOT_ATTEMPTED")
        self.assertIsNone(physical.hass.enable_kwargs)
        self.assertEqual(physical.charge_controller.start_calls, 0)


class D18OptionalCommandSurfaceTests(unittest.TestCase):
    def test_menu_and_help_show_only_installed_optional_service(self):
        import asyncio
        import os
        from telegram.runtime import configure_commands
        from runtime.ui.components.help import render_help_body

        class Bot:
            def __init__(self):
                self.commands = []
            async def set_my_commands(self, commands):
                self.commands = commands

        for enabled in (True, False):
            with self.subTest(enabled=enabled):
                bot = Bot()
                with patch.dict(os.environ, {
                    "RD6018_MODULE_SERVICE_ASSESSMENT": "1" if enabled else "0",
                }):
                    asyncio.run(configure_commands(SimpleNamespace(bot=bot)))
                    names = {command.command for command in bot.commands}
                    help_text = render_help_body()
                    for command in ("battery_need", "battery_assess"):
                        self.assertEqual(command in names, enabled)
                        self.assertEqual("/" + command in help_text, enabled)
                self.assertIn("start", names)
                self.assertIn("off", names)
