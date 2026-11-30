"""P11 operator editing stays in existing registry, never the RD actuator."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import database
from battery_registry import (
    init_battery_registry, upsert_battery, record_service_review,
    latest_service_review,
)
from pb_domain import ChargeIntent
from application.p11_operator_review import approve_p11_diagnostic_off
from tests.test_d08_p11_review_source import P11ReviewedSourceTests


class OperatorReviewTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        fixture = P11ReviewedSourceTests()
        fixture.setUp()
        self.record = fixture.record
        self.root = tempfile.TemporaryDirectory()
        await database.close_db()
        self.old = database.DB_PATH
        database.DB_PATH = str(Path(self.root.name) / "review.db")
        await init_battery_registry()
        await upsert_battery(self.record.identity, updated_at=100.)
        self.original = await record_service_review(
            "battery", intent=ChargeIntent.RECOVERY,
            recipe_scope="native:reviewed:1",
            evidence=replace(self.record.evidence,p11_diagnostic_off_reference=""),
            reviewed_at=101.)

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH = self.old
        self.root.cleanup()

    async def approve(self, **kw):
        args=dict(battery_id="battery",independent_reference="independent:rest-voltage",
                  reviewed_at=102.,session_active=False)
        args.update(kw)
        return await approve_p11_diagnostic_off(**args)

    async def test_real_append_only_revision_preserves_budget_and_supersedes(self):
        result=await self.approve()
        self.assertGreater(result.review_id,self.original)
        record=await latest_service_review("battery")
        self.assertEqual(record.review_id,result.review_id)
        self.assertTrue(record.current)
        self.assertEqual(record.evidence.p11_diagnostic_off_reference,
                         "independent:rest-voltage")
        self.assertEqual(record.evidence.reviewed_budget,
                         self.record.evidence.reviewed_budget)
        self.assertEqual(record.evidence.desulfation_domain,
                         self.record.evidence.desulfation_domain)
        with self.assertRaisesRegex(ValueError,"already_recorded"):
            await self.approve(reviewed_at=103.)

    async def test_active_session_and_missing_independent_evidence_do_not_write(self):
        for options in (dict(session_active=True),dict(session_active=None),
                        dict(independent_reference=""),dict(independent_reference="a|b"),
                        dict(independent_reference="a\nb"),dict(reviewed_at=float("nan")),
                        dict(reviewed_at=101.)):
            with self.subTest(options=options),self.assertRaises(ValueError):
                await self.approve(**options)
            self.assertEqual((await latest_service_review("battery")).review_id,
                             self.original)

    async def test_unreviewed_budget_and_stale_review_refused(self):
        record=await latest_service_review("battery")
        await record_service_review("battery",intent=ChargeIntent.RECOVERY,
            recipe_scope=record.recipe_scope,
            evidence=replace(record.evidence,reviewed_budget=None),
            reviewed_at=105.)
        with self.assertRaisesRegex(ValueError,"complete_native_budget"):
            await self.approve(reviewed_at=106.)

    async def test_conflicting_operator_review_cannot_overwrite_latest(self):
        from application import p11_operator_review
        actual = record_service_review
        async def conflicting_write(*a,**kw):
            current=await latest_service_review("battery")
            await actual("battery",intent=current.intent,
                recipe_scope=current.recipe_scope,evidence=current.evidence,
                reviewed_at=102.5)
            return await actual(*a,**kw)
        with patch.object(__import__("battery_registry"),"record_service_review",
                          side_effect=conflicting_write):
            with self.assertRaisesRegex(ValueError,"preimage_or_latest_review_changed"):
                await self.approve()
        review=await latest_service_review("battery")
        self.assertEqual(review.evidence.p11_diagnostic_off_reference,"")


class TelegramP11ReviewRouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_route_attaches_and_never_acts_on_hardware(self):
        from aiogram import Router
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from runtime.ui.telegram.p11_review_route import install_p11_review_route
        from application.p11_operator_review import P11OperatorReviewResult
        app=SimpleNamespace(
            router=Router(),charge_controller=SimpleNamespace(is_active=False),
            _check_chat_and_respond=AsyncMock(return_value=True),
        )
        install_p11_review_route(app)
        install_p11_review_route(app)
        self.assertEqual(len(app.router.message.handlers),2)
        handler=app.router.message.handlers[0].callback
        message=SimpleNamespace(
            text="/p11_review battery | independent:load-data",
            answer=AsyncMock(),
        )
        with patch("runtime.ui.telegram.p11_review_route.approve_p11_diagnostic_off",
                   new=AsyncMock(return_value=P11OperatorReviewResult(
                       "battery",7,"independent:load-data"))) as service:
            await handler(message)
            self.assertEqual(service.await_args.kwargs["battery_id"],"battery")
            self.assertEqual(service.await_args.kwargs["session_active"],False)
            self.assertIn("No START/ON/OFF performed",
                          message.answer.await_args.args[0])
            app.charge_controller.is_active=True
            await handler(message)
            self.assertEqual(service.await_args.kwargs["session_active"],True)
            message.text="/p11_review battery"
            service.reset_mock()
            await handler(message)
            service.assert_not_awaited()
        self.assertFalse(hasattr(app,"execution_port"))


if __name__ == "__main__":
    unittest.main()
