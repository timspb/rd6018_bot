import types
import unittest
import time
from html.parser import HTMLParser
from unittest.mock import patch

from operator_hmi import (
    HmiProcessState,
    build_operator_hmi_state,
    build_operator_keyboard,
    _more_keyboard,
    render_operator_details,
    render_operator_panel,
)
from manual_mode import MANUAL_MIX_FINISH_HOLD_SEC
from runtime.production_runtime import _build_dashboard_keyboard
from application.operator_actions import OperatorAction, OperatorActionsView
from runtime.ui.telegram.charge import CHARGE_CALLBACK_DATA
from application.operator_snapshot import snapshot_from_mapping


class FakeObserver:
    def __init__(self, state="active"):
        self.state = types.SimpleNamespace(value=state)
        self.battery_id = "Baic72"
        self.chemistry = types.SimpleNamespace(value="Ca/Ca")
        self.capacity_ah = 72.0
        self.fingerprint = types.SimpleNamespace(
            set_voltage_v=16.54,
            set_current_a=1.01,
            ovp_v=16.7,
            ocp_a=0.0,
        )
        self.finish_hold_started_at_s = None
        self.last_status = "fresh post-activation Delta epoch started"


class FakeApp:
    def __init__(self, *, hands_off=True, observer=None, controller_active=False):
        self.rd_control_mode_manager = types.SimpleNamespace(hands_off=hands_off)
        self.rd_live_mix_observer = observer
        self.charge_controller = types.SimpleNamespace(
            is_active=controller_active,
            current_stage="Mix Mode",
            battery_type="Ca/Ca",
            ah_capacity=72,
        )
        self.manual_session_manager = types.SimpleNamespace(is_active=False)
        self.CHART_RANGE_30M = "30m"
        self.CHART_RANGE_2H = "2h"
        self.CHART_RANGE_SESSION = "session"
        self._stage_label = lambda stage, short=True: "Mix"
        self._format_stage_progress_line = lambda live: ""


def live(*, output="on"):
    return {
        "switch": output,
        "battery_voltage": 16.55,
        "current": 0.90,
        "power": 15.0,
        "temp_ext": 27.0,
        "temp_int": 40.0,
        "set_voltage": 16.54,
        "set_current": 1.01,
        "ovp": 16.7,
        "ocp": 0.0,
        "is_cv": "on",
        "is_cc": "off",
        "ovp_triggered": "off",
        "ocp_triggered": "off",
    }


class OperatorHmiTests(unittest.TestCase):
    def test_panel_uses_single_telegram_html_layer_for_charge_status(self):
        state = types.SimpleNamespace(
            title="Восстановление",
            process_state=HmiProcessState.RUNNING,
            authority=types.SimpleNamespace(value="auto"),
            output_on=True,
            regulator="CV",
            battery_label="Ca/Ca · 72 Ah",
            battery_voltage_v=13.86,
            current_a=0.0,
            battery_temp_c=24.0,
            target_voltage_v=14.72,
            current_limit_a=7.20,
            progress="Режим регулятора определяется",
            safety="Защита: норма",
            attention="normal",
        )
        text = render_operator_panel(state)

        self.assertIn("<b>🔋 Ca/Ca 72Ah", text)
        self.assertIn("AUTO · ВОССТАНОВЛЕНИЕ</b>", text)
        self.assertIn("<b>13.86 V</b>", text)
        self.assertIn("<b>0.00 A</b>", text)
        self.assertIn("<b>24.0 °C</b>", text)
        self.assertIn("⚡ <b>13.86 V</b> · <b>0.00 A</b> · <b>CV</b>", text)
        self.assertIn("🎯 14.72 V · 7.20 A · 🌡 АКБ <b>24.0 °C</b>", text)
        self.assertNotIn("текущий", text)
        self.assertNotIn("🌡 БП", text)
        self.assertNotIn("<b>14.72 V</b>", text)
        self.assertNotIn("<b>7.20 A</b>", text)
        self.assertNotIn("Режим регулятора определяется", text)
        self.assertNotIn("&lt;b&gt;", text)
        self.assertEqual(len(text.splitlines()), 4)

        class _Tags(HTMLParser):
            pass

        parser = _Tags()
        parser.feed(text)
        parser.close()

    def test_preformatted_transition_is_not_double_escaped(self):
        state = types.SimpleNamespace(
            title="Восстановление",
            process_state=HmiProcessState.RUNNING,
            authority=types.SimpleNamespace(value="auto"),
            output_on=True,
            regulator="CV",
            battery_label="",
            battery_voltage_v=13.86,
            current_a=0.0,
            battery_temp_c=24.0,
            target_voltage_v=14.72,
            current_limit_a=7.20,
            progress="<b>Восстановление</b> Температура: стабильно",
            safety="Защита: норма",
            attention="normal",
        )
        text = render_operator_panel(state)
        self.assertIn("<b>➡️ Восстановление · 🔋 ЗАРЯД", text)
        self.assertNotIn("&lt;b&gt;Восстановление", text)

    def test_preformatted_ordinary_transition_is_not_double_escaped(self):
        state = types.SimpleNamespace(
            title="Обычный заряд",
            process_state=HmiProcessState.RUNNING,
            authority=types.SimpleNamespace(value="auto"),
            output_on=True,
            regulator="CV",
            battery_label="",
            battery_voltage_v=14.14,
            current_a=0.0,
            battery_temp_c=24.0,
            target_voltage_v=16.50,
            current_limit_a=2.16,
            progress="<b>Обычный заряд</b> Температура: стабильно",
            safety="Защита: норма",
            attention="normal",
        )
        text = render_operator_panel(state)
        self.assertIn("<b>➡️ Обычный заряд · 🔋 ЗАРЯД", text)
        self.assertNotIn("&lt;b&gt;Обычный заряд", text)

    def test_active_external_mix_is_presented_as_adopted_not_hands_off(self):
        app = FakeApp(observer=FakeObserver())
        state = build_operator_hmi_state(app, live())
        text = render_operator_panel(state)

        self.assertEqual(state.process_state, HmiProcessState.ADOPTED_MIX)
        self.assertIn("➡️ FLOAT · Причина: I&lt;0.50A · 🔋 Baic72 Ca/Ca 72Ah", text)
        self.assertIn("AUTO · MIX</b>", text)
        self.assertIn("16.55 V", text)
        self.assertIn("0.90 A", text)
        self.assertIn("⚡ <b>16.55 V</b> · <b>0.90 A</b> · <b>CV</b>", text)
        self.assertIn("🎯 16.54 V · 1.01 A · 🌡 АКБ <b>27.0 °C</b>", text)
        self.assertIn("FLOAT", text)
        self.assertNotIn("РЕЖИМ РД", text)
        self.assertNotIn("НЕ ЛЕЗЬ", text)
        self.assertNotIn("OCP 0.00", text)

    def test_adopted_mix_top_level_controls_are_small_and_do_not_expose_pb_restore(self):
        app = FakeApp(observer=FakeObserver())
        state = build_operator_hmi_state(app, live())
        keyboard = build_operator_keyboard(app, state)
        callbacks = [
            button.callback_data
            for row in keyboard.inline_keyboard
            for button in row
            if button.callback_data
        ]
        texts = [button.text for row in keyboard.inline_keyboard for button in row]

        self.assertEqual(texts[0], "⏹ Остановить Mix")
        self.assertIn("operator_adopted_stop", callbacks)
        self.assertNotIn("operator_details", callbacks)
        self.assertNotIn("logs", callbacks)
        self.assertNotIn("ai_analysis", callbacks)
        self.assertNotIn("operator_graph", callbacks)
        self.assertIn("operator_refresh", callbacks)
        self.assertNotIn("v2_batteries", callbacks)
        self.assertNotIn("operator_more", callbacks)
        self.assertNotIn("rd_hands_off_disable", callbacks)
        self.assertNotIn("chart_30m", callbacks)
        self.assertNotIn("chart_2h", callbacks)
        self.assertNotIn("chart_session", callbacks)
        self.assertNotIn("v2_status", callbacks)
        self.assertNotIn("entities_status", callbacks)

    def test_unadopted_external_output_has_clear_pickup_action(self):
        app = FakeApp(observer=None, hands_off=True)
        state = build_operator_hmi_state(app, live())
        text = render_operator_panel(state)
        keyboard = build_operator_keyboard(app, state)
        callbacks = [button.callback_data for row in keyboard.inline_keyboard for button in row]

        self.assertEqual(state.process_state, HmiProcessState.HANDS_OFF)
        self.assertIn("РУЧНОЕ УПРАВЛЕНИЕ", text)
        self.assertIn("Бот не управляет выходом", text)
        self.assertIn("rd_live_mix", callbacks)
        self.assertIn("rd_hands_off_output_off", callbacks)
        self.assertNotIn("rd_hands_off_disable", callbacks)

    def test_idle_panel_matches_operator_hierarchy(self):
        app = FakeApp(observer=None, hands_off=False)
        state = build_operator_hmi_state(app, live(output="off"))
        keyboard = build_operator_keyboard(app, state)
        callbacks = [button.callback_data for row in keyboard.inline_keyboard for button in row]
        texts = [button.text for row in keyboard.inline_keyboard for button in row]

        self.assertEqual(state.process_state, HmiProcessState.IDLE)
        self.assertEqual(texts[0], "⚡ Режимы заряда")
        self.assertIn(CHARGE_CALLBACK_DATA, callbacks)
        self.assertNotIn("v2_manual_choose", callbacks)
        self.assertNotIn("logs", callbacks)
        self.assertNotIn("ai_analysis", callbacks)
        self.assertNotIn("operator_graph", callbacks)
        self.assertIn("operator_refresh", callbacks)
        self.assertNotIn("v2_batteries", callbacks)
        self.assertNotIn("operator_more", callbacks)
        self.assertNotIn("v2_status", callbacks)
        self.assertNotIn("entities_status", callbacks)
        self.assertNotIn("chart_30m", callbacks)

    def test_hidden_more_menu_has_no_legacy_service_surfaces(self):
        app = FakeApp(observer=None, hands_off=False)
        state = build_operator_hmi_state(app, live(output="off"))
        callbacks = [
            button.callback_data
            for row in _more_keyboard(state).inline_keyboard
            for button in row
        ]
        self.assertIn("ui:nav.analysis", callbacks)
        self.assertNotIn("v2_status", callbacks)
        self.assertNotIn("entities_status", callbacks)
        self.assertNotIn("operator_service_details", callbacks)
        self.assertIn("v2_manual_choose", callbacks)

    def test_interrupted_manual_restore_actions_are_on_first_screen(self):
        app = FakeApp(observer=None, hands_off=False)
        app.manual_session_manager = types.SimpleNamespace(
            is_active=False,
            state=types.SimpleNamespace(value="interrupted"),
            battery_id="China",
        )
        state = build_operator_hmi_state(app, live(output="off"))
        self.assertEqual(state.process_state, HmiProcessState.IDLE)
        self.assertIn("Продолжите или завершите", state.progress)
        keyboard = build_operator_keyboard(app, state)
        self.assertEqual(
            [button.callback_data for button in keyboard.inline_keyboard[0]],
            ["v2_manual_reauthorize", "v2_manual_discard"],
        )

    def test_interrupted_manual_buttons_do_not_depend_on_russian_progress_text(self):
        from dataclasses import replace
        app = FakeApp(observer=None, hands_off=False)
        app.manual_session_manager = types.SimpleNamespace(
            is_active=False, state=types.SimpleNamespace(value="interrupted"),
            battery_id="China",
        )
        original = build_operator_hmi_state(app, live(output="off"))
        self.assertTrue(original.manual_interrupted)
        translated = replace(original, progress="Any translated operator text")
        callbacks = [
            button.callback_data
            for row in build_operator_keyboard(app, translated).inline_keyboard
            for button in row
        ]
        self.assertIn("v2_manual_reauthorize", callbacks)
        self.assertIn("v2_manual_discard", callbacks)
        idle = replace(translated, manual_interrupted=False, progress="???????????????")
        idle_callbacks = [
            button.callback_data
            for row in build_operator_keyboard(app, idle).inline_keyboard
            for button in row
        ]
        self.assertNotIn("v2_manual_reauthorize", idle_callbacks)
        self.assertNotIn("v2_manual_discard", idle_callbacks)

    def test_adopted_details_are_truthful_about_low_level_authority(self):
        app = FakeApp(observer=FakeObserver())
        live_data = live()
        state = build_operator_hmi_state(app, live_data)
        text = render_operator_details(app, state, live_data)

        self.assertIn("Mix подхвачен", text)
        self.assertIn("Уставки сохранены", text)
        self.assertIn("остаётся в ручном управлении", text)
        self.assertIn("передача полного управления не подтверждена", text)
        self.assertNotIn("PB_MANAGED владеет", text)

    def test_details_contains_old_bot_stage_statistics_for_active_charge(self):
        controller = types.SimpleNamespace(
            is_active=True,
            current_stage="Mix Mode",
            battery_type="Ca/Ca",
            ah_capacity=72,
            get_timers=lambda: {
                "stage_time": "04:43",
                "total_time": "10:29",
                "remaining_time": "196 мин",
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        state = build_operator_hmi_state(app, live())
        text = render_operator_details(app, state, {**live(), "ah": 7.26, "uptime": "10:29"})
        self.assertIn("Статистика по этапу", text)
        self.assertIn("Этап: <b>Mix Mode</b>", text)
        self.assertIn("Этап: 04:43", text)
        self.assertIn("Набрано: 7.26 Ah", text)
        self.assertIn("Уставки: 16.54 V · лимит 1.01 A", text)
        self.assertIn("Защита:", text)

    def test_details_contains_stage_time_and_delivered_capacity_for_manual_charge(self):
        app = FakeApp(observer=None, hands_off=False)
        app.manual_session_manager = types.SimpleNamespace(
            is_active=True,
            battery_id="Baic72",
            active_elapsed_s=3661.0,
            request=types.SimpleNamespace(
                capacity_ah=72.0,
                stop=types.SimpleNamespace(max_active_seconds=7200.0),
            ),
        )
        live_data = {**live(), "ah": 7.26}
        state = build_operator_hmi_state(app, live_data)
        text = render_operator_details(app, state, {**live(), "ah": 7.26})
        self.assertIn("Статистика ручного заряда", text)
        self.assertIn("Этап: <b>Ручной режим</b>", text)
        self.assertIn("Этап: 01:01 · всего 01:01", text)
        self.assertIn("Лимит: 00:58", text)
        self.assertIn("Отдано: 7.26 Ah", text)
        self.assertIn("Заданная ёмкость: 72.00 Ah", text)
        panel = render_operator_panel(state)
        self.assertIn("<b>🔋 Baic72 72Ah", panel)
        self.assertIn("РУЧНОЙ · MAIN</b>", panel)
        self.assertIn("⏱ 01:01", panel)
        self.assertIn("⚡ 7.26 Ah", panel)
        self.assertNotIn("всего:", panel)

    def test_manual_cc_panel_shows_confirmed_voltage_maximum(self):
        app = FakeApp(observer=None, hands_off=False)
        app.manual_session_manager = types.SimpleNamespace(
            is_active=True,
            active_elapsed_s=120.0,
            request=types.SimpleNamespace(capacity_ah=None, stop=types.SimpleNamespace(max_active_seconds=None)),
            _vmax=17.20,
            _imin=None,
        )
        values = live(output="on")
        values["is_cv"] = "off"
        values["is_cc"] = "on"
        state = build_operator_hmi_state(app, values)
        panel = render_operator_panel(state)
        self.assertIn("✅ Vmax: 17.20 V", panel)
        self.assertNotIn("Vmax не достигнут", panel)

    def test_manual_main_panel_shows_confirmed_imin_value_and_hold_elapsed(self):
        app = FakeApp(observer=None, hands_off=False)
        app.manual_session_manager = types.SimpleNamespace(
            is_active=True,
            active_elapsed_s=7200.0,
            main_min_confirmations=1,
            main_min_hold_started_at=time.time() - 82 * 60,
            _imin=0.10,
            request=types.SimpleNamespace(
                operation_mode="main",
                capacity_ah=None,
                stop=types.SimpleNamespace(max_active_seconds=None),
                profile=types.SimpleNamespace(
                    main=types.SimpleNamespace(confirmation_count=1, hold_hours=1.5),
                ),
            ),
        )
        values = live(output="on")
        values["is_cv"] = "on"
        values["is_cc"] = "off"
        state = build_operator_hmi_state(app, values)
        panel = render_operator_panel(state)
        self.assertIn("Imin=0.10 A подтверждён", panel)
        self.assertIn("hold 1ч 22м / 1.5ч", panel)

    def test_dashboard_places_refresh_before_read_only_actions(self):
        keyboard = _build_dashboard_keyboard(True, 1)
        rows = [[button.callback_data for button in row] for row in keyboard.inline_keyboard]
        if ["operator_refresh"] in rows:
            refresh_index = rows.index(["operator_refresh"])
            self.assertNotIn("logs", [callback for row in rows for callback in row])
            self.assertNotIn("operator_details", [callback for row in rows for callback in row])
        elif ["operator_refresh", "ui:nav.diagnostics"] in rows:
            # Canonical ui_polish compatibility builder keeps refresh ahead of
            # read-only detail/graph/journal navigation.
            refresh_index = rows.index(["operator_refresh", "ui:nav.diagnostics"])
            journal_index = rows.index(["ui:nav.journal"])
            self.assertLess(refresh_index, journal_index)
        else:
            # Historical compatibility builder retained only for older fixtures.
            self.assertEqual(rows[1], ["ui:nav.journal", "ui:nav.diagnostics"])
            self.assertEqual(rows[2], ["operator_refresh", "ui:nav.analysis"])

    def test_manual_mix_panel_shows_reference_delta_and_bounded_hold(self):
        app = FakeApp(observer=None, hands_off=False)
        app.manual_session_manager = types.SimpleNamespace(
            is_active=True,
            active_elapsed_s=15000.0,
            finish_hold_started_at=time.time() - (MANUAL_MIX_FINISH_HOLD_SEC + 3600),
            request=types.SimpleNamespace(
                operation_mode="mix",
                operation_mode_label="Ручной МИКС",
                capacity_ah=None,
                stop=types.SimpleNamespace(max_active_seconds=None, delta=0.06),
            ),
            _vmax=None,
            _imin=0.42,
        )
        values = live(output="on")
        values["is_cv"] = "on"
        values["is_cc"] = "off"
        state = build_operator_hmi_state(app, values)
        panel = render_operator_panel(state)
        self.assertIn("✅ Imin 0.42A · ΔI 0.06A · выдержка 2ч 00м / 2ч", panel)
        self.assertNotIn("3ч", panel)

    def test_interrupted_adoption_is_not_misrepresented_as_active(self):
        app = FakeApp(observer=FakeObserver("interrupted"))
        state = build_operator_hmi_state(app, live())
        text = render_operator_panel(state)
        keyboard = build_operator_keyboard(app, state)
        callbacks = [button.callback_data for row in keyboard.inline_keyboard for button in row]

        self.assertEqual(state.process_state, HmiProcessState.INTERRUPTED)
        self.assertIn("🔋 Baic72 Ca/Ca 72Ah", text)
        self.assertIn("AUTO · MIX</b>", text)
        self.assertIn("Подхват прерван", text)
        self.assertIn("rd_live_mix", callbacks)
        self.assertNotIn("operator_adopted_stop", callbacks)

    def test_compact_panel_omits_power_and_psu_temperature(self):
        state = build_operator_hmi_state(FakeApp(observer=None), live())
        text = render_operator_panel(state)

        self.assertNotIn("W", text)
        self.assertNotIn("БП", text)

    def test_cc_panel_exposes_regulator_and_transition(self):
        values = live()
        values["is_cv"] = "off"
        values["is_cc"] = "on"
        values["power"] = 99.0
        state = build_operator_hmi_state(FakeApp(observer=None, hands_off=False, controller_active=True), values)
        text = render_operator_panel(state)

        self.assertIn("CC", text)

    def test_cv_panel_exposes_compact_minimum_hold_status(self):
        values = live()
        values["is_cv"] = "on"
        state = types.SimpleNamespace(
            title="Обычный заряд",
            process_state=HmiProcessState.RUNNING,
            authority=types.SimpleNamespace(value="auto"),
            output_on=True,
            regulator="CV",
            battery_label="Ca/Ca · 72 Ah",
            battery_voltage_v=14.71,
            current_a=0.22,
            battery_temp_c=27.0,
            target_voltage_v=16.46,
            current_limit_a=2.16,
            progress="CV · Imin 0.220 A · ΔI 0.010 A / 0.030 A · после Imin 2ч 02м",
            safety="Защита: норма",
            attention="normal",
        )
        text = render_operator_panel(state)
        self.assertIn("✅ Imin 0.220 A · ⏱ 2ч 02м", text)
        self.assertIn("🎯 16.46 V · 2.16 A", text)

    def test_cv_panel_shows_unreached_minimum_compactly(self):
        state = types.SimpleNamespace(
            title="Обычный заряд", process_state=HmiProcessState.RUNNING,
            authority=types.SimpleNamespace(value="auto"), output_on=True,
            regulator="CV", battery_label="", battery_voltage_v=14.7,
            current_a=0.7, battery_temp_c=27.0, target_voltage_v=16.46,
            current_limit_a=2.16, progress="CV · Imin: ищем",
            safety="Защита: норма", attention="normal",
        )
        self.assertIn("⏳ Imin не достигнут", render_operator_panel(state))

    def test_cv_panel_never_shows_cc_vmax_status(self):
        state = types.SimpleNamespace(
            title="MIX", process_state=HmiProcessState.RUNNING,
            authority=types.SimpleNamespace(value="auto"), output_on=True,
            regulator="CV", battery_label="Ca/Ca · 72 Ah", battery_voltage_v=16.4,
            current_a=0.7, battery_temp_c=27.0, target_voltage_v=16.5,
            current_limit_a=2.16, progress="CV · Imin: ищем",
            stage_status="⏳ Vmax не достигнут",
            safety="Защита: норма", attention="normal",
        )
        text = render_operator_panel(state)
        self.assertIn("⏳ Imin не достигнут", text)
        self.assertNotIn("Vmax", text)

    def test_active_controller_snapshot_drives_stage_status(self):
        controller = types.SimpleNamespace(
            is_active=True,
            current_stage="Mix Mode",
            battery_type="Ca/Ca",
            ah_capacity=72,
            ui_support_snapshot=lambda: {
                "metrics": {"current_min_a": 0.22, "seconds_since_current_min": 7320},
                "finish_hold_started_at": None,
                "runtime_evidence_available": True,
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        app._format_stage_progress_line = lambda live: "<b>Обычный заряд</b>"
        state = build_operator_hmi_state(app, live())
        text = render_operator_panel(state)
        self.assertIn("📉 Imin 0.22 A · ожидание данных ΔI", text)
        self.assertIn("🎯 16.54 V · 1.01 A", text)

    def test_imin_timer_uses_current_minimum_start_time_for_fresh_display(self):
        controller = types.SimpleNamespace(
            is_active=True,
            current_stage="Mix Mode",
            battery_type="Ca/Ca",
            ah_capacity=72,
            ui_support_snapshot=lambda: {
                "metrics": {
                    "current_min_a": 0.22,
                    "seconds_since_current_min": 10,
                    "current_min_started_at": 2680,
                },
                "finish_hold_started_at": None,
                "runtime_evidence_available": True,
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        with patch("operator_hmi.time.time", return_value=10000):
            text = render_operator_panel(build_operator_hmi_state(app, live()))
        self.assertIn("📉 Imin 0.22 A · ожидание данных ΔI", text)

    def test_mix_cv_and_cc_display_actual_and_required_delta(self):
        snapshot = {
            "runtime_evidence_available": True,
            "finish_hold_started_at": None,
            "metrics": {
                "current_min_a": 2.18,
                "delta_current_from_min_a": 0.05,
                "reversal_threshold_a": 0.65,
                "voltage_max_v": 16.55,
                "delta_voltage_from_max_v": 0.03,
                "voltage_reversal_threshold_v": 0.10,
            },
        }
        controller = types.SimpleNamespace(
            is_active=True, current_stage="Mix Mode", battery_type="EFB",
            ah_capacity=80, ui_support_snapshot=lambda: snapshot,
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        cv_panel = render_operator_panel(build_operator_hmi_state(app, live()))
        self.assertIn("Imin 2.18 A · ΔI +0.05/+0.65 A", cv_panel)
        self.assertIn("I≥2.830 A", cv_panel)
        self.assertNotIn("до SAFE_WAIT", cv_panel)
        cc_live = live()
        cc_live.update(is_cv="off", is_cc="on")
        cc_panel = render_operator_panel(build_operator_hmi_state(app, cc_live))
        self.assertIn("Vmax 16.55 V · ΔV −0.03/−0.10 V", cc_panel)
        self.assertIn("U≤16.450 V", cc_panel)

    def test_mix_confirmed_delta_displays_persisted_hold_countdown(self):
        controller = types.SimpleNamespace(
            is_active=True, current_stage="Mix Mode", battery_type="EFB",
            ah_capacity=80,
            ui_support_snapshot=lambda: {
                "finish_hold_started_at": 8200.0,
                "delta_reported": True,
                "finish_evidence": {
                    "available": True, "mode": "CV",
                    "reference_value": 2.18, "accepted_delta": 0.66,
                },
                "runtime_evidence_available": True,
                "metrics": {"current_min_a": 2.18},
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        with patch("operator_hmi.time.time", return_value=10000):
            panel = render_operator_panel(build_operator_hmi_state(app, live()))
        self.assertIn("ΔI подтверждена · до SAFE_WAIT 1ч 30м", panel)
        self.assertNotIn("ждём ΔI", panel)

    def test_mix_cc_confirmed_delta_uses_hold_countdown(self):
        controller = types.SimpleNamespace(
            is_active=True, current_stage="Mix Mode", battery_type="EFB",
            ah_capacity=80,
            ui_support_snapshot=lambda: {
                "finish_hold_started_at": 8200.0,
                "delta_reported": True,
                "finish_evidence": {
                    "available": True, "mode": "CC",
                    "reference_value": 16.55, "accepted_delta": 0.11,
                },
                "runtime_evidence_available": True,
                "metrics": {"voltage_max_v": 16.55},
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        cc_live = live()
        cc_live.update(is_cv="off", is_cc="on")
        with patch("operator_hmi.time.time", return_value=10000), patch(
            "runtime.charge.runtime.support._effective_mix_finish_hold_seconds",
            return_value=10800.0,
        ):
            panel = render_operator_panel(build_operator_hmi_state(app, cc_live))
        self.assertIn("ΔV подтверждена · до SAFE_WAIT 2ч 30м", panel)
        self.assertNotIn("ΔI подтверждена", panel)

    def test_mix_accepted_cv_delta_survives_current_regulator_change_to_cc(self):
        controller = types.SimpleNamespace(
            is_active=True, current_stage="Mix Mode", battery_type="EFB",
            ah_capacity=80,
            ui_support_snapshot=lambda: {
                "finish_hold_started_at": 8200.0,
                "delta_reported": True,
                "finish_evidence": {
                    "available": True, "mode": "CV",
                    "reference_value": 2.18, "accepted_delta": 0.22,
                },
                "runtime_evidence_available": True,
                "metrics": {"voltage_max_v": 16.55},
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        cc_live = live()
        cc_live.update(is_cv="off", is_cc="on")
        with patch("operator_hmi.time.time", return_value=10000.0):
            panel = render_operator_panel(build_operator_hmi_state(app, cc_live))
        self.assertIn("ΔI подтверждена · до SAFE_WAIT 1ч 30м", panel)
        self.assertNotIn("Δ evidence недоступно", panel)
        self.assertNotIn("ΔV подтверждена", panel)

    def test_mix_accepted_cc_delta_survives_current_regulator_change_to_cv(self):
        controller = types.SimpleNamespace(
            is_active=True, current_stage="Mix Mode", battery_type="EFB",
            ah_capacity=80,
            ui_support_snapshot=lambda: {
                "finish_hold_started_at": 8200.0,
                "delta_reported": True,
                "finish_evidence": {
                    "available": True, "mode": "CC",
                    "reference_value": 16.55, "accepted_delta": 0.11,
                },
                "runtime_evidence_available": True,
                "metrics": {"current_min_a": 2.18},
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        with patch("operator_hmi.time.time", return_value=10000.0):
            panel = render_operator_panel(build_operator_hmi_state(app, live()))
        self.assertIn("ΔV подтверждена · до SAFE_WAIT 1ч 30м", panel)
        self.assertNotIn("Δ evidence недоступно", panel)
        self.assertNotIn("ΔI подтверждена", panel)

    def test_mix_hold_invalid_or_future_epoch_does_not_invent_countdown(self):
        controller = types.SimpleNamespace(
            is_active=True, current_stage="Mix Mode", battery_type="EFB",
            ah_capacity=80,
            ui_support_snapshot=lambda: {
                "finish_hold_started_at": 20000.0,
                "delta_reported": True,
                "finish_evidence": {
                    "available": True, "mode": "CV",
                    "reference_value": 2.18, "accepted_delta": 0.22,
                },
                "runtime_evidence_available": True,
                "metrics": {"current_min_a": 2.18},
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        with patch("operator_hmi.time.time", return_value=10000.0):
            panel = render_operator_panel(build_operator_hmi_state(app, live()))
        self.assertIn("Финишная выдержка · время не подтверждено", panel)
        self.assertNotIn("до SAFE_WAIT", panel)

    def test_mix_hold_without_durable_delta_evidence_is_not_claimed_confirmed(self):
        controller = types.SimpleNamespace(
            is_active=True, current_stage="Mix Mode", battery_type="EFB",
            ah_capacity=80,
            ui_support_snapshot=lambda: {
                "finish_hold_started_at": 8200.0,
                "delta_reported": True,
                "finish_evidence": None,
                "runtime_evidence_available": False,
                "metrics": {},
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        with patch("operator_hmi.time.time", return_value=10000):
            panel = render_operator_panel(build_operator_hmi_state(app, live()))
        self.assertIn("Финишная выдержка · до SAFE_WAIT 1ч 30м", panel)
        self.assertIn("Δ evidence недоступно", panel)
        self.assertNotIn("ΔI подтверждена", panel)

    def test_efb_main_countdown_uses_last_confirmed_minimum(self):
        controller = types.SimpleNamespace(
            is_active=True, current_stage="Main Charge", battery_type="EFB",
            ah_capacity=80, target_voltage=14.84,
            ui_support_snapshot=lambda: {
                "intent": "recovery",
                "metrics": {"current_min_a": 0.22, "seconds_since_current_min": 5400},
                "runtime_evidence_available": True,
                "finish_hold_started_at": None,
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        values = live()
        values.update(current=0.22, battery_voltage=14.85, set_voltage=14.84)
        panel = render_operator_panel(build_operator_hmi_state(app, values))
        self.assertIn("до MAIN → MIX 1ч 30м", panel)
        self.assertNotIn("⏱ 1ч 30м", panel)
        controller.ui_support_snapshot = lambda: {
            "intent": "recovery",
            "metrics": {"current_min_a": 0.21, "seconds_since_current_min": 0},
            "runtime_evidence_available": True,
        }
        panel = render_operator_panel(build_operator_hmi_state(app, values))
        self.assertIn("до MAIN → MIX 3ч 00м", panel)

    def test_main_display_refuses_countdown_without_analyzer_minimum_clock(self):
        controller = types.SimpleNamespace(
            is_active=True, current_stage="Main Charge", battery_type="EFB",
            ah_capacity=80, target_voltage=14.84,
            ui_support_snapshot=lambda: {
                "intent": "recovery",
                "metrics": {"current_min_a": 0.22},
                "runtime_evidence_available": True,
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        values = live()
        values.update(current=0.22, battery_voltage=14.85, set_voltage=14.84)
        panel = render_operator_panel(build_operator_hmi_state(app, values))
        self.assertIn("время минимума не подтверждено", panel)
        self.assertNotIn("до MAIN → MIX", panel)

    def test_main_countdown_moves_each_minute_from_accepted_analyzer_epoch(self):
        controller = types.SimpleNamespace(
            is_active=True, current_stage="Main Charge", battery_type="EFB",
            ah_capacity=80, target_voltage=14.84,
            ui_support_snapshot=lambda: {
                "intent": "recovery",
                "metrics": {
                    "current_min_a": 0.22,
                    "seconds_since_current_min": 5400,
                    "current_min_started_at": 4600.0,
                },
                "runtime_evidence_available": True,
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        values = live()
        values.update(current=0.22, battery_voltage=14.85, set_voltage=14.84)
        with patch("operator_hmi.time.time", return_value=10000.0):
            first = render_operator_panel(build_operator_hmi_state(app, values))
        with patch("operator_hmi.time.time", return_value=10060.0):
            second = render_operator_panel(build_operator_hmi_state(app, values))
        self.assertIn("до MAIN → MIX 1ч 30м", first)
        self.assertIn("до MAIN → MIX 1ч 29м", second)

    def test_main_normal_intent_does_not_promise_mix(self):
        controller = types.SimpleNamespace(
            is_active=True, current_stage="Main Charge", battery_type="EFB",
            ah_capacity=80, target_voltage=14.84,
            ui_support_snapshot=lambda: {
                "intent": "normal",
                "metrics": {"current_min_a": 0.22, "seconds_since_current_min": 5400},
                "runtime_evidence_available": True,
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        values = live()
        values.update(current=0.22, battery_voltage=14.85, set_voltage=14.84)
        panel = render_operator_panel(build_operator_hmi_state(app, values))
        self.assertIn("до завершения MAIN 1ч 30м", panel)
        self.assertNotIn("до MAIN → MIX", panel)

    def test_main_bad_clock_does_not_silently_hide_status_or_claim_hold(self):
        controller = types.SimpleNamespace(
            is_active=True, current_stage="Main Charge", battery_type="Ca/Ca",
            ah_capacity=72, target_voltage=14.84,
            ui_support_snapshot=lambda: {
                "intent": "recovery",
                "metrics": {
                    "current_min_a": 0.22,
                    "seconds_since_current_min": float("nan"),
                    "current_min_started_at": float("inf"),
                },
                "runtime_evidence_available": True,
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        values = live()
        values.update(current=0.22, battery_voltage=14.85, set_voltage=14.84)
        panel = render_operator_panel(build_operator_hmi_state(app, values))
        self.assertIn("время минимума не подтверждено", panel)
        self.assertNotIn("до MAIN → MIX", panel)

    def test_main_countdown_never_claims_ready_during_non_tail_cv(self):
        controller = types.SimpleNamespace(
            is_active=True, current_stage="Main Charge", battery_type="EFB",
            ah_capacity=80, target_voltage=14.84,
            ui_support_snapshot=lambda: {
                "metrics": {"current_min_a": 0.22, "seconds_since_current_min": 7200},
                "runtime_evidence_available": True,
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        values = live()
        values.update(current=0.6, battery_voltage=14.85, set_voltage=14.84)
        panel = render_operator_panel(build_operator_hmi_state(app, values))
        self.assertIn("ожидание устойчивого CV", panel)
        self.assertNotIn("до MAIN → MIX", panel)

    def test_cv_missing_minimum_with_valid_runtime_evidence_is_not_yet_reached(self):
        controller = types.SimpleNamespace(
            is_active=True,
            current_stage="Mix Mode",
            battery_type="Ca/Ca",
            ah_capacity=72,
            ui_support_snapshot=lambda: {
                "is_cv": True,
                "runtime_evidence_available": True,
                "finish_hold_started_at": None,
                "metrics": {},
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        state = build_operator_hmi_state(app, live())
        text = render_operator_panel(state)
        self.assertIn("Imin не достигнут", text)
        self.assertNotIn("Анализ Imin недоступен", text)

    def test_cv_extremum_is_unavailable_when_runtime_evidence_is_invalid_or_off(self):
        controller = types.SimpleNamespace(
            is_active=True,
            current_stage="Mix Mode",
            battery_type="Ca/Ca",
            ah_capacity=72,
            ui_support_snapshot=lambda: {
                "is_cv": True,
                "runtime_evidence_available": False,
                "finish_hold_started_at": None,
                "metrics": {"current_min_a": 0.22},
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        state = build_operator_hmi_state(app, live(output="off"))
        text = render_operator_panel(state)
        self.assertIn("Анализ Imin недоступен", text)
        self.assertNotIn("Imin 0.22", text)

    def test_empty_runtime_after_restore_does_not_claim_imin_missing(self):
        controller = types.SimpleNamespace(
            is_active=True,
            current_stage="Mix Mode",
            battery_type="Ca/Ca",
            ah_capacity=72,
            ui_support_snapshot=lambda: {
                "is_cv": False, "is_cc": False,
                "runtime_analysis_available": False,
                "runtime_evidence_available": False,
                "finish_hold_started_at": None, "metrics": {},
            },
        )
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller = controller
        state = build_operator_hmi_state(app, live())
        text = render_operator_panel(state)
        self.assertIn("Анализ Imin недоступен", text)
        self.assertNotIn("Imin не достигнут", text)

    def test_main_actions_are_grouped_and_service_menu_hides_diagnostics(self):
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        state = build_operator_hmi_state(app, live())
        keyboard = build_operator_keyboard(app, state)
        rows = keyboard.inline_keyboard
        self.assertEqual(len(rows[0]), 2)  # pause + stop
        self.assertEqual(len(rows[1]), 1)  # refresh before read-only menus
        all_callbacks = {
            button.callback_data
            for row in rows
            for button in row
        }
        self.assertNotIn("logs", all_callbacks)
        self.assertNotIn("operator_details", all_callbacks)
        self.assertNotIn("operator_graph", {button.callback_data for row in rows for button in row})
        self.assertNotIn("operator_more", {button.callback_data for row in rows for button in row})
        self.assertNotIn("ai_analysis", {button.callback_data for row in rows for button in row})
        self.assertEqual(rows[1][0].callback_data, "operator_refresh")

    def test_idle_action_view_has_no_session_details_or_events(self):
        actions = OperatorActionsView.for_state("IDLE", safety_allowed=True)
        available = {item.action for item in actions.available_actions}
        self.assertEqual(available, {OperatorAction.START_CHARGE})
        self.assertIn(OperatorAction.SHOW_LOG, actions.disabled_actions)
        self.assertIn(OperatorAction.SHOW_DIAGNOSTICS, actions.disabled_actions)

    def test_idle_safety_denial_does_not_hide_charge_workspace_navigation(self):
        actions = OperatorActionsView.for_state("IDLE", safety_allowed=False)
        keyboard = build_operator_keyboard(None, None, actions=actions)  # type: ignore[arg-type]
        callbacks = [button.callback_data for row in keyboard.inline_keyboard for button in row]
        self.assertIn(CHARGE_CALLBACK_DATA, callbacks)

    def test_paused_charge_has_resume_and_terminal_stop_side_by_side(self):
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app._operator_pause_state = types.SimpleNamespace(active=lambda: True)
        app._operator_pause_active = lambda: self.fail("read model must not invoke authority-retiring pause wrapper")
        state = build_operator_hmi_state(app, live())
        keyboard = build_operator_keyboard(app, state)
        first_row = keyboard.inline_keyboard[0]
        self.assertEqual([button.text for button in first_row], ["▶️ Продолжить", "🛑 Стоп"])
        self.assertEqual(first_row[0].callback_data, "operator_pause_toggle")
        self.assertEqual(first_row[1].text, "🛑 Стоп")
        self.assertEqual(first_row[1].callback_data, "operator_managed_stop")

    def test_fault_panel_keeps_protection_reason(self):
        values = live(output="off")
        values["protection_code"] = 3
        state = build_operator_hmi_state(FakeApp(observer=None, hands_off=False), values)
        text = render_operator_panel(state)

        details = render_operator_details(FakeApp(observer=None, hands_off=False), state, values)
        self.assertIn("Защита сработала", details)
        self.assertIn("Защита", details)

    def test_storage_is_terminal_and_has_no_pause_or_stop(self):
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller.current_stage = "Storage"
        state = build_operator_hmi_state(app, live(output="off"))
        self.assertEqual(state.process_state, HmiProcessState.STORAGE)
        self.assertIn("FLOAT", render_operator_panel(state))
        callbacks = [button.callback_data for row in build_operator_keyboard(app, state).inline_keyboard for button in row]
        self.assertNotIn("operator_pause_toggle", callbacks)
        self.assertNotIn("power_toggle", callbacks)
        self.assertNotIn("operator_managed_stop", callbacks)
        self.assertIn("operator_refresh", callbacks)

    def test_stale_telemetry_does_not_render_normal_stage_evidence(self):
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        values = live()
        values["_meta"] = {
            key: {"status": "ok", "age_s": 99.0}
            for key in ("switch", "battery_voltage", "current", "protection_code", "regulation_code")
        }
        state = build_operator_hmi_state(app, values)
        text = render_operator_panel(state)
        self.assertIn("Телеметрия устарела", text)
        self.assertNotIn("· CV", text)
        self.assertNotIn("· CC", text)
        self.assertNotIn("Imin не достигнут", text)
        self.assertNotIn("Vmax не достигнут", text)

    def test_fresh_telemetry_restores_normal_operator_analytics(self):
        app = FakeApp(observer=None, hands_off=False, controller_active=True)
        app.charge_controller.ui_support_snapshot = lambda: {
            "metrics": {"current_min_a": 0.22, "seconds_since_current_min": 120},
            "finish_hold_started_at": None,
            "runtime_analysis_available": True,
        }
        values = live()
        state = build_operator_hmi_state(app, values)
        text = render_operator_panel(state)
        self.assertIn("CV", text)
        self.assertIn("Imin 0.22 A", text)
        self.assertNotIn("Телеметрия устарела", text)


if __name__ == "__main__":
    unittest.main()
