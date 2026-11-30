"""D08 typed Native review budget authoring, no physical START grant."""
from dataclasses import asdict,replace
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch,AsyncMock
import unittest
import database
from battery_registry import (
    init_battery_registry,upsert_battery,record_service_review,latest_service_review,
)
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary
from application.native_budget_review import record_native_budget_review
from pb_domain import ChargeIntent
from tests.test_d08_p11_review_source import P11ReviewedSourceTests
from tests.test_d08_desulf_p09_workpoint import PIN


class NativePlanReviewTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        fixture=P11ReviewedSourceTests(); fixture.setUp()
        self.stored_record=fixture.record
        self.reviewed=fixture.reviewed
        self.selection=fixture.selection
        self.root=tempfile.TemporaryDirectory()
        self.library=NativeRecipeDraftLibrary(Path(self.root.name)/"native_recipe_drafts")
        self.library.save("reviewed",1,{
            "schema":1,"base_recipe_id":"native_efb_recovery",
            "execution_kind":"native_authority","overrides":PIN,
        })
        await database.close_db()
        self.old=database.DB_PATH
        database.DB_PATH=str(Path(self.root.name)/"reviews.db")
        await init_battery_registry()
        await upsert_battery(self.stored_record.identity,updated_at=100.)
        self.original=await record_service_review(
            "battery",intent=ChargeIntent.RECOVERY,recipe_scope="native:reviewed:1",
            evidence=replace(self.stored_record.evidence,reviewed_budget=None,
                             p11_diagnostic_off_reference=""),reviewed_at=101.)

    async def asyncTearDown(self):
        await database.close_db()
        database.DB_PATH=self.old
        self.root.cleanup()

    async def record(self,**changes):
        args=dict(battery_id="battery",budget_document=json.loads(json.dumps(asdict(self.reviewed))),
                  native_library=self.library,reviewed_at=102.,session_active=False)
        args.update(changes)
        return await record_native_budget_review(**args)

    async def test_real_native_recipe_and_budget_append_only_review_roundtrip(self):
        result=await self.record()
        self.assertGreater(result.review_id,self.original)
        self.assertEqual(result.recipe_digest,self.selection.content_sha256)
        reread=await latest_service_review("battery")
        self.assertEqual(reread.evidence.reviewed_budget,self.reviewed)
        self.assertEqual(reread.evidence.p11_diagnostic_off_reference,"")
        self.assertTrue(reread.current)
        self.assertEqual(reread.review_id,result.review_id)

    async def test_wrong_digest_active_and_partial_budget_are_denied(self):
        source=json.loads(json.dumps(asdict(self.reviewed)))
        for options in (
            dict(session_active=True),dict(session_active=None),
            dict(reviewed_at=101.),
            dict(budget_document={**source,"recipe_digest":"0"*64}),
            dict(budget_document={**source,"phases":[]}),
            dict(budget_document={**source,"mixed":{"unexpected":1}}),
        ):
            with self.subTest(options=options),self.assertRaises((ValueError,TypeError)):
                await self.record(**options)
            self.assertEqual((await latest_service_review("battery")).review_id,
                             self.original)

    async def test_operator_budget_then_p11_reason_two_immutable_revisions(self):
        from application.p11_operator_review import approve_p11_diagnostic_off
        first=await self.record()
        second=await approve_p11_diagnostic_off(
            battery_id="battery",independent_reference="independent:rest-voltage",
            reviewed_at=103.,session_active=False)
        self.assertGreater(second.review_id,first.review_id)
        current=await latest_service_review("battery")
        self.assertEqual(current.review_id,second.review_id)
        self.assertEqual(current.evidence.p11_diagnostic_off_reference,
                         "independent:rest-voltage")
        self.assertEqual(current.evidence.reviewed_budget,self.reviewed)
        # The in-flight recipe/digest is not changed by either review writer.
        self.assertEqual(current.evidence.reviewed_budget.recipe_digest,
                         self.selection.content_sha256)

    async def test_old_session_review_is_superseded_without_START(self):
        first=await self.record()
        self.assertNotEqual(first.review_id,self.original)
        with self.assertRaises(ValueError):
            await self.record(reviewed_at=101.)


class NativePlanTelegramRouteTests(unittest.IsolatedAsyncioTestCase):
    async def test_command_is_read_only_until_application_review_accepts(self):
        from aiogram import Router
        from runtime.ui.telegram.p11_review_route import install_p11_review_route
        from application.native_budget_review import NativeBudgetReviewResult
        catalog=SimpleNamespace(library=SimpleNamespace(root=Path("/synthetic/user_recipes")))
        app=SimpleNamespace(router=Router(),_user_recipe_catalog=catalog,
                            charge_controller=SimpleNamespace(is_active=False),
                            _check_chat_and_respond=AsyncMock(return_value=True))
        install_p11_review_route(app)
        self.assertEqual(len(app.router.message.handlers),2)
        handle=app.router.message.handlers[1].callback
        message=SimpleNamespace(text='/p11_plan battery | {"recipe_digest": "synthetic"}',
                                answer=AsyncMock())
        with patch("application.native_budget_review.record_native_budget_review",
                   new=AsyncMock(return_value=NativeBudgetReviewResult(
                       "battery",9,"digest"))) as service:
            await handle(message)
            self.assertEqual(service.await_args.kwargs["battery_id"],"battery")
            self.assertEqual(service.await_args.kwargs["budget_document"],
                             {"recipe_digest":"synthetic"})
            self.assertEqual(service.await_args.kwargs["session_active"],False)
            self.assertIn("No START/ON/OFF performed",message.answer.await_args.args[0])
            service.reset_mock()
            message.text="/p11_plan battery | invalid-json"
            await handle(message)
            service.assert_not_awaited()


if __name__=="__main__":
    unittest.main()
