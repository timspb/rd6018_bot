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
        for goal in ("recovery","conditioning"):
            blocked=preview_service_program(self.identity,self.assessment,goal)
            self.assertIsNone(blocked.recipe_id)
            self.assertEqual(blocked.status,"RECOVERY_METHOD_REVIEW_REQUIRED")
            self.assertEqual(blocked.stage_names,("INITIAL_DIAGNOSTICS",))
        unknown=ServiceAssessment(
            ServiceStrategy.OBSERVE,(),(),AssessmentConfidence.LOW,(),
            self.assessment.observation)
        reviewed=preview_service_program(self.identity,unknown,"normal")
        # Ordinary model charging can normalize an unknown SOC. Its existing
        # physical preflight remains mandatory; no treatment proof is made.
        self.assertEqual(reviewed.recipe_id,"native_efb_normal")
        self.assertEqual(reviewed.stage_names,(
            "INITIAL_DIAGNOSTICS","CHARGE_REVIEW"))
        self.assertEqual(reviewed.status,"CHARGE_NEED_REVIEW_REQUIRED")
        self.assertFalse(reviewed.physical_start_authorized)
        no_service=ServiceAssessment(
            ServiceStrategy.USE,(),(),AssessmentConfidence.MEDIUM,(),
            self.assessment.observation)
        declined=preview_service_program(self.identity,no_service,"normal")
        self.assertIsNone(declined.recipe_id)
        self.assertEqual(declined.status,"CHARGE_NOT_INDICATED")

    def test_danger_does_not_propose_native_start(self):
        danger=ServiceAssessment(
            ServiceStrategy.STOP,(),(),AssessmentConfidence.HIGH,
            ("dangerous_defect",),self.assessment.observation)
        for goal in GOALS:
            with self.subTest(goal=goal):
                plan=preview_service_program(self.identity,danger,goal)
                self.assertIsNone(plan.recipe_id)
                self.assertEqual(plan.status,"SAFETY_REVIEW")

    def test_service_card_has_real_lines_not_literal_escape_characters(self):
        from runtime.ui.telegram.service_program_view import (
            format_service_program_preview,
        )
        report=format_service_program_preview(
            preview_service_program(self.identity,self.assessment,"normal"),
            self.assessment)
        self.assertIn(chr(10),report)
        self.assertNotIn(chr(92)+"n",report)
        self.assertNotIn("INITIAL_DIAGNOSTICS",report)
        self.assertNotIn("METHOD_REVIEW_REQUIRED",report)
        self.assertIn("native_efb_normal",report)

    def test_only_diagnostically_supported_goal_continues_to_existing_wizard(self):
        from runtime.ui.telegram.service_program_route import service_goal_markup
        for goal,strategy,expected in (
            ("normal","ORDINARY_CHARGE","v2_bat_intent_normal"),
            ("normal","OBSERVE","v2_bat_intent_normal"),
            ("normal","DIAGNOSTIC","v2_bat_intent_normal"),
            ("normal","USE",None),
            ("normal","UNKNOWN",None),
            ("normal","STOP",None),
            ("recovery","RECOVERY_REVIEW",None),
            ("recovery","ORDINARY_CHARGE",None),
            ("conditioning","RECOVERY_REVIEW",None),
            ("capacity","RECOVERY_REVIEW",None),
            ("capacity","OBSERVE","v2_bat_intent_normal"),
            ("capacity","ORDINARY_CHARGE","v2_bat_intent_normal"),
            ("capacity","STOP",None),
            ("capacity","USE",None),
            ("diagnostic","DIAGNOSTIC",None),
        ):
            with self.subTest(goal=goal,strategy=strategy):
                markup=service_goal_markup(chosen_goal=goal,
                                           assessment_strategy=strategy)
                callbacks=[button.callback_data
                    for row in markup.inline_keyboard for button in row]
                # All five goals remain available for selecting an objective.
                self.assertEqual(callbacks[:len(GOALS)],
                                 ["battery_service:"+g for g in GOALS])
                self.assertEqual(
                    [c for c in callbacks if c.startswith("v2_bat_intent_")],
                    [expected] if expected else [])
                self.assertNotIn("v2_battery_start",callbacks)
                self.assertNotIn("v2_quick_start",callbacks)

    def test_recovery_wizard_requires_actual_composed_reviewed_method(self):
        from dataclasses import replace
        from runtime.ui.telegram.service_program_route import service_goal_markup
        review=replace(self.assessment,strategy=ServiceStrategy.RECOVERY_REVIEW,
                       recovery_method_reference="reviewed:method-from-registry")
        for goal in ("recovery","conditioning"):
            with self.subTest(goal=goal):
                preview=preview_service_program(self.identity,review,goal)
                self.assertEqual(preview.status,"METHOD_REVIEW_REQUIRED")
                self.assertEqual(preview.stage_names,(
                    "INITIAL_DIAGNOSTICS","TREATMENT_REVIEW","TREATMENT_COMPLETION"))
                markup=service_goal_markup(chosen_goal=goal,
                    assessment_strategy="RECOVERY_REVIEW",preview=preview)
                callbacks=[b.callback_data for row in markup.inline_keyboard
                           for b in row]
                self.assertIn("v2_bat_intent_"+goal,callbacks)
                no_method=replace(review,recovery_method_reference="")
                blocked=preview_service_program(self.identity,no_method,goal)
                no_btns=service_goal_markup(chosen_goal=goal,
                    assessment_strategy="RECOVERY_REVIEW",preview=blocked)
                self.assertNotIn("v2_bat_intent_"+goal,
                    [b.callback_data for row in no_btns.inline_keyboard for b in row])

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
            self.assertIn("Первичная диагностика",msg.answer.await_args.args[0])
            actual=msg.answer.await_args.kwargs["reply_markup"]
            callbacks=[b.callback_data for row in actual.inline_keyboard for b in row]
            self.assertIn("v2_bat_intent_normal",callbacks)
            self.assertNotIn("v2_battery_start",callbacks)
            cb=SimpleNamespace(data="battery_service:capacity",
                from_user=SimpleNamespace(id=32954),answer=AsyncMock(),
                message=SimpleNamespace(answer=AsyncMock()))
            await self.app.router.callbacks["battery_program_choice"](cb)
            cb.answer.assert_awaited_once()
            self.assertIn("Разрядное оборудование ещё не допущено",
                          cb.message.answer.await_args.args[0])
            self.assertNotIn("START authorized",cb.message.answer.await_args.args[0])

    async def test_selected_charge_preparation_card_is_read_only_and_battery_scoped(self):
        from application.service_charge_preparation_status import (
            ChargePreparationStatus,
        )
        expected = ChargePreparationStatus(
            battery_id=self.identity.battery_id,
            status="SEPARATE_FINISH_NOT_OBSERVED",
            reason="manufacturer_finish_not_observed",
            terminal_off_historically_witnessed=True,
            model_method_reference="manual:independent:edition-7",
            manufacturer_finish_requirement="SEPARATE_FINISH_REQUIRED",
        )
        with patch(
            "application.service_charge_preparation_query.query_selected_charge_preparation",
            new=AsyncMock(return_value=expected),
        ) as query:
            choice=SimpleNamespace(
                data="battery_service:preparation",
                from_user=SimpleNamespace(id=32954),
                answer=AsyncMock(), message=SimpleNamespace(answer=AsyncMock()))
            await self.app.router.callbacks["battery_program_choice"](choice)
            choice.answer.assert_awaited_once()
            query.assert_awaited_once_with(self.identity)
            rendered=choice.message.answer.await_args.args[0]
            self.assertIn("FINISH", rendered)
            self.assertIn("НЕ РАЗРЕШЁН", rendered)
            self.assertIn("manual:independent:edition-7", rendered)
            markup=choice.message.answer.await_args.kwargs["reply_markup"]
            callbacks=[b.callback_data for row in markup.inline_keyboard for b in row]
            self.assertIn("battery_service:preparation", callbacks)
            self.assertNotIn("v2_battery_start", callbacks)

    async def test_goal_buttons_read_real_diagnostic_and_existing_capacity_card(self):
        with patch("runtime.ui.telegram.service_program_route.query_initial_service_for_operator",
                   new=AsyncMock(return_value=self.assessment)):
            inspect=SimpleNamespace(
                data="battery_service:inspect",
                from_user=SimpleNamespace(id=32954),answer=AsyncMock(),
                message=SimpleNamespace(answer=AsyncMock()))
            await self.app.router.callbacks["battery_program_choice"](inspect)
            text=inspect.message.answer.await_args.args[0]
            self.assertIn(self.identity.battery_id,text)
            inspect.answer.assert_awaited_once()
            controls=[b.callback_data
                      for row in inspect.message.answer.await_args.kwargs[
                          "reply_markup"].inline_keyboard for b in row]
            self.assertIn("battery_service:inspect",controls)
            self.assertNotIn("v2_bat_intent_diagnostic",controls)
        with patch("battery_registry.latest_service_review",
                   new=AsyncMock(return_value=None)):
            history=SimpleNamespace(
                data="battery_service:history",
                from_user=SimpleNamespace(id=32954),answer=AsyncMock(),
                message=SimpleNamespace(answer=AsyncMock()))
            await self.app.router.callbacks["battery_program_choice"](history)
            self.assertIn("No current reviewed capacity pair",
                          history.message.answer.await_args.args[0])
            self.assertIn("battery_service:history",
                [b.callback_data
                 for row in history.message.answer.await_args.kwargs[
                     "reply_markup"].inline_keyboard for b in row])
            self.assertNotIn("v2_bat_intent_capacity",
                [b.callback_data
                 for row in history.message.answer.await_args.kwargs[
                     "reply_markup"].inline_keyboard for b in row])

    async def test_menu_callback_reuses_current_selection_and_acl(self):
        menu=SimpleNamespace(
            data="battery_service:menu",
            from_user=SimpleNamespace(id=32954),answer=AsyncMock(),
            message=SimpleNamespace(answer=AsyncMock()))
        await self.app.router.callbacks["battery_program_choice"](menu)
        menu.answer.assert_awaited_once()
        reply=menu.message.answer.await_args.kwargs["reply_markup"]
        self.assertEqual(len(reply.inline_keyboard),len(GOALS))
        self.assertIn("battery_service:normal",
                      [b.callback_data for row in reply.inline_keyboard for b in row])
        no_battery=SimpleNamespace(
            data="battery_service:menu",
            from_user=SimpleNamespace(id=999999),answer=AsyncMock(),
            message=SimpleNamespace(answer=AsyncMock()))
        await self.app.router.callbacks["battery_program_choice"](no_battery)
        self.assertIn("выберите АКБ",no_battery.message.answer.await_args.args[0])
        self.app._check_chat_and_respond=AsyncMock(return_value=False)
        menu.message.answer.reset_mock()
        await self.app.router.callbacks["battery_program_choice"](menu)
        menu.message.answer.assert_not_awaited()

    async def test_selected_battery_charge_cycle_history_reads_existing_registry(self):
        from battery_registry import RecoveryCycleEvidence
        from pb_domain import ChargeIntent
        from runtime.ui.telegram.service_program_view import format_charge_cycle_history
        record=RecoveryCycleEvidence(
            battery_id=self.identity.battery_id,started_at=1_700_000_000.,
            intent=ChargeIntent.NORMAL,completed_at=1_700_000_200.,
            main_target_v=14.6,main_ah_in=2.3,outcome="<done>")
        rendered=format_charge_cycle_history(self.identity.battery_id,[record])
        self.assertIn("14.60",rendered)
        self.assertIn("2.30",rendered)
        self.assertIn("&lt;done&gt;",rendered)
        self.assertNotIn("<done>",rendered)
        self.assertIn("не подтверждают полный модельный заряд",rendered)
        with self.assertRaisesRegex(ValueError,"cross_battery"):
            format_charge_cycle_history("another-battery",[record])
        self.assertIn("пока нет зарядных циклов",
            format_charge_cycle_history(self.identity.battery_id,[]))
        with patch("battery_registry.list_recovery_cycles",
                   new=AsyncMock(return_value=[record])) as query:
            cb=SimpleNamespace(
                data="battery_service:cycles",
                from_user=SimpleNamespace(id=32954),answer=AsyncMock(),
                message=SimpleNamespace(answer=AsyncMock()))
            await self.app.router.callbacks["battery_program_choice"](cb)
            cb.answer.assert_awaited_once()
            query.assert_awaited_once_with(self.identity.battery_id,limit=3)
            response=cb.message.answer.await_args.args[0]
            self.assertIn("2.30",response)
            callbacks=[b.callback_data for row in
                       cb.message.answer.await_args.kwargs[
                           "reply_markup"].inline_keyboard for b in row]
            self.assertIn("battery_service:cycles",callbacks)
            self.assertNotIn("v2_battery_start",callbacks)

    async def test_cycle_history_falls_back_to_real_trace_when_cycle_summary_empty(self):
        sample={
            "battery_id":self.identity.battery_id,
            "last_observed_at_s":1_700_000_100.,
            "sample_count":31,
            "last_stage":"Main Charge",
            "last_voltage_v":14.71,
            "last_current_a":.21,
            "last_temp_c":23.,
            "last_target_voltage_v":14.8,
            "last_output_on":True,
        }
        with patch("battery_registry.list_recovery_cycles",
                   new=AsyncMock(return_value=[])) as cycles:
            with patch(
                "application.service_charge_trace_query.latest_trace_sessions_for_battery",
                new=AsyncMock(return_value=[sample])) as traces:
                call=SimpleNamespace(
                    data="battery_service:cycles",
                    from_user=SimpleNamespace(id=32954),
                    answer=AsyncMock(),message=SimpleNamespace(answer=AsyncMock()))
                await self.app.router.callbacks["battery_program_choice"](call)
                cycles.assert_awaited_once_with(self.identity.battery_id,limit=3)
                traces.assert_awaited_once_with(self.identity.battery_id,limit=3)
                output=call.message.answer.await_args.args[0]
                self.assertIn("14.71",output)
                self.assertIn("31 точек",output)
                self.assertIn("НЕ текущее состояние",output)
                self.assertNotIn("полный заряд подтвержден",output)
                call.answer.assert_awaited_once()

    async def test_service_rest_button_reads_existing_journal_without_actuation(self):
        from application.service_relaxation_query import LatestRelaxationSummary
        from runtime.ui.telegram.service_program_route import service_goal_markup
        markup=service_goal_markup(
            chosen_goal="normal",assessment_strategy="ORDINARY_CHARGE")
        actions=[b.callback_data for row in markup.inline_keyboard for b in row]
        self.assertIn("battery_service:rest",actions)
        record=LatestRelaxationSummary(
            self.identity.battery_id,"EFB","closed","DONE",18,
            1200.,-0.8,None)
        self.assertFalse(record.qualified_capacity_rest)
        with patch("application.service_relaxation_query.latest_relaxation_by_battery",
                   new=AsyncMock(return_value=record)) as db_read:
            call=SimpleNamespace(
                data="battery_service:rest",
                from_user=SimpleNamespace(id=32954),answer=AsyncMock(),
                message=SimpleNamespace(answer=AsyncMock()))
            await self.app.router.callbacks["battery_program_choice"](call)
            db_read.assert_awaited_once_with(self.identity.battery_id)
            response=call.message.answer.await_args.args[0]
            self.assertIn("5–15 мин",response)
            self.assertIn("-0.800 мВ/мин",response)
            self.assertIn("непрерывной изоляции",response)
            self.assertNotIn("physical_start_authorized",response)
            self.assertNotIn("v2_battery_start",[
                b.callback_data
                for row in call.message.answer.await_args.kwargs[
                    "reply_markup"].inline_keyboard for b in row])
            call.answer.assert_awaited_once()

    async def test_no_selected_battery_does_not_request_raw_ids(self):
        msg=SimpleNamespace(text="/battery_program normal",
            from_user=SimpleNamespace(id=321),answer=AsyncMock())
        await self.app.router.handlers["battery_program"](msg)
        self.assertIn("выберите АКБ",msg.answer.await_args.args[0])
        self.app._check_chat_and_respond=AsyncMock(return_value=False)
        msg.answer.reset_mock()
        await self.app.router.handlers["battery_program"](msg)
        msg.answer.assert_not_awaited()
