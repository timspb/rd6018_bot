import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from aiogram.types import Message

import sg_ui
from manual_mode import ManualChargeRequest
from manual_text import (ManualTextMiddleware, _another_dialog_owns_text, _format_start,
                         manual_help_text, parse_manual_command)


class ManualTextV2Tests(unittest.TestCase):
    def test_plain_quick_command_accepts_full_manual_envelope(self):
        parsed = parse_manual_command("17.5 12")
        assert parsed is not None
        self.assertAlmostEqual(parsed.request.voltage_v, 17.5)
        self.assertAlmostEqual(parsed.request.current_a, 12.0)
        self.assertIsNone(parsed.reach_voltage_v)
        self.assertIsNone(parsed.reach_current_a)

    def test_start_message_identifies_main_and_mix_exit_contract(self):
        main = parse_manual_command("14.7 5.0")
        mix = parse_manual_command("16.5 1.5 delta=0.03")
        assert main is not None and mix is not None
        self.assertIn("Ручной Основной запущен", _format_start(main, replaced=False))
        self.assertIn("CV Imin", _format_start(main, replaced=False))
        self.assertIn("Ручной МИКС запущен", _format_start(mix, replaced=False))
        self.assertIn("после Delta выдержка 2ч", _format_start(mix, replaced=False))

    def test_above_absolute_manual_voltage_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_manual_command("17.5001 1")

    def test_legacy_third_current_is_exact_reach_not_one_sided_limit(self):
        parsed = parse_manual_command("16.5 1.5 1.00A")
        assert parsed is not None
        self.assertAlmostEqual(parsed.reach_current_a or 0.0, 1.0)
        self.assertIsNone(parsed.request.stop.current_ge_a)
        self.assertIsNone(parsed.request.stop.current_le_a)

    def test_legacy_third_voltage_is_exact_reach(self):
        parsed = parse_manual_command("16.5 1.5 16.20V")
        assert parsed is not None
        self.assertAlmostEqual(parsed.reach_voltage_v or 0.0, 16.2)
        self.assertIsNone(parsed.request.stop.voltage_ge_v)
        self.assertIsNone(parsed.request.stop.voltage_le_v)

    def test_explicit_conditions_can_be_combined(self):
        parsed = parse_manual_command(
            "16.5 1.5 2:00 V>=16.40 I<=0.30 delta=0.03"
        )
        assert parsed is not None
        stop = parsed.request.stop
        self.assertAlmostEqual(stop.max_active_seconds or 0.0, 7200.0)
        self.assertAlmostEqual(stop.voltage_ge_v or 0.0, 16.4)
        self.assertAlmostEqual(stop.current_le_a or 0.0, 0.3)
        self.assertAlmostEqual(stop.delta or 0.0, 0.03)

    def test_non_manual_text_falls_through(self):
        self.assertIsNone(parse_manual_command("покажи график за два часа"))

    def test_manual_help_escapes_comparison_operators_for_telegram_html(self):
        text = manual_help_text()
        self.assertIn("MAIN → MIX", text)
        self.assertIn("Imin — порог тока", text)
        self.assertNotIn("\n\n", text)
        self.assertIn("Imin=0.30", text)
        self.assertIn("hold — выдержка", text)
        self.assertIn("Однострочный формат отключён", text)
        self.assertNotIn("I<=0.30", text)
        self.assertNotIn("V>=16.40", text)
        self.assertNotIn("<pre>", text)
        self.assertIn("hold=2", text)

    def test_staged_profile_parser_uses_hours(self):
        from manual_text import parse_manual_profile_input

        profile = parse_manual_profile_input(
            "MAIN: U=14.7 I=5.0 Imin=0.30 hold=0.5\n"
            "MIX: U=16.5 I=1.5 dV=0.03 dI=0.03 hold=2"
        )
        self.assertEqual(profile.main.hold_hours, 0.5)
        self.assertEqual(profile.mix.hold_hours, 2.0)

    def test_staged_start_message_shows_both_accepted_modes(self):
        from manual_text import parse_manual_profile_input

        profile = parse_manual_profile_input(
            "MAIN: U=14.7 I=5.0 Imin=0.30 hold=0.5\n"
            "MIX: U=16.5 I=1.5 dV=0.03 dI=0.03 hold=2"
        )
        parsed = parse_manual_command("MANUAL")
        assert parsed is not None
        parsed = type(parsed)(request=ManualChargeRequest.from_profile(profile, battery_id="Baic72"))
        text = _format_start(parsed, replaced=False)
        self.assertIn("Принятые параметры", text)
        self.assertIn("MAIN:", text)
        self.assertIn("MIX:", text)
        self.assertIn("hold=2 ч", text)
        self.assertNotIn("Автоматическая химическая FSM", text)

    def test_numeric_manual_prefix_with_unknown_condition_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "неизвестное условие"):
            parse_manual_command("14.7 5 bananas")

    def test_pending_capacity_dialog_owns_numeric_input(self):
        user_id = 4241
        app = SimpleNamespace(awaiting_ah={user_id: "AGM"})
        self.assertTrue(_another_dialog_owns_text(app, user_id))

    def test_pending_specific_gravity_dialog_owns_six_numeric_values(self):
        user_id = 4242
        app = SimpleNamespace(awaiting_ah={})
        sg_ui._pending_sg_battery[user_id] = object()
        try:
            self.assertTrue(_another_dialog_owns_text(app, user_id))
            # The payload is intentionally numeric and would otherwise look like a
            # quick Manual prefix before the SG dialog gets to parse all six cells.
            payload = "1.275 1.272 1.270 1.180 1.274 1.271; t=25"
            with self.assertRaises(ValueError):
                parse_manual_command(payload)
        finally:
            sg_ui._pending_sg_battery.pop(user_id, None)



class ManualTextMiddlewareRoutingTests(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def _message(text: str):
        message = Mock(spec=Message)
        message.text = text
        message.from_user = SimpleNamespace(id=7)
        message.answer = AsyncMock()
        return message

    async def test_retired_numeric_setpoint_inputs_stop_before_catch_all(self):
        middleware = ManualTextMiddleware(SimpleNamespace(awaiting_ah={}))
        handler = AsyncMock()
        for raw in ("15.00 1.00", "15.00 1.00 2:30"):
            with self.subTest(raw=raw):
                message = self._message(raw)
                await middleware(handler, message, {})
                handler.assert_not_awaited()
                message.answer.assert_awaited_once()
                handler.reset_mock()

    async def test_pending_capacity_input_is_delegated_to_profile_handler(self):
        middleware = ManualTextMiddleware(SimpleNamespace(awaiting_ah={7: "AGM"}))
        handler = AsyncMock(return_value="delegated")
        message = self._message("70")
        result = await middleware(handler, message, {})
        self.assertEqual(result, "delegated")
        handler.assert_awaited_once_with(message, {})
        message.answer.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
