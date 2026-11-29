import unittest

from battery_registry import BatteryRecord
from pb_domain import BatteryChemistry, BatteryCondition, BatteryIdentity, BatteryLifecycle, ChargeIntent
from ui_support import battery_button_label, build_program_preview, format_active_evidence, format_battery_card


class V2UiTests(unittest.TestCase):
    def test_all_previews_compact_and_conditioning_label(self):
        from ui_support import intent_label
        self.assertEqual(intent_label(ChargeIntent.CONDITIONING), "Обслуживание")
        for profile in ("Ca/Ca", "EFB", "AGM"):
            for intent in ChargeIntent:
                with self.subTest(profile=profile, intent=intent):
                    text = build_program_preview(profile=profile, capacity_ah=72, intent=intent).text
                    self.assertNotIn("\n\n", text)
                    self.assertIn("72 А·ч", text)
                    self.assertNotIn("V1-compatible", text)
                    self.assertIn("MAIN:", text)
                    if intent == ChargeIntent.DIAGNOSTIC:
                        self.assertIn("запрещён", text)
                    else:
                        self.assertIn("Перед MIX", text)

    def test_normal_preview_preserves_standard_auto_hv_chain(self):
        preview = build_program_preview(
            profile="AGM", capacity_ah=70, intent=ChargeIntent.NORMAL,
            condition=BatteryCondition.HEALTHY,
        )
        self.assertIn("Высоковольтный этап", preview.text)
        self.assertIn("Восстановление и MIX — при необходимости.", preview.text)
        self.assertIn("MIX: до <b>16.3 В</b>", preview.text)
        self.assertIn("Предел профиля: <b>16.30 В</b>", preview.text)

    def test_diagnostic_preview_explicitly_forbids_high_voltage_stage(self):
        preview = build_program_preview(
            profile="AGM", capacity_ah=70, intent=ChargeIntent.DIAGNOSTIC,
            condition=BatteryCondition.HEALTHY,
        )
        self.assertIn("Высоковольтный этап: запрещён", preview.text)
        self.assertIn("Предел профиля: <b>15.00 В</b>", preview.text)

    def test_recovery_preview_exposes_hv_and_mode_specific_finish(self):
        preview = build_program_preview(
            profile="EFB", capacity_ah=80, intent=ChargeIntent.RECOVERY,
            condition=BatteryCondition.SULFATED_SUSPECTED,
        )
        self.assertIn("Высоковольтный этап", preview.text)
        self.assertIn("16.5 В", preview.text)
        self.assertIn("24 ч", preview.text)
        self.assertIn("Imin → ΔI", preview.text)
        self.assertIn("Vmax → ΔV", preview.text)
        self.assertIn("финальная выдержка 2 ч", preview.text)

    def test_cv_detail_uses_current_evidence_only(self):
        text = format_active_evidence({
            "authoritative": True, "intent": "recovery", "is_cv": True, "is_cc": False,
            "decision": "continue", "finish_hold_started_at": None,
            "metrics": {"current_min_a": 0.41, "delta_current_from_min_a": 0.07,
                        "reversal_threshold_a": 0.123, "seconds_since_current_min": 3600,
                        "voltage_max_v": 16.5, "delta_voltage_from_max_v": 0.05,
                        "d_temp_c_per_min": 0.01},
        })
        self.assertIn("CV · анализ по току", text)
        self.assertIn("Imin", text)
        self.assertNotIn("Vmax", text)

    def test_cc_detail_uses_voltage_evidence_only(self):
        text = format_active_evidence({
            "authoritative": True, "intent": "recovery", "is_cv": False, "is_cc": True,
            "decision": "finish_stage", "finish_hold_started_at": 1.0,
            "metrics": {"voltage_max_v": 16.47, "delta_voltage_from_max_v": 0.05,
                        "voltage_reversal_threshold_v": 0.03, "seconds_since_voltage_max": 900,
                        "current_min_a": 0.1, "delta_current_from_min_a": 0.2,
                        "d_temp_c_per_min": 0.02},
        })
        self.assertIn("CC · анализ по напряжению", text)
        self.assertIn("Vmax", text)
        self.assertNotIn("Imin", text)
        self.assertIn("финальная выдержка 2 ч", text)

    def test_restored_cv_finish_uses_durable_evidence_when_runtime_is_empty(self):
        text = format_active_evidence({
            "authoritative": True, "intent": "recovery", "is_cv": True, "is_cc": False,
            "delta_reported": True, "finish_hold_started_at": 100.0,
            "finish_evidence": {
                "available": True, "mode": "CV", "reference_value": 0.66,
                "accepted_delta": 0.21, "accepted_at": 100.0,
            }, "metrics": {},
        })
        self.assertIn("Imin 0.66 A", text)
        self.assertIn("ΔI +0.21 A", text)
        self.assertNotIn("не достигнут", text)

    def test_restored_cc_finish_uses_durable_evidence_when_runtime_is_empty(self):
        text = format_active_evidence({
            "authoritative": True, "intent": "recovery", "is_cv": False, "is_cc": True,
            "delta_reported": True, "finish_hold_started_at": 100.0,
            "finish_evidence": {
                "available": True, "mode": "CC", "reference_value": 16.47,
                "accepted_delta": 0.05, "accepted_at": 100.0,
            }, "metrics": {},
        })
        self.assertIn("Vmax 16.47 V", text)
        self.assertIn("ΔV +0.05 V", text)
        self.assertNotIn("не достигнут", text)

    def test_restored_finish_without_evidence_is_explicitly_unavailable(self):
        text = format_active_evidence({
            "authoritative": True, "intent": "recovery", "is_cv": True, "is_cc": False,
            "delta_reported": True, "finish_hold_started_at": 100.0,
            "finish_evidence": None, "metrics": {},
        })
        self.assertIn("Данные до перезапуска недоступны", text)
        self.assertNotIn("Imin не достигнут", text)

    def test_restored_finish_mode_mismatch_does_not_show_old_extremum(self):
        text = format_active_evidence({
            "authoritative": True, "intent": "recovery", "is_cv": False, "is_cc": True,
            "delta_reported": True, "finish_hold_started_at": 100.0,
            "finish_evidence": {
                "available": True, "mode": "CV", "reference_value": 0.66,
                "accepted_delta": 0.21, "accepted_at": 100.0,
            }, "metrics": {},
        })
        self.assertIn("Данные до перезапуска недоступны", text)
        self.assertNotIn("Imin", text)

    def test_empty_runtime_after_restore_is_explicitly_unavailable(self):
        text = format_active_evidence({
            "is_cv": True, "runtime_analysis_available": False,
            "metrics": {}, "decision": None, "reason": None, "events": [],
        })
        self.assertIn("Анализ после восстановления недоступен", text)
        self.assertNotIn("Imin не достигнут", text)
        self.assertIn("Ожидание свежего анализа после восстановления", text)

    def test_durable_finish_mode_is_display_fallback_without_live_mode(self):
        text = format_active_evidence({
            "runtime_analysis_available": False, "finish_hold_started_at": 100.0,
            "delta_reported": True, "finish_evidence": {
                "available": True, "mode": "CC", "reference_value": 16.47,
                "accepted_delta": 0.05, "accepted_at": 100.0,
            }, "metrics": {},
        })
        self.assertIn("Vmax 16.47 V", text)
        self.assertNotIn("режим не подтверждён", text)

    def test_real_runtime_decision_remains_visible(self):
        text = format_active_evidence({
            "is_cv": True, "runtime_analysis_available": True,
            "metrics": {"current_min_a": 0.4}, "decision": "continue",
        })
        self.assertIn("решение <code>continue</code>", text)

    def test_battery_card_surfaces_longitudinal_state_without_dev_labels(self):
        lifecycle = BatteryLifecycle(
            condition=BatteryCondition.REHYDRATED, water_added_total_ml=240,
            cycles_since_refill=2, measured_capacity_ah=61, cca_a=610,
            internal_resistance_mohm=6.3,
        )
        record = BatteryRecord(
            identity=BatteryIdentity("varta-70", BatteryChemistry.AGM, 70, manufacturer="Varta", model="AGM 70"),
            lifecycle=lifecycle,
        )
        card = format_battery_card(record)
        self.assertIn("после доливки", card)
        self.assertIn("240 мл", card)
        self.assertIn("Ёмкость 61 Ah", card)
        self.assertIn("CCA 610 A", card)
        self.assertIn("Ri 6.3 mΩ", card)
        self.assertNotIn("Capacity", card)
        self.assertIn("Varta", battery_button_label(record))


if __name__ == "__main__":
    unittest.main()
