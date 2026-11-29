from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import unittest

from runtime.ui.actions import UIAction
from runtime.ui.screen import ScreenId
from runtime.ui.screens.charge import build_charge_program_screen, charge_button_spec
from runtime.ui.telegram.charge import (
    BATTERIES_CALLBACK_DATA,
    BATTERY_ADD_CALLBACK_DATA,
    CHARGE_CALLBACK_DATA,
    INTERRUPTED_MANUAL_CALLBACK_DATA,
    MANUAL_CALLBACK_DATA,
    PROFILE_CALLBACK_PREFIX,
    legacy_profile_from_callback,
    install_charge_program_screen,
)
from runtime.ui.telegram.renderer import callback_data_for, render_screen_text
from telegram_panel import _is_workspace_callback


ROOT = Path(__file__).resolve().parents[1]


class _RouterGroup:
    def __init__(self) -> None:
        self.handlers = []

    def __call__(self, _filter):
        def decorate(func):
            self.handlers.append(func)
            return func
        return decorate


class _Router:
    def __init__(self) -> None:
        self.message = _RouterGroup()
        self.callback_query = _RouterGroup()


class _Message:
    def __init__(self) -> None:
        self.chat = SimpleNamespace(id=10)
        self.from_user = SimpleNamespace(id=7)
        self.answers = []

    async def answer(self, text, **kwargs):
        self.answers.append((text, kwargs))
        return SimpleNamespace(message_id=99)


class _Call:
    def __init__(self, data: str) -> None:
        self.data = data
        self.from_user = SimpleNamespace(id=7)
        self.message = _Message()
        self.answers = []

    async def answer(self, *args, **kwargs):
        self.answers.append((args, kwargs))


class _App:
    def __init__(self) -> None:
        self.router = _Router()
        self.ParseMode = SimpleNamespace(HTML="HTML")
        self.last_chat_id = 0
        self.last_user_id = 0
        self.restored = []

    async def _check_chat_and_respond(self, _event):
        return True

    async def _restore_dashboard_to_bottom(self, chat_id, user_id):
        self.restored.append((chat_id, user_id))


class V3ChargeProgramCutoverTests(unittest.TestCase):
    def test_legacy_profile_callback_mapping_preserves_live_callback_payloads(self):
        self.assertEqual(legacy_profile_from_callback("v2_profile_caca"), "Ca/Ca")
        self.assertEqual(legacy_profile_from_callback("v2_profile_efb"), "EFB")
        self.assertEqual(legacy_profile_from_callback("v2_profile_agm"), "AGM")
        self.assertIsNone(legacy_profile_from_callback("v2_profile_unknown"))

    def test_charge_screen_is_declarative_and_preserves_program_choices(self):
        screen = build_charge_program_screen(manual_interrupted=True)
        self.assertEqual(screen.screen_id, ScreenId.CHARGE)
        self.assertEqual(screen.title, "🔋 Программа заряда")
        text = render_screen_text(screen)
        self.assertIn("Выберите тип аккумулятора", text)
        self.assertNotIn("intent", text)
        self.assertNotIn("\n\n", text)
        self.assertLessEqual(len(text.splitlines()), 2)

        actions = [button.action for row in screen.buttons for button in row]
        self.assertIn(UIAction.SELECT_PROFILE, actions)
        self.assertIn(UIAction.OPEN_BATTERIES, actions)
        self.assertIn(UIAction.OPEN_BATTERY_ADD, actions)
        self.assertIn(UIAction.OPEN_MANUAL, actions)
        self.assertIn(UIAction.OPEN_INTERRUPTED_MANUAL, actions)
        self.assertIn(UIAction.OPEN_OFF_CONDITIONS, actions)
        self.assertIn(UIAction.OPEN_HOME, actions)

        profiles = {
            button.payload[0][1]
            for button in screen.buttons[0]
        }
        self.assertEqual(profiles, {"Ca/Ca", "EFB", "AGM"})

        entry = charge_button_spec()
        self.assertEqual(entry.action, UIAction.OPEN_CHARGE)
        self.assertEqual(entry.target_screen, ScreenId.CHARGE.value)

    def test_charge_screen_hides_interrupted_manual_when_not_available(self):
        screen = build_charge_program_screen(manual_interrupted=False)
        actions = [button.action for row in screen.buttons for button in row]
        self.assertNotIn(UIAction.OPEN_INTERRUPTED_MANUAL, actions)

    def test_canonical_callbacks_are_workspace_and_raw_charge_modes_is_retired(self):
        self.assertTrue(_is_workspace_callback(CHARGE_CALLBACK_DATA))
        self.assertTrue(_is_workspace_callback(BATTERIES_CALLBACK_DATA))
        self.assertTrue(_is_workspace_callback(BATTERY_ADD_CALLBACK_DATA))
        self.assertTrue(_is_workspace_callback(MANUAL_CALLBACK_DATA))
        self.assertTrue(_is_workspace_callback(INTERRUPTED_MANUAL_CALLBACK_DATA))
        profile_data = callback_data_for(
            UIAction.SELECT_PROFILE,
            (("profile", "AGM"),),
        )
        self.assertTrue(profile_data.startswith(PROFILE_CALLBACK_PREFIX + "?"))
        self.assertTrue(_is_workspace_callback(profile_data))
        self.assertFalse(_is_workspace_callback("charge_modes"))

    def test_historical_modes_routes_and_raw_payloads_are_removed(self):
        runtime = (ROOT / "runtime" / "production_runtime.py").read_text(encoding="utf-8")
        self.assertNotIn('Command("modes")', runtime)
        self.assertNotIn('F.data == "charge_modes"', runtime)
        self.assertNotIn("async def cmd_modes(", runtime)
        self.assertNotIn("async def charge_modes_handler(", runtime)

        for rel in (
            "runtime/production_runtime.py",
            "manual_context.py",
            "manual_text.py",
            "production_bootstrap.py",
            "production_bot_ui.py",
            "mix_mode.py",
            "sg_ui.py",
            "ui_polish.py",
        ):
            source = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn('callback_data="charge_modes"', source, rel)

    def test_profile_and_intent_selection_do_not_publish_idle_dashboard(self):
        source = (ROOT / "production_bot_ui.py").read_text(encoding="utf-8")
        self.assertNotIn("_refresh_dashboard_after_selection", source)
        quick_start = source.split('F.data == "v2_quick_start"', 1)[1].split(
            'F.data.startswith("v2_native_pick:")', 1
        )[0]
        self.assertNotIn("await dashboard_builder(", quick_start)
        self.assertIn("await message.answer(format_start_feedback(result)", quick_start)

        charge_route = (ROOT / "runtime/ui/telegram/charge.py").read_text(encoding="utf-8")
        self.assertNotIn("await restore_dashboard_to_bottom", charge_route)

    def test_operator_hmi_uses_canonical_charge_and_battery_callbacks(self):
        from application.operator_actions import OperatorAction, OperatorActionSpec, OperatorActionsView
        from operator_hmi import _keyboard_from_actions
        from runtime.ui.labels.operator_actions import OPERATOR_ACTION_LABELS
        self.assertEqual(OPERATOR_ACTION_LABELS[OperatorAction.START_CHARGE][1], CHARGE_CALLBACK_DATA)
        self.assertEqual(OPERATOR_ACTION_LABELS[OperatorAction.SELECT_PROFILE][1], BATTERIES_CALLBACK_DATA)
        actions = OperatorActionsView(tuple(OperatorActionSpec(action) for action in (
            OperatorAction.START_CHARGE, OperatorAction.SELECT_PROFILE
        )))
        keyboard = _keyboard_from_actions(actions)
        callbacks = [button.callback_data for row in keyboard.inline_keyboard for button in row]
        self.assertIn(CHARGE_CALLBACK_DATA, callbacks)
        self.assertIn(BATTERIES_CALLBACK_DATA, callbacks)

    def test_canonical_charge_ui_has_no_historical_or_physical_imports(self):
        for rel in (
            "runtime/ui/screens/charge.py",
            "runtime/ui/telegram/charge.py",
        ):
            source = (ROOT / rel).read_text(encoding="utf-8")
            for forbidden in (
                "runtime.v2_runtime",
                "charge_logic",
                "charge_controller",
                "hass_api",
                "runtime_safety",
                "safe_output",
                "production_bot_ui",
                "manual_context",
                "esphome",
            ):
                self.assertNotIn(forbidden, source, f"{rel}: {forbidden}")

    def test_production_composition_injects_existing_workflow_owners(self):
        source = (ROOT / "bot.py").read_text(encoding="utf-8")
        self.assertIn("install_charge_program_screen(", source)
        for fragment in (
            "profile_selector=app._select_quick_profile",
            "batteries_handler=app._batteries_handler",
            "battery_add_handler=app._battery_add_handler",
            "manual_handler=app._manual_choose_handler",
            "interrupted_manual_handler=app._manual_interrupted_handler",
        ):
            self.assertIn(fragment, source)


class ExpiredBatteryCallbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_expired_ack_does_not_abort_navigation(self):
        from aiogram.exceptions import TelegramBadRequest
        from aiogram.methods import AnswerCallbackQuery
        from production_bot_ui import _ack_callback
        from unittest.mock import AsyncMock
        call = AsyncMock()
        call.answer.side_effect = TelegramBadRequest(
            method=AnswerCallbackQuery(callback_query_id="expired"),
            message="query is too old and response timeout expired or query ID is invalid",
        )
        await _ack_callback(call)
        call.answer.assert_awaited_once()

    async def test_unrelated_bad_request_propagates(self):
        from aiogram.exceptions import TelegramBadRequest
        from aiogram.methods import AnswerCallbackQuery
        from production_bot_ui import _ack_callback
        from unittest.mock import AsyncMock
        call = AsyncMock()
        call.answer.side_effect = TelegramBadRequest(
            method=AnswerCallbackQuery(callback_query_id="bad"),
            message="chat not found",
        )
        with self.assertRaises(TelegramBadRequest):
            await _ack_callback(call)


class V3ChargeProgramTelegramTests(unittest.IsolatedAsyncioTestCase):
    async def test_command_and_open_callback_render_canonical_screen(self):
        app = _App()
        calls = []
        scheduled = []

        async def profile(call, profile):
            calls.append(("profile", call, profile))

        async def batteries(call):
            calls.append(("batteries", call))

        async def battery_add(call):
            calls.append(("battery_add", call))

        async def manual(call):
            calls.append(("manual", call))

        async def interrupted(call):
            calls.append(("interrupted", call))

        install_charge_program_screen(
            app,
            profile_selector=profile,
            batteries_handler=batteries,
            battery_add_handler=battery_add,
            manual_handler=manual,
            interrupted_manual_handler=interrupted,
            interrupted_manual_provider=lambda: True,
            schedule_refresh=lambda chat, user: scheduled.append((chat, user)),
        )

        message = _Message()
        await app._v3_modes_command_handler(message)
        self.assertIn("Программа заряда", message.answers[0][0])
        self.assertEqual(scheduled, [])
        self.assertEqual(app.restored, [])

        call = _Call(CHARGE_CALLBACK_DATA)
        await app._v3_charge_program_handler(call)
        self.assertIn("Программа заряда", call.message.answers[0][0])
        self.assertEqual(app.last_chat_id, 10)
        self.assertEqual(app.last_user_id, 7)
        self.assertEqual(app.restored, [])

    async def test_profile_and_nested_navigation_delegate_to_injected_workflows(self):
        app = _App()
        calls = []

        async def profile(call, profile):
            calls.append(("profile", profile))

        async def batteries(call):
            calls.append(("batteries", call.data))

        async def battery_add(call):
            calls.append(("battery_add", call.data))

        async def manual(call):
            calls.append(("manual", call.data))

        async def interrupted(call):
            calls.append(("interrupted", call.data))

        install_charge_program_screen(
            app,
            profile_selector=profile,
            batteries_handler=batteries,
            battery_add_handler=battery_add,
            manual_handler=manual,
            interrupted_manual_handler=interrupted,
            interrupted_manual_provider=lambda: True,
        )

        profile_call = _Call(
            callback_data_for(
                UIAction.SELECT_PROFILE,
                (("profile", "EFB"),),
            )
        )
        await app._v3_charge_profile_handler(profile_call)
        self.assertEqual(calls[0], ("profile", "EFB"))

        await app.router.callback_query.handlers[2](_Call(BATTERIES_CALLBACK_DATA))
        await app.router.callback_query.handlers[3](_Call(BATTERY_ADD_CALLBACK_DATA))
        await app.router.callback_query.handlers[4](_Call(MANUAL_CALLBACK_DATA))
        await app.router.callback_query.handlers[5](_Call(INTERRUPTED_MANUAL_CALLBACK_DATA))
        self.assertEqual([row[0] for row in calls[1:]], [
            "batteries",
            "battery_add",
            "manual",
            "interrupted",
        ])


if __name__ == "__main__":
    unittest.main()
