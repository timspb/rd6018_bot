"""Selected-battery operator service menu through installed Telegram handlers."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch

from pb_domain import BatteryIdentity,BatteryChemistry
from runtime.charge.evidence.service_assessment import (
    ServiceAssessment,ServiceStrategy,AssessmentConfidence,ServiceObservation,
)
from runtime.ui.telegram.battery_selection import _selected_battery
from application.service_program_preview import GOALS,preview_service_program
from runtime.ui.telegram.service_program_route import install_service_program_route


class Router:
    def __init__(self):
        self.handlers={}
        self.callbacks={}
    def message(self,*filters):
        def register(fn):
            self.handlers[fn.__name__]=fn
            return fn
        return register
    def callback_query(self,*filters):
        def register(fn):
            self.callbacks[fn.__name__]=fn
            return fn
        return register


class ServiceProgramTelegramTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app=SimpleNamespace(router=Router(),
                                 _check_chat_and_respond=AsyncMock(return_value=True))
        self.identity=BatteryIdentity("synthetic:service",BatteryChemistry.EFB,
                                     72.,"Synthetic","EFB")
        self.rec=SimpleNamespace(identity=self.identity)
        self.old=_selected_battery.get(32954)
        _selected_battery[32954]=self.rec
        self.assessment=ServiceAssessment(
            ServiceStrategy.ORDINARY_CHARGE,("voltage_observed",),(),
            AssessmentConfidence.MEDIUM,("ordinary_charge_needed",),
            ServiceObservation(12.4,0.,25.,"synthetic-live","synthetic:telemetry",True))
        install_service_program_route(self.app)

    async def asyncTearDown(self):
        if self.old is None:
            _selected_battery.pop(32954,None)
        else:
            _selected_battery[32954]=self.old

    def test_composed_normal_uses_exact_native_catalog_not_new_charge_owner(self):
        from runtime.charge.programs.native_recipe_catalog import get_native_recipe
        plan=preview_service_program(self.identity,self.assessment,"normal")
        self.assertEqual(plan.recipe_id,get_native_recipe("native_efb_normal").recipe_id)
        self.assertEqual(plan.stage_names,("INITIAL_DIAGNOSTICS","CHARGE_REVIEW"))
        self.assertFalse(plan.physical_start_authorized)
        for goal in GOALS:
            with self.subTest(goal=goal):
                item=preview_service_program(self.identity,self.assessment,goal)
                self.assertFalse(item.physical_start_authorized)
        capacity=preview_service_program(self.identity,self.assessment,"capacity")
        self.assertIn("MODEL_FULL_CHARGE",capacity.stage_names)
        self.assertIsNone(capacity.recipe_id)
        self.assertEqual(capacity.status,"PHYSICAL_BW_METHOD_HOLD")

    def test_danger_does_not_propose_native_start(self):
        danger=ServiceAssessment(
            ServiceStrategy.STOP,(),(),AssessmentConfidence.HIGH,
            ("dangerous_defect",),self.assessment.observation)
        for goal in ("normal","recovery","conditioning"):
            with self.subTest(goal=goal):
                plan=preview_service_program(self.identity,danger,goal)
                self.assertIsNone(plan.recipe_id)
                self.assertEqual(plan.status,"SAFETY_REVIEW")

    async def test_real_command_and_button_use_selection_without_identifiers(self):
        msg=SimpleNamespace(text="/battery_program",
            from_user=SimpleNamespace(id=32954),answer=AsyncMock())
        await self.app.router.handlers["battery_program"](msg)
        self.assertIn("Выберите цель",msg.answer.await_args.args[0])
        self.assertEqual(len(msg.answer.await_args.kwargs["reply_markup"].inline_keyboard),
                         len(GOALS))
        with patch("runtime.ui.telegram.service_program_route.query_initial_service_for_operator",
                   new=AsyncMock(return_value=self.assessment)):
            msg.answer.reset_mock()
            msg.text="/battery_program normal"
            await self.app.router.handlers["battery_program"](msg)
            self.assertIn("native_efb_normal",msg.answer.await_args.args[0])
            self.assertIn("INITIAL_DIAGNOSTICS",msg.answer.await_args.args[0])
            cb=SimpleNamespace(data="battery_service:capacity",
                from_user=SimpleNamespace(id=32954),answer=AsyncMock(),
                message=SimpleNamespace(answer=AsyncMock()))
            await self.app.router.callbacks["battery_program_choice"](cb)
            cb.answer.assert_awaited_once()
            self.assertIn("PHYSICAL_BW_METHOD_HOLD",
                          cb.message.answer.await_args.args[0])
            self.assertNotIn("START authorized",cb.message.answer.await_args.args[0])

    async def test_no_selected_battery_does_not_request_raw_ids(self):
        msg=SimpleNamespace(text="/battery_program normal",
            from_user=SimpleNamespace(id=321),answer=AsyncMock())
        await self.app.router.handlers["battery_program"](msg)
        self.assertIn("выберите АКБ",msg.answer.await_args.args[0])
        self.app._check_chat_and_respond=AsyncMock(return_value=False)
        msg.answer.reset_mock()
        await self.app.router.handlers["battery_program"](msg)
        msg.answer.assert_not_awaited()
